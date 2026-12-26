//! pthread on Windows threads. Mutexes and condition variables live in the guest's own words.
use crate::{abi::Table, host, jit::{self, Ctx}, libc, mem};
use std::collections::HashMap;
use std::sync::atomic::{AtomicU32, Ordering::SeqCst};
use std::sync::{Arc, Condvar, Mutex, OnceLock};
use std::time::Duration;

type Wait = extern "system" fn(*const u32, *const u32, usize, u32) -> i32;
type Wake = extern "system" fn(*const u32);
struct Api { wait: Wait, one: Wake, all: Wake }
fn api() -> &'static Api {
    static A: OnceLock<Api> = OnceLock::new();
    A.get_or_init(|| unsafe {
        let f = |n: &std::ffi::CStr| crate::gl::library(c"kernelbase.dll", n).unwrap_or_else(|| crate::stop("Windows 10 or newer is required."));
        Api { wait: std::mem::transmute(f(c"WaitOnAddress")), one: std::mem::transmute(f(c"WakeByAddressSingle")), all: std::mem::transmute(f(c"WakeByAddressAll")) }
    })
}
fn word(a: u32) -> &'static AtomicU32 { unsafe { &*(mem::host(a) as *const AtomicU32) } }
fn wait(a: u32, seen: u32, ms: u32) { (api().wait)(mem::host(a) as _, &seen, 4, ms); }

// ---- contexts ----
static NEXT: AtomicU32 = AtomicU32::new(1);
/// A guest thread context with its own stack.
pub fn context(stack: u32) -> Box<Ctx> {
    let size = (stack.max(0x40000) + 0xffff) & !0xffff;
    let at = mem::map_new(size);
    let tls = mem::calloc(1024);
    let id = NEXT.fetch_add(1, SeqCst);
    let mut c: Box<Ctx> = Box::new(unsafe { std::mem::zeroed() });
    c.r[13] = at + size - 64;
    c.tls = tls;
    c.errno = tls + 8;
    c.id = id;
    c.stack = (at, size);
    ALL.lock().unwrap().push(&*c as *const Ctx as usize);
    c
}
/// Every live guest thread, for diagnosis.
pub static ALL: Mutex<Vec<usize>> = Mutex::new(Vec::new());
pub fn release(c: &Ctx) { ALL.lock().unwrap().retain(|p| *p != c as *const Ctx as usize); mem::unmap(c.stack.0, c.stack.1); mem::free(c.tls) }

struct Shared { result: Mutex<Option<u32>>, done: Condvar }
static THREADS: Mutex<Option<HashMap<u32, Arc<Shared>>>> = Mutex::new(None);
static KEYS: Mutex<Vec<u32>> = Mutex::new(Vec::new());

fn start(f: u32, arg: u32, stack: u32) -> u32 {
    let mut c = context(stack);
    let id = c.id;
    let shared = Arc::new(Shared { result: Mutex::new(None), done: Condvar::new() });
    THREADS.lock().unwrap().get_or_insert_with(HashMap::new).insert(id, shared.clone());
    std::thread::Builder::new().stack_size(512 << 10).spawn(move || {
        let r = jit::call(&mut c, f, &[arg]);
        let keys = KEYS.lock().unwrap().clone();
        for (k, d) in keys.iter().enumerate() {
            let at = c.tls + 256 + k as u32 * 4;
            let v = mem::r32(at);
            if v != 0 && *d > 1 { mem::w32(at, 0); jit::call(&mut c, *d, &[v]); }
        }
        release(&c);
        *shared.result.lock().unwrap() = Some(r);
        shared.done.notify_all();
    }).expect("thread");
    id
}

// ---- mutex word: owner in the high half, kind in bits 14 and 15 as on Android, depth in bits 2 to 13 ----
const RECURSIVE: u32 = 0x4000;
fn try_lock(c: &Ctx, m: u32) -> bool {
    let w = word(m);
    let v = w.load(SeqCst);
    if v >> 16 == 0 { return w.compare_exchange(v, c.id << 16 | v & 0xc000 | 4, SeqCst, SeqCst).is_ok(); }
    // A normal mutex is not recursive. The game locks one twice to sleep until another thread unlocks it.
    if v >> 16 == c.id && v & 0xc000 == RECURSIVE { return w.fetch_add(4, SeqCst) != 0; }
    false
}
pub fn lock(c: &Ctx, m: u32) {
    let mut spins = 0;
    while !try_lock(c, m) {
        spins += 1;
        if spins < 60 { std::hint::spin_loop(); continue }
        let w = word(m);
        let v = w.load(SeqCst);
        if v >> 16 == 0 { continue }
        let marked = v | 1;                          // bit 0: someone sleeps on this word
        if v == marked || w.compare_exchange(v, marked, SeqCst, SeqCst).is_ok() { wait(m, marked, 50) }
    }
}
pub fn unlock(c: &Ctx, m: u32) {
    let w = word(m);
    loop {
        let v = w.load(SeqCst);
        if v >> 16 == 0 || v & 0xc000 != 0 && v >> 16 != c.id { return; }
        if v >> 2 & 0xfff > 1 { if w.compare_exchange(v, v - 4, SeqCst, SeqCst).is_ok() { return } continue }
        if w.compare_exchange(v, v & 0xc000, SeqCst, SeqCst).is_ok() { if v & 1 != 0 { (api().one)(mem::host(m) as _) } return }
    }
}
fn cond_wait(c: &Ctx, v: u32, m: u32, ms: u32) -> i32 {
    let w = word(v);
    let seen = w.load(SeqCst);
    let mut depth = 0;
    while word(m).load(SeqCst) >> 16 == c.id { unlock(c, m); depth += 1 }
    let begin = std::time::Instant::now();
    let mut late = false;
    while w.load(SeqCst) == seen {
        let left = if ms == u32::MAX { u32::MAX } else { ms.saturating_sub(begin.elapsed().as_millis() as u32) };
        if left == 0 { late = true; break }
        wait(v, seen, left);
        if ms == u32::MAX && w.load(SeqCst) == seen { continue }
    }
    for _ in 0..depth { lock(c, m) }
    if late { 110 } else { 0 }
}
fn wake(v: u32, all: bool) { word(v).fetch_add(1, SeqCst); if all { (api().all)(mem::host(v) as _) } else { (api().one)(mem::host(v) as _) } }

