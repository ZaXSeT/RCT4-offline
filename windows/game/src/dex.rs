//! Runs the park server classes from the player's own game file. This is a small Dalvik interpreter:
//! one thread at a time executes, and framework classes are provided by jlib.rs.
use crate::jlib;
use std::cell::UnsafeCell;
use std::collections::HashMap;
use std::sync::atomic::{AtomicU32, Ordering::SeqCst};
use std::sync::{Arc, Mutex, MutexGuard};

/// A register. Wide values occupy the first register of a pair. Null is N(0).
#[derive(Clone)]
pub enum V { N(u64), O(Arc<Obj>) }
pub const NULL: V = V::N(0);
pub struct Obj { pub class: &'static str, data: UnsafeCell<jlib::Data> }
unsafe impl Send for Obj {}
unsafe impl Sync for Obj {}
impl Obj {
    /// The interpreter lock makes this exclusive between threads. Callers keep each borrow short.
    #[allow(clippy::mut_from_ref)]
    pub fn data(&self) -> &mut jlib::Data { unsafe { &mut *self.data.get() } }
}
pub fn object(class: &'static str, data: jlib::Data) -> V { V::O(Arc::new(Obj { class, data: UnsafeCell::new(data) })) }
impl V {
    pub fn i(&self) -> i32 { match self { V::N(v) => *v as i32, _ => panic!("object used as a number") } }
    pub fn l(&self) -> i64 { match self { V::N(v) => *v as i64, _ => panic!("object used as a number") } }
    fn f(&self) -> f32 { f32::from_bits(self.i() as u32) }
    pub fn d(&self) -> f64 { f64::from_bits(self.l() as u64) }
    pub fn null(&self) -> bool { matches!(self, V::N(_)) }
    pub fn int(v: i32) -> V { V::N(v as u32 as u64) }
    pub fn long(v: i64) -> V { V::N(v as u64) }
    pub fn bool(v: bool) -> V { V::N(v as u64) }
    fn float(v: f32) -> V { V::N(v.to_bits() as u64) }
    pub fn double(v: f64) -> V { V::N(v.to_bits()) }
    fn same(&self, o: &V) -> bool { match (self, o) { (V::N(a), V::N(b)) => *a as u32 == *b as u32, (V::O(a), V::O(b)) => Arc::ptr_eq(a, b), _ => false } }
}
/// Err holds the thrown exception object.
pub type Res = Result<V, V>;
pub type Native = fn(&mut Args) -> Res;
pub struct Args<'a> { pub v: &'a [V], pub method: &'a str }

pub struct Class { pub name: &'static str, pub parent: &'static str, interfaces: Vec<&'static str>, statics: UnsafeCell<HashMap<&'static str, V>>, methods: HashMap<String, &'static Method>, started: AtomicU32 }
unsafe impl Sync for Class {}
pub struct Method { class: &'static Class, pub name: &'static str, regs: usize, code: &'static [u16], tries: Vec<(u32, u32, Vec<(Option<&'static str>, u32)>, Option<u32>)>, dex: &'static Dex, wide: Vec<bool>, is_static: bool }
#[derive(Clone, Copy)]
enum Target { Code(&'static Method), Host(Native), Missing }
struct MethodRef { class: &'static str, name: &'static str, key: String, wide: Vec<bool>, target: UnsafeCell<Option<Target>> }
pub struct Dex { strings: Vec<&'static str>, literals: UnsafeCell<HashMap<u32, V>>, types: Vec<&'static str>, fields: Vec<(&'static str, &'static str)>, methods: Vec<MethodRef> }
unsafe impl Sync for Dex {}

struct World { classes: HashMap<&'static str, &'static Class>, hosts: HashMap<String, Native>, dex: Vec<&'static Dex> }
static mut WORLD: Option<World> = None;
fn world() -> &'static mut World { unsafe { WORLD.as_mut().unwrap() } }

// ---- one interpreter lock ----
static LOCK: Mutex<()> = Mutex::new(());
static WAITING: AtomicU32 = AtomicU32::new(0);
thread_local!(static HELD: UnsafeCell<Option<MutexGuard<'static, ()>>> = const { UnsafeCell::new(None) });
fn held() -> &'static mut Option<MutexGuard<'static, ()>> { HELD.with(|h| unsafe { &mut *h.get() }) }
fn acquire() { WAITING.fetch_add(1, SeqCst); let g = LOCK.lock().unwrap_or_else(|e| e.into_inner()); WAITING.fetch_sub(1, SeqCst); *held() = Some(g) }
/// Run host code that may block while other interpreter threads continue.
pub fn outside<T>(f: impl FnOnce() -> T) -> T { let had = held().take().is_some(); let r = f(); if had { acquire() } r }
/// Enter the interpreter from any thread.
pub fn inside<T>(f: impl FnOnce() -> T) -> T { if held().is_some() { return f(); } acquire(); let r = f(); *held() = None; r }

fn uleb(d: &[u8], p: &mut usize) -> u32 { let (mut r, mut s) = (0, 0); loop { let b = d[*p]; *p += 1; r |= (b as u32 & 127) << s; s += 7; if b < 128 { return r; } } }
fn sleb(d: &[u8], p: &mut usize) -> i32 { let s = *p; let v = uleb(d, p); let bits = (*p - s) * 7; if bits < 32 && d[*p - 1] & 64 != 0 { (v | u32::MAX << bits) as i32 } else { v as i32 } }
/// Java's modified UTF-8.
fn text(d: &[u8], mut p: usize) -> String {
    let n = uleb(d, &mut p);
    let mut u = Vec::with_capacity(n as usize);
    while d[p] != 0 {
        let b = d[p] as u16;
        if b < 0x80 { u.push(b); p += 1 } else if b < 0xe0 { u.push((b & 31) << 6 | d[p + 1] as u16 & 63); p += 2 } else { u.push((b & 15) << 12 | (d[p + 1] as u16 & 63) << 6 | d[p + 2] as u16 & 63); p += 3 }
    }
    String::from_utf16_lossy(&u)
}
/// "(Ljava/lang/String;I)" becomes "(sI)": s is String, o another object.
fn short(params: &[&str]) -> String { let mut s = String::from("("); for p in params { s += &p.replace("Ljava/lang/String;", "s"); if let Some(i) = s.find('L') { s.truncate(i); s.push('o') } } s + ")" }

pub fn init(hosts: HashMap<String, Native>) { unsafe { WORLD = Some(World { classes: HashMap::new(), hosts, dex: Vec::new() }) } }
/// Load the classes that `keep` accepts.
pub fn load(d: Vec<u8>, keep: impl Fn(&str) -> bool) {
    let d: &'static [u8] = Box::leak(d.into_boxed_slice());
    let u = |o: usize| u32::from_le_bytes(d[o..o + 4].try_into().unwrap()) as usize;
    let h = |o: usize| u16::from_le_bytes(d[o..o + 2].try_into().unwrap());
    let leak = |s: String| -> &'static str { Box::leak(s.into_boxed_str()) };
    let strings: Vec<&'static str> = (0..u(56)).map(|i| leak(text(d, u(u(60) + i * 4)))).collect();
    let types: Vec<&'static str> = (0..u(64)).map(|i| strings[u(u(68) + i * 4)]).collect();
    let list = |o: usize| -> Vec<&'static str> { if o == 0 { vec![] } else { (0..u(o)).map(|i| types[h(o + 4 + i * 2) as usize]).collect() } };
    let protos: Vec<Vec<&'static str>> = (0..u(72)).map(|i| list(u(u(76) + i * 12 + 8))).collect();
    let fields = (0..u(80)).map(|i| { let o = u(84) + i * 8; (types[h(o) as usize], strings[u(o + 4)]) }).collect();
    let wide = |p: &[&str]| p.iter().map(|t| *t == "J" || *t == "D").collect::<Vec<bool>>();
    let methods = (0..u(88)).map(|i| {
        let o = u(92) + i * 8;
        let p = &protos[h(o + 2) as usize];
        let name = strings[u(o + 4)];
        MethodRef { class: types[h(o) as usize], name, key: format!("{name}{}", short(p)), wide: wide(p), target: UnsafeCell::new(None) }
    }).collect();
    let dex: &'static Dex = Box::leak(Box::new(Dex { strings, literals: UnsafeCell::new(HashMap::new()), types: types.clone(), fields, methods }));
    world().dex.push(dex);
    for i in 0..u(96) {
        let o = u(100) + i * 32;
        let name = dex.types[u(o)];
        if !keep(name) || world().classes.contains_key(name) { continue }
        let parent = if u(o + 8) == u32::MAX as usize { "" } else { dex.types[u(o + 8)] };
        let class: &'static mut Class = Box::leak(Box::new(Class { name, parent, interfaces: list(u(o + 12)), statics: UnsafeCell::new(HashMap::new()), methods: HashMap::new(), started: AtomicU32::new(0) }));
        let this: &'static Class = unsafe { &*(class as *const Class) };
        let mut p = u(o + 24);
        if p != 0 {
            let n: [u32; 4] = std::array::from_fn(|_| uleb(d, &mut p));
            let mut names = Vec::new();
            for (k, count) in n[..2].iter().enumerate() {
                let mut f = 0;
                for _ in 0..*count { f += uleb(d, &mut p); uleb(d, &mut p); if k == 0 { names.push(dex.fields[f as usize].1) } }
            }
            let statics = class.statics.get_mut();
            for n in &names { statics.insert(n, NULL); }
            let mut q = u(o + 28);
            if q != 0 { for n in names.iter().take(uleb(d, &mut q) as usize) { let v = value(d, &mut q, dex); statics.insert(n, v); } }
            for count in &n[2..] {
                let mut m = 0;
                for _ in 0..*count {
                    m += uleb(d, &mut p);
                    let flags = uleb(d, &mut p);
                    let c = uleb(d, &mut p) as usize;
                    if c == 0 { continue }
                    let (regs, ntry, size) = (h(c) as usize, h(c + 6) as usize, u(c + 12));
                    let code = unsafe { std::slice::from_raw_parts(d.as_ptr().add(c + 16) as *const u16, size) };
                    let t = c + 16 + size * 2 + if ntry > 0 { size % 2 * 2 } else { 0 };
                    let base = t + ntry * 8;
                    let tries = (0..ntry).map(|i| {
                        let o = t + i * 8;
                        let mut p = base + h(o + 6) as usize;
                        let n = sleb(d, &mut p);
                        let typed = (0..n.unsigned_abs()).map(|_| { let ty = uleb(d, &mut p); (Some(dex.types[ty as usize]), uleb(d, &mut p)) }).collect();
                        (u(o) as u32, u(o) as u32 + h(o + 4) as u32, typed, if n <= 0 { Some(uleb(d, &mut p)) } else { None })
                    }).collect();
                    let r = &dex.methods[m as usize];
                    class.methods.insert(r.key.clone(), Box::leak(Box::new(Method { class: this, name: r.name, regs, code, tries, dex, wide: r.wide.clone(), is_static: flags & 8 != 0 })));
                }
            }
        }
        world().classes.insert(name, this);
    }
}
/// Framework methods the loaded classes refer to but jlib.rs lacks. Shown by --audit.
pub fn missing() -> Vec<String> {
    let mut v: Vec<String> = world().dex.iter().flat_map(|d| &d.methods).filter(|m| matches!(resolve(m), Target::Missing)).map(|m| format!("{}{}", m.class, m.key)).collect();
    v.sort();
    v
}
fn value(d: &[u8], p: &mut usize, dex: &Dex) -> V {
    let b = d[*p]; *p += 1;
    let (ty, n) = (b & 31, (b >> 5) as usize + 1);
    if ty == 0x1f { return V::bool(b >> 5 != 0); }
    if ty == 0x1e { return NULL; }
    let mut raw = [0u8; 8];
    raw[..n].copy_from_slice(&d[*p..*p + n]);
    *p += n;
    let v = u64::from_le_bytes(raw);
    let signed = ((v << (64 - n * 8)) as i64 >> (64 - n * 8)) as u64;
    match ty { 0 | 2 | 4 => V::int(signed as i32), 6 => V::N(signed), 0x10 => V::N(v << (32 - n * 8)), 0x11 => V::N(v << (64 - n * 8)), 0x17 => jlib::string(dex.strings[v as usize]), _ => V::N(v) }
}

pub fn class(name: &str) -> Option<&'static Class> { world().classes.get(name).copied() }
pub fn parent(name: &str) -> &'static str { class(name).map(|c| c.parent).unwrap_or_else(|| jlib::parent(name)) }
pub fn is_a(mut name: &'static str, want: &str) -> bool {
    loop {
        if name == want || want == "Ljava/lang/Object;" { return true; }
        if let Some(c) = class(name) { if c.interfaces.iter().any(|i| is_a(i, want)) { return true; } }
        if name.is_empty() || name == "Ljava/lang/Object;" { return false; }
        name = parent(name);
    }
}
fn start(c: &'static Class) -> Result<(), V> {
    if c.started.swap(1, SeqCst) == 0 { if let Some(m) = c.methods.get("<clinit>()") { run(m, &[])?; } }
    Ok(())
}
fn find(class_name: &str, key: &str) -> Option<&'static Method> { let mut n = class_name; while let Some(c) = class(n) { if let Some(m) = c.methods.get(key) { return Some(m); } n = c.parent } None }
fn host(class_name: &str, name: &str, key: &str) -> Option<Native> {
    // Walk up the framework classes: FileInputStream.close is InputStream.close.
    let (w, mut n) = (world(), class_name);
    loop {
        let simple = n.trim_end_matches(';').rsplit('/').next().unwrap();
        if let Some(f) = w.hosts.get(&format!("{simple}.{key}")).or_else(|| w.hosts.get(&format!("{simple}.{name}"))) { return Some(*f); }
        if n == "Ljava/lang/Object;" || class(n).is_some() { return None; }
        n = jlib::parent(n);
        if name == "<init>" && n == "Ljava/lang/Object;" { return None; }
    }
}
fn resolve(r: &MethodRef) -> Target {
    let slot = unsafe { &mut *r.target.get() };
    if let Some(t) = slot { return *t; }
    // Host replacements come first, so that Android-only classes can be swapped out.
    let t = host(r.class, r.name, &r.key).map(Target::Host).or_else(|| find(r.class, &r.key).map(Target::Code)).or_else(|| if r.name == "<init>" { None } else { host("Ljava/lang/Object;", r.name, &r.key).map(Target::Host) }).unwrap_or(Target::Missing);
    *slot = Some(t);
    t
}
/// Call a method of a loaded class by name, such as "start(o)".
pub fn call(class_name: &str, key: &str, args: &[V]) -> Res {
    inside(|| {
        let m = find(class_name, key).unwrap_or_else(|| panic!("{class_name} has no {key}"));
        start(m.class)?;
        run(m, args)
    })
}
/// Call an interface method on an object the interpreter created, such as Runnable.run.
pub fn call_on(o: &V, key: &str, args: &[V]) -> Res {
    let V::O(p) = o else { return Err(jlib::throw("java/lang/NullPointerException", key)) };
    let m = find(p.class, key).unwrap_or_else(|| panic!("{} has no {key}", p.class));
    let mut a = vec![o.clone()]; a.extend_from_slice(args);
    run(m, &a)
}

thread_local!(static STACK: std::cell::RefCell<Vec<&'static Method>> = const { std::cell::RefCell::new(Vec::new()) });
pub fn trace() -> String { STACK.with(|s| s.borrow().iter().rev().take(8).map(|m| format!("{}.{}", m.class.name.trim_end_matches(';').rsplit('/').next().unwrap(), m.name)).collect::<Vec<_>>().join(" < ")) }
fn run(m: &'static Method, args: &[V]) -> Res {
    STACK.with(|s| s.borrow_mut().push(m));
    let r = body(m, args);
    STACK.with(|s| { s.borrow_mut().pop(); });
    r
}

fn body(m: &'static Method, args: &[V]) -> Res {
    let mut r: Vec<V> = vec![NULL; m.regs];
    let ins = m.wide.iter().map(|w| 1 + *w as usize).sum::<usize>() + !m.is_static as usize;
    let mut at = m.regs - ins;
    for (i, v) in args.iter().enumerate() {
        r[at] = v.clone();
        at += 1 + (if m.is_static { m.wide[i] } else { i > 0 && m.wide[i - 1] }) as usize;
    }
    let (mut pc, mut result, mut caught) = (0usize, NULL, NULL);
    let mut ticks = 0u32;
    loop {
        ticks += 1;
        if ticks & 1023 == 0 && WAITING.load(SeqCst) > 0 { outside(std::thread::yield_now) }
        match step(m, &mut r, &mut pc, &mut result, &mut caught) {
            Ok(None) => {}
            Ok(Some(v)) => return Ok(v),
            Err(e) => {
                let V::O(o) = &e else { panic!("threw null") };
                let here = pc as u32;
                let Some(to) = m.tries.iter().find(|t| t.0 <= here && here < t.1).and_then(|t| t.2.iter().find(|c| is_a(o.class, c.0.unwrap())).map(|c| c.1).or(t.3)) else { return Err(e) };
                caught = e.clone();
                pc = to as usize;
            }
        }
    }
}

/// Execute one instruction. On an exception pc still points at it.
fn step(m: &'static Method, r: &mut [V], pc: &mut usize, result: &mut V, caught: &mut V) -> Result<Option<V>, V> {
    let c = m.code;
    let i = *pc;
    let w = c[i];
    let (op, aa, a, b) = (w as u8, (w >> 8) as usize, (w >> 8 & 15) as usize, (w >> 12) as usize);
    let c1 = || c[i + 1];
    let s1 = || c[i + 1] as i16;
    let i32at = |k: usize| (c[i + k] as u32 | (c[i + k + 1] as u32) << 16) as i32;
    let two = || ((c[i + 1] & 255) as usize, (c[i + 1] >> 8) as usize);
    let go = |pc: &mut usize, d: i32| *pc = (i as i64 + d as i64) as usize;
    let mut n = 1;
    match op {
        0x00 => {}
        0x01 | 0x04 | 0x07 => r[a] = r[b].clone(),
        0x02 | 0x05 | 0x08 => { r[aa] = r[c1() as usize].clone(); n = 2 }
        0x03 | 0x06 | 0x09 => { r[c1() as usize] = r[c[i + 2] as usize].clone(); n = 3 }
        0x0a..=0x0c => r[aa] = std::mem::replace(result, NULL),
        0x0d => r[aa] = std::mem::replace(caught, NULL),
        0x0e => return Ok(Some(NULL)),
        0x0f..=0x11 => return Ok(Some(r[aa].clone())),
        0x12 => r[a] = V::int((w as i16 >> 12) as i32),
        0x13 => { r[aa] = V::int(s1() as i32); n = 2 }
        0x14 => { r[aa] = V::int(i32at(1)); n = 3 }
        0x15 => { r[aa] = V::int((c1() as i32) << 16); n = 2 }
        0x16 => { r[aa] = V::long(s1() as i64); n = 2 }
        0x17 => { r[aa] = V::long(i32at(1) as i64); n = 3 }
        0x18 => { r[aa] = V::long(i32at(1) as u32 as i64 | (i32at(3) as i64) << 32); n = 5 }
        0x19 => { r[aa] = V::long((c1() as i64) << 48); n = 2 }
        0x1a | 0x1b => {
            let k = if op == 0x1a { c1() as u32 } else { i32at(1) as u32 };
            r[aa] = unsafe { &mut *m.dex.literals.get() }.entry(k).or_insert_with(|| jlib::string(m.dex.strings[k as usize])).clone();
            n = if op == 0x1a { 2 } else { 3 }
        }
        0x1c => { r[aa] = object("Ljava/lang/Class;", jlib::Data::Class(m.dex.types[c1() as usize])); n = 2 }
        0x1d | 0x1e => {}                                     // the interpreter lock already serialises this
        0x1f => {
            let t = m.dex.types[c1() as usize];
            if let V::O(o) = &r[aa] { if !jlib::instance(o, t) { return Err(jlib::throw("java/lang/ClassCastException", &format!("{} to {t}", o.class))); } }
            n = 2
        }
        0x20 => { let t = m.dex.types[c1() as usize]; r[a] = V::bool(matches!(&r[b], V::O(o) if jlib::instance(o, t))); n = 2 }
        0x21 => r[a] = V::int(jlib::array_len(&r[b])? as i32),
        0x22 => {
            let t = m.dex.types[c1() as usize];
            if let Some(k) = class(t) { start(k)? }
            r[aa] = object(t, jlib::fresh(t, class(t).is_some()));
            n = 2
        }
        0x23 => { r[a] = jlib::new_array(m.dex.types[c1() as usize], r[b].i()); n = 2 }
        0x24 | 0x25 => {
            let t = m.dex.types[c1() as usize];
            let regs = if op == 0x24 { let x = c[i + 2]; let all = [x & 15, x >> 4 & 15, x >> 8 & 15, x >> 12, a as u16]; all[..b].iter().map(|x| *x as usize).collect() } else { (c[i + 2] as usize..c[i + 2] as usize + aa).collect::<Vec<_>>() };
            let v = jlib::new_array(t, regs.len() as i32);
            for (k, g) in regs.iter().enumerate() { jlib::array_put(&v, k as i32, r[*g].clone())? }
            *result = v;
            n = 3
        }
        0x26 => {
            let p = (i as i64 + i32at(1) as i64) as usize;
            let (size, count) = (c[p + 1] as usize, c[p + 2] as usize | (c[p + 3] as usize) << 16);
            let raw = unsafe { std::slice::from_raw_parts(c[p + 4..].as_ptr() as *const u8, size * count) };
            for k in 0..count { let mut e = [0u8; 8]; e[..size].copy_from_slice(&raw[k * size..(k + 1) * size]); let v = u64::from_le_bytes(e); let s = 64 - size * 8; jlib::array_put(&r[aa], k as i32, V::N(if size < 4 { ((v << s) as i64 >> s) as i32 as u32 as u64 } else { v }))? }
            n = 3
        }
        0x27 => return Err(if r[aa].null() { jlib::throw("java/lang/NullPointerException", "throw") } else { r[aa].clone() }),
        0x28 => { go(pc, aa as u8 as i8 as i32); return Ok(None) }
        0x29 => { go(pc, s1() as i32); return Ok(None) }
        0x2a => { go(pc, i32at(1)); return Ok(None) }
        0x2b | 0x2c => {
            let p = (i as i64 + i32at(1) as i64) as usize;
            let (count, v) = (c[p + 1] as usize, r[aa].i());
            let at = |k: usize| (c[k] as u32 | (c[k + 1] as u32) << 16) as i32;
            let hit = if op == 0x2b { let k = v as i64 - at(p + 2) as i64; (k >= 0 && k < count as i64).then(|| at(p + 4 + k as usize * 2)) } else { (0..count).find(|k| at(p + 2 + k * 2) == v).map(|k| at(p + 2 + count * 2 + k * 2)) };
            if let Some(d) = hit { go(pc, d); return Ok(None) }
            n = 3
        }
        0x2d..=0x31 => {
            let (x, y) = two();
            let o = match op { 0x2d | 0x2e => r[x].f().partial_cmp(&r[y].f()), 0x2f | 0x30 => r[x].d().partial_cmp(&r[y].d()), _ => Some(r[x].l().cmp(&r[y].l())) };
            r[aa] = V::int(match o { Some(o) => o as i32, None => if op == 0x2d || op == 0x2f { -1 } else { 1 } });
            n = 2
        }
        0x32..=0x3d => {
            let z = op >= 0x38;
            let hit = match (op - 0x32) % 6 {
                k @ 0..=1 => (if z { match &r[aa] { V::N(v) => *v as u32 == 0, _ => false } } else { r[a].same(&r[b]) }) == (k == 0),
                k => { let (x, y) = if z { (r[aa].i(), 0) } else { (r[a].i(), r[b].i()) }; match k { 2 => x < y, 3 => x >= y, 4 => x > y, _ => x <= y } }
            };
            if hit { go(pc, s1() as i32); return Ok(None) }
            n = 2
        }
        0x44..=0x4a => { let (x, y) = two(); let v = jlib::array_get(&r[x], r[y].i())?; r[aa] = v; n = 2 }
        0x4b..=0x51 => { let (x, y) = two(); jlib::array_put(&r[x], r[y].i(), r[aa].clone())?; n = 2 }
        0x52..=0x5f => {
            let f = m.dex.fields[c1() as usize].1;
            let V::O(o) = &r[b] else { return Err(jlib::throw("java/lang/NullPointerException", f)) };
            let jlib::Data::Fields(v) = o.data() else { panic!("field {f} of {}", o.class) };
            if op < 0x59 { let x = v.iter().find(|e| e.0 == f).map(|e| e.1.clone()).unwrap_or(NULL); r[a] = x } else { let x = r[a].clone(); match v.iter_mut().find(|e| e.0 == f) { Some(e) => e.1 = x, None => v.push((f, x)) } }
            n = 2
        }
        0x60..=0x6d => {
            let (t, f) = m.dex.fields[c1() as usize];
            match class(t) {
                None => { if op < 0x67 { r[aa] = jlib::static_field(t, f) } }
                Some(k) => { start(k)?; let s = unsafe { &mut *k.statics.get() }; if op < 0x67 { r[aa] = s.get(f).cloned().unwrap_or(NULL) } else { s.insert(f, r[aa].clone()); } }
            }
            n = 2
        }
        0x6e..=0x72 | 0x74..=0x78 => {
            let q = &m.dex.methods[c1() as usize];
            let kind = if op < 0x74 { op - 0x6e } else { op - 0x74 };         // virtual super direct static interface
            let (raw, count) = if op < 0x74 { let x = c[i + 2]; ([(x & 15) as usize, (x >> 4 & 15) as usize, (x >> 8 & 15) as usize, (x >> 12) as usize, a], b) } else { ([0; 5], aa) };
            let first = c[i + 2] as usize;
            let reg = |k: usize| if op < 0x74 { raw[k] } else { first + k };
            let mut args = Vec::with_capacity(count);
            let mut k = 0;
            if kind != 3 { args.push(r[reg(0)].clone()); k = 1 }
            for w in &q.wide { args.push(r[reg(k)].clone()); k += 1 + *w as usize }
            let mut t = resolve(q);
            if kind != 3 {
                match &args[0] {
                    V::N(_) => return Err(jlib::throw("java/lang/NullPointerException", &q.key)),
                    V::O(o) if kind == 0 || kind == 4 => if class(o.class).is_some() { if let Some(f) = find(o.class, &q.key) { t = Target::Code(f) } },
                    _ => {}
                }
            }
            *result = match t {
                Target::Code(f) => { if kind == 3 { start(f.class)? } run(f, &args)? }
                Target::Host(f) => f(&mut Args { v: &args, method: &q.key })?,
                Target::Missing => { crate::log!("server: {}{} is not provided ({})", q.class, q.key, trace()); return Err(jlib::throw("java/lang/UnsupportedOperationException", &q.key)) }
            };
            n = 3
        }
        0x7b..=0x8f => {
            let v = &r[b];
            r[a] = match op {
                0x7b => V::int(v.i().wrapping_neg()), 0x7c => V::int(!v.i()), 0x7d => V::long(v.l().wrapping_neg()), 0x7e => V::long(!v.l()), 0x7f => V::float(-v.f()), 0x80 => V::double(-v.d()),
                0x81 => V::long(v.i() as i64), 0x82 => V::float(v.i() as f32), 0x83 => V::double(v.i() as f64), 0x84 => V::int(v.l() as i32), 0x85 => V::float(v.l() as f32), 0x86 => V::double(v.l() as f64),
                0x87 => V::int(v.f() as i32), 0x88 => V::long(v.f() as i64), 0x89 => V::double(v.f() as f64), 0x8a => V::int(v.d() as i32), 0x8b => V::long(v.d() as i64), 0x8c => V::float(v.d() as f32),
                0x8d => V::int(v.i() as i8 as i32), 0x8e => V::int(v.i() as u16 as i32), _ => V::int(v.i() as i16 as i32),
            }
        }
        0x90..=0xaf => { let (x, y) = two(); r[aa] = math(op - 0x90, &r[x], &r[y])?; n = 2 }
        0xb0..=0xcf => r[a] = math(op - 0xb0, &r[a], &r[b])?,
        0xd0..=0xd7 => { let k = [0, 1, 2, 3, 4, 5, 6, 7][op as usize - 0xd0]; r[a] = if k == 1 { V::int((s1() as i32).wrapping_sub(r[b].i())) } else { math(k, &r[b], &V::int(s1() as i32))? }; n = 2 }
        0xd8..=0xe2 => { let (x, y) = two(); let v = y as u8 as i8 as i32; let k = op - 0xd8; r[aa] = if k == 1 { V::int(v.wrapping_sub(r[x].i())) } else { math(k, &r[x], &V::int(v))? }; n = 2 }
        _ => panic!("dex instruction {op:02x} in {}", m.name),
    }
    *pc = i + n;
    Ok(None)
}
fn math(k: u8, x: &V, y: &V) -> Res {
    let zero = || jlib::throw("java/lang/ArithmeticException", "divide by zero");
    Ok(match k {
        0..=10 => {
            let (x, y) = (x.i(), y.i());
            V::int(match k { 0 => x.wrapping_add(y), 1 => x.wrapping_sub(y), 2 => x.wrapping_mul(y), 3 | 4 if y == 0 => return Err(zero()), 3 => x.wrapping_div(y), 4 => x.wrapping_rem(y), 5 => x & y, 6 => x | y, 7 => x ^ y, 8 => x.wrapping_shl(y as u32), 9 => x.wrapping_shr(y as u32), _ => (x as u32).wrapping_shr(y as u32) as i32 })
        }
        11..=21 => {
            let x = x.l();
            let s = if k >= 19 { y.i() as u32 } else { 0 };
            let y = if k >= 19 { 0 } else { y.l() };
            V::long(match k { 11 => x.wrapping_add(y), 12 => x.wrapping_sub(y), 13 => x.wrapping_mul(y), 14 | 15 if y == 0 => return Err(zero()), 14 => x.wrapping_div(y), 15 => x.wrapping_rem(y), 16 => x & y, 17 => x | y, 18 => x ^ y, 19 => x.wrapping_shl(s), 20 => x.wrapping_shr(s), _ => (x as u64).wrapping_shr(s) as i64 })
        }
        22..=26 => { let (x, y) = (x.f(), y.f()); V::float(match k { 22 => x + y, 23 => x - y, 24 => x * y, 25 => x / y, _ => x % y }) }
        _ => { let (x, y) = (x.d(), y.d()); V::double(match k { 27 => x + y, 28 => x - y, 29 => x * y, 30 => x / y, _ => x % y }) }
    })
}