pub fn register(t: &mut Table) {
    host! { t;
        pthread_mutex_init => |a| { let (m, k) = (a.u(), a.u()); mem::w32(m, if k != 0 { (mem::r32(k) & 3) << 14 } else { 0 }); 0 };
        pthread_mutex_destroy => |a| 0;
        pthread_mutex_lock => |a| { let m = a.u(); lock(a.ctx(), m); 0 };
        pthread_mutex_trylock => |a| { let m = a.u(); if try_lock(a.ctx(), m) { 0 } else { 16 } };
        pthread_mutex_unlock => |a| { let m = a.u(); unlock(a.ctx(), m); 0 };
        pthread_mutexattr_init => |a| { let p = a.u(); mem::w32(p, 0); 0 }; pthread_mutexattr_settype => |a| { let (p, k) = (a.u(), a.u()); mem::w32(p, k); 0 }; pthread_mutexattr_destroy => |a| 0;
        pthread_cond_init => |a| { let v = a.u(); mem::w32(v, 0); 0 };
        pthread_cond_destroy => |a| 0;
        pthread_cond_wait => |a| { let (v, m) = (a.u(), a.u()); cond_wait(a.ctx(), v, m, u32::MAX) };
        pthread_cond_timedwait => |a| {
            let (v, m, t) = (a.u(), a.u(), a.u());
            let until = Duration::new(mem::r32(t) as u64, mem::r32(t + 4) % 1_000_000_000);
            cond_wait(a.ctx(), v, m, until.saturating_sub(libc::now()).as_millis().min(1 << 30) as u32)
        };
        pthread_cond_signal => |a| { let v = a.u(); wake(v, false); 0 };
        pthread_cond_broadcast => |a| { let v = a.u(); wake(v, true); 0 };
        pthread_key_create => |a| { let (p, d) = (a.u(), a.u()); let mut k = KEYS.lock().unwrap(); assert!(k.len() < 190, "too many thread keys"); mem::w32(p, k.len() as u32); k.push(d.max(1)); 0 };
        pthread_key_delete => |a| 0;
        pthread_getspecific => |a| { let k = a.u(); if k < 190 { mem::r32(a.ctx().tls + 256 + k * 4) } else { 0 } };
        pthread_setspecific => |a| { let (k, v) = (a.u(), a.u()); if k < 190 { mem::w32(a.ctx().tls + 256 + k * 4, v); 0 } else { 22 } };
        pthread_self => |a| a.ctx().id;
        pthread_create => |a| { let (p, attr, f, arg) = (a.u(), a.u(), a.u(), a.u()); let stack = if attr != 0 { mem::r32(attr + 8) } else { 0 }; let id = start(f, arg, if stack == 0 { 1 << 20 } else { stack }); mem::w32(p, id); 0 };
        pthread_join => |a| {
            let (id, p) = (a.u(), a.u());
            let t = THREADS.lock().unwrap().get_or_insert_with(HashMap::new).remove(&id);
            match t { None => 3, Some(s) => { let mut g = s.result.lock().unwrap(); while g.is_none() { g = s.done.wait(g).unwrap() } if p != 0 { mem::w32(p, g.unwrap()) } 0 } }
        };
        pthread_detach => |a| { let id = a.u(); THREADS.lock().unwrap().get_or_insert_with(HashMap::new).remove(&id); 0 };
        pthread_once => |a| {
            let (p, f) = (a.u(), a.u());
            loop {
                match word(p).compare_exchange(0, 1, SeqCst, SeqCst) {
                    Ok(_) => { jit::call(a.ctx(), f, &[]); word(p).store(2, SeqCst); break }
                    Err(2) => break,
                    _ => std::thread::sleep(Duration::from_millis(1)),
                }
            }
            0
        };
        pthread_attr_init => |a| { let p = a.u(); mem::slice(p, 24).fill(0); 0 }; pthread_attr_destroy => |a| 0;
        pthread_attr_setstacksize => |a| { let (p, n) = (a.u(), a.u()); mem::w32(p + 8, n); 0 };
        pthread_setschedparam => |a| 0; sched_get_priority_min => |a| 0; sched_get_priority_max => |a| 0;
        sched_yield => |a| { std::thread::yield_now(); 0 };
    }
}
