//! The Java side of the game, as seen from its native library.
use crate::{abi::{Args, Table, Va}, font, host, jit::{self, Ctx, Hle}, mem, prefs::{self, Pref}};
use std::cell::RefCell;
use std::collections::HashMap;
use std::sync::{Arc, Mutex, OnceLock};

pub struct Guest(pub u32);
impl Drop for Guest { fn drop(&mut self) { mem::free(self.0) } }
pub enum J { Str(String), Class(String), Plain(String), Bytes(Guest, u32), Buffer(Guest, u32), Label(font::Label, Option<Obj>), Track(crate::audio::Track) }
pub type Obj = Arc<J>;
#[derive(Clone)]
pub enum Arg { I(i32), L(i64), F(f64), O(Option<Obj>) }
impl Arg {
    fn i(&self) -> i32 { match self { Arg::I(v) => *v, Arg::L(v) => *v as i32, _ => 0 } }
    fn f(&self) -> f64 { if let Arg::F(v) = self { *v } else { 0.0 } }
    fn s(&self) -> String { match self { Arg::O(Some(o)) => match &**o { J::Str(s) => s.clone(), _ => String::new() }, _ => String::new() } }
}

// ---- references ----
struct Refs { slots: Vec<Option<Obj>>, free: Vec<u32> }
static REFS: Mutex<Refs> = Mutex::new(Refs { slots: Vec::new(), free: Vec::new() });
thread_local!(static LOCAL: RefCell<Vec<u32>> = const { RefCell::new(Vec::new()) });
fn new_ref(o: Obj) -> u32 { let mut r = REFS.lock().unwrap(); let i = r.free.pop().unwrap_or_else(|| { r.slots.push(None); r.slots.len() as u32 - 1 }); r.slots[i as usize] = Some(o); i * 4 + 0x4000 }
fn drop_ref(h: u32) { if h < 0x4000 { return; } let mut r = REFS.lock().unwrap(); let i = (h - 0x4000) / 4; if let Some(s) = r.slots.get_mut(i as usize) { if let Some(o) = s.take() { r.free.push(i); drop(r); drop(o) } } }
pub fn get(h: u32) -> Option<Obj> { if h < 0x4000 { return None; } REFS.lock().unwrap().slots.get((h as usize - 0x4000) / 4)?.clone() }
fn local(o: Option<Obj>) -> u32 { let Some(o) = o else { return 0 }; let h = new_ref(o); LOCAL.with(|l| l.borrow_mut().push(h)); h }
/// Local references end when the outermost native call returns to Java.
fn end_locals() { let v = LOCAL.with(|l| std::mem::take(&mut *l.borrow_mut())); for h in v { drop_ref(h) } }

#[derive(Clone)]
struct Member { class: String, name: String, sig: String }
static MEMBERS: Mutex<(Vec<Arc<Member>>, Option<HashMap<String, u32>>)> = Mutex::new((Vec::new(), None));
fn member(class: &str, name: &str, sig: &str) -> u32 {
    let mut m = MEMBERS.lock().unwrap();
    let n = m.0.len() as u32;
    let k = format!("{class}.{name}{sig}");
    let id = *m.1.get_or_insert_with(HashMap::new).entry(k).or_insert(n);
    if id == n { m.0.push(Arc::new(Member { class: class.into(), name: name.into(), sig: sig.into() })) }
    id * 4 + 0x100
}
fn member_of(id: u32) -> Arc<Member> { MEMBERS.lock().unwrap().0[(id as usize - 0x100) / 4].clone() }

fn arguments(sig: &str, mut next: impl FnMut(char) -> u64) -> Vec<Arg> {
    let (mut v, mut c) = (Vec::new(), sig[1..].chars());
    while let Some(k) = c.next() {
        match k {
            ')' => break,
            'L' | '[' => { let mut k = k; while k == '[' { k = c.next().unwrap() } if k == 'L' { while c.next() != Some(';') {} } v.push(Arg::O(get(next('L') as u32))) }
            'J' => v.push(Arg::L(next('J') as i64)), 'F' => v.push(Arg::F(f64::from_bits(next('F')))), 'D' => v.push(Arg::F(f64::from_bits(next('D')))), _ => v.push(Arg::I(next(k) as i32)),
        }
    }
    v
}
/// The three call forms: variadic, va_list and jvalue array. FORM is that index, KIND the return type.
extern "win64" fn call<const FORM: u32, const KIND: u32, const FIRST: u32>(c: *mut Ctx) {
    let mut a = Args::new(c);
    a.u();
    let o = a.u();
    let class = if FIRST == 4 { a.u() } else { 0 };
    let m = member_of(a.u());
    let args = match FORM {
        0 | 1 => { let mut va = if FORM == 0 { Va::Call(a) } else { Va::List(a.u()) }; arguments(&m.sig, |k| if matches!(k, 'J' | 'F' | 'D') { va.l() } else { va.u() as u64 }) }
        _ => { let mut p = a.u(); arguments(&m.sig, |k| { let v = mem::r64(p); p += 8; match k { 'J' | 'D' => v, 'F' => (f32::from_bits(v as u32) as f64).to_bits(), _ => v as u32 as u64 } }) }
    };
    let _ = class;
    let r = java(&m, get(o), &args);
    let c = unsafe { &mut *c };
    match KIND { 0 => c.r[0] = match r { Arg::O(o) => local(o), _ => 0 }, 6 => { let v = match r { Arg::L(v) => v, r => r.i() as i64 }; c.r[0] = v as u32; c.r[1] = (v >> 32) as u32 }
        7 => c.r[0] = (r.f() as f32).to_bits(), 8 => { let v = r.f().to_bits(); c.r[0] = v as u32; c.r[1] = (v >> 32) as u32 } 9 => {} _ => c.r[0] = r.i() as u32 }
}

fn text(s: &str) -> Arg { Arg::O(Some(Arc::new(J::Str(s.into())))) }
fn label(l: font::Label) -> Arg { let b = l.mask.as_ref().map(|m| { let p = mem::alloc(m.len().max(1) as u32); mem::put(p, m); Arc::new(J::Buffer(Guest(p), m.len() as u32)) }); Arg::O(Some(Arc::new(J::Label(font::Label { mask: None, ..l }, b)))) }
static EDITS: Mutex<(Vec<(String, Option<Pref>)>, bool)> = Mutex::new((Vec::new(), false));

/// Every Java method the library calls. Services that need the internet do nothing.
fn java(m: &Member, o: Option<Obj>, a: &[Arg]) -> Arg {
    let zero = Arg::I(0);
    let class = m.class.rsplit('/').next().unwrap();
    let edit = |v: Option<Pref>| { EDITS.lock().unwrap().0.push((a[0].s(), v)); Arg::O(o.clone()) };
    match (class, &*m.name) {
        ("TextRenderer", "renderText") => label(font::label(&a[0].s(), a[1].i(), a[2].i(), a[3].i(), a[4].i(), &a[6].s(), true)),
        ("TextRenderer", "measureLines") => label(font::label(&a[0].s(), a[1].i(), a[2].i(), 0, a[3].i(), &a[4].s(), false)),
        (_, "getString") => match prefs::get(&a[0].s()) { Some(Pref::Str(s)) => text(&s), _ => a[1].clone() },
        (_, "getInt") => match prefs::get(&a[0].s()) { Some(Pref::Int(v)) => Arg::I(v), _ => a[1].clone() },
        (_, "getFloat") => match prefs::get(&a[0].s()) { Some(Pref::Float(v)) => Arg::F(v as f64), _ => a[1].clone() },
        (_, "getBoolean") => match prefs::get(&a[0].s()) { Some(Pref::Bool(v)) => Arg::I(v as i32), _ => a[1].clone() },
        ("SharedPreferences", "contains") => Arg::I(prefs::has(&a[0].s()) as i32),
        (_, "putString") => edit(Some(Pref::Str(a[1].s()))), (_, "putInt") => edit(Some(Pref::Int(a[1].i()))), (_, "putFloat") => edit(Some(Pref::Float(a[1].f() as f32))), (_, "putBoolean") => edit(Some(Pref::Bool(a[1].i() != 0))), (_, "remove") => edit(None),
        (_, "clear") => { let mut e = EDITS.lock().unwrap(); e.0.clear(); e.1 = true; Arg::O(o) }
        (_, "commit") => { let mut e = EDITS.lock().unwrap(); let clear = std::mem::take(&mut e.1); let mut v = std::mem::take(&mut e.0); drop(e); Arg::I(prefs::commit(&mut v, clear) as i32) }
        ("AudioTrack", "getMinBufferSize") => Arg::I(crate::audio::minimum(a[0].i(), a[1].i())),
        ("AudioTrack", n) => { let Some(J::Track(t)) = o.as_deref() else { return zero }; match n { "play" => t.play(), "stop" => t.stop(), "write" => { if let Arg::O(Some(b)) = &a[0] { if let J::Bytes(p, n) = &**b { t.write(mem::slice(p.0 + a[1].i() as u32, (a[2].i() as u32).min(*n))) } } return a[2].clone(); } _ => {} } zero }
        ("rct", "getTotalMemory") => Arg::L(2048 << 20), ("rct", "getAvailableMemory") => Arg::L(1024 << 20),
        ("rct", "showKeyboard") => { crate::window::keyboard(true); zero } ("rct", "hideKeyboard") => { crate::window::keyboard(false); zero } ("rct", "isKeyboardOpen") => Arg::I(crate::window::typing() as i32),
        ("rct", "killApp") => { crate::window::close(); zero }
        ("rct", "showSimpleDialog") => { crate::log!("dialog: {} {}", a[0].s(), a[1].s()); zero }
        ("RctWebView" | "InAppStore" | "TapJoyRCT" | "rctSupersonic" | "rctFacebook" | "rctGooglePlus" | "NativeAdsContainer" | "EventTracker" | "NotificationProxy" | "MessagingRegister" | "MusicPlayer" | "rct", _) => { if m.sig.ends_with("String;") { text("") } else if m.sig.ends_with(";") { Arg::O(None) } else if m.sig.ends_with('F') { Arg::F(0.0) } else { zero } }
        _ => { crate::log::once(&format!("java method not provided: {}.{}{}", m.class, m.name, m.sig)); if m.sig.ends_with(';') { Arg::O(None) } else { zero } }
    }
}
fn construct(m: &Member, a: &[Arg]) -> Option<Obj> {
    match &*m.class { "android/media/AudioTrack" => Some(Arc::new(J::Track(crate::audio::Track::new(a[1].i() as u32, a[2].i())))), c => { crate::log::once(&format!("java object not provided: {c}{}", m.sig)); Some(Arc::new(J::Plain(c.into()))) } }
}
fn field(o: Option<Obj>, m: &Member) -> Arg {
    match (o.as_deref(), &*m.name) {
        (Some(J::Label(l, _)), "m_width") => Arg::I(l.w), (Some(J::Label(l, _)), "m_height") => Arg::I(l.h), (Some(J::Label(l, _)), "m_descender") => Arg::I(l.descender), (Some(J::Label(_, b)), "m_buffer") => Arg::O(b.clone()),
        _ => { crate::log::once(&format!("java field not provided: {}.{} {}", m.class, m.name, m.sig)); Arg::I(0) }
    }
}
fn class_name(o: &J) -> String { match o { J::Str(_) => "java/lang/String".into(), J::Class(_) => "java/lang/Class".into(), J::Plain(c) => c.clone(), J::Bytes(..) => "[B".into(), J::Buffer(..) => "java/nio/ByteBuffer".into(), J::Label(..) => "com/atari/mobile/rct4m/text/TextRender".into(), J::Track(_) => "android/media/AudioTrack".into() } }
fn class_of(h: u32) -> String { match get(h).as_deref() { Some(J::Class(c)) => c.clone(), _ => String::new() } }
fn string(h: u32) -> String { match get(h).as_deref() { Some(J::Str(s)) => s.clone(), _ => String::new() } }

static ENV: OnceLock<(u32, u32)> = OnceLock::new();
pub fn vm() -> u32 { ENV.get().unwrap().1 }
pub fn env() -> u32 { ENV.get().unwrap().0 }
pub fn plain(c: &str) -> Obj { Arc::new(J::Plain(c.into())) }
pub fn str(s: &str) -> Obj { Arc::new(J::Str(s.into())) }

/// Call one of the library's Java_... functions. Objects become local references.
pub enum In<'a> { I(i32), F(f32), S(&'a str), O(Obj) }
pub fn native(c: &mut Ctx, name: &str, a: &[In]) -> u32 {
    let f = crate::elf::lib().find(&if name.starts_with("JNI") { name.into() } else { format!("Java_com_atari_mobile_rct4m_MyJNIInterface_{name}") });
    assert!(f != 0, "the library has no {name}");
    let mut v = vec![env(), local(Some(Arc::new(J::Class("com/atari/mobile/rct4m/MyJNIInterface".into()))))];
    for x in a { v.push(match x { In::I(i) => *i as u32, In::F(f) => f.to_bits(), In::S(s) => local(Some(str(s))), In::O(o) => local(Some(o.clone())) }) }
    let r = jit::call(c, f, &v);
    end_locals();
    r
}

extern "win64" fn missing<const N: u32>(c: *mut Ctx) { crate::fatal(&format!("JNI function {N} is not provided"), c) }
pub fn init() {
    let mut t = Table::new();
    host! { t;
        GetVersion => |a| 0x10006; FindClass => |a| { a.u(); let n = a.s(); local(Some(Arc::new(J::Class(n)))) };
        ExceptionOccurred => |a| 0; ExceptionDescribe => |a| (); ExceptionClear => |a| (); ExceptionCheck => |a| 0; PushLocalFrame => |a| 0; PopLocalFrame => |a| { a.u(); a.u() }; EnsureLocalCapacity => |a| 0;
        NewGlobalRef => |a| { a.u(); get(a.u()).map(new_ref).unwrap_or(0) }; DeleteGlobalRef => |a| { a.u(); drop_ref(a.u()) }; DeleteLocalRef => |a| { a.u(); let h = a.u(); LOCAL.with(|l| { let mut l = l.borrow_mut(); if let Some(i) = l.iter().rposition(|x| *x == h) { l.swap_remove(i); drop(l); drop_ref(h) } }) }; NewLocalRef => |a| { a.u(); local(get(a.u())) };
        IsSameObject => |a| { a.u(); let (x, y) = (get(a.u()), get(a.u())); match (x, y) { (Some(x), Some(y)) => Arc::ptr_eq(&x, &y), (None, None) => true, _ => false } };
        GetObjectClass => |a| { a.u(); let c = get(a.u()).map(|o| class_name(&o)); local(c.map(|c| Arc::new(J::Class(c)))) }; IsInstanceOf => |a| 1;
        GetMethodID => |a| { a.u(); let c = class_of(a.u()); member(&c, &a.s(), &a.s()) }; GetStaticMethodID => |a| { a.u(); let c = class_of(a.u()); member(&c, &a.s(), &a.s()) }; GetFieldID => |a| { a.u(); let c = class_of(a.u()); member(&c, &a.s(), &a.s()) }; GetStaticFieldID => |a| { a.u(); let c = class_of(a.u()); member(&c, &a.s(), &a.s()) };
        NewObject => |a| { a.u(); a.u(); let m = member_of(a.u()); let mut va = Va::Call(a.take()); let v = arguments(&m.sig, |k| if matches!(k, 'J' | 'F' | 'D') { va.l() } else { va.u() as u64 }); local(construct(&m, &v)) };
        NewObjectV => |a| { a.u(); a.u(); let m = member_of(a.u()); let mut va = Va::List(a.u()); let v = arguments(&m.sig, |k| if matches!(k, 'J' | 'F' | 'D') { va.l() } else { va.u() as u64 }); local(construct(&m, &v)) };
        GetObjectField => |a| { a.u(); let o = get(a.u()); match field(o, &member_of(a.u())) { Arg::O(o) => local(o), _ => 0 } }; GetIntField => |a| { a.u(); let o = get(a.u()); field(o, &member_of(a.u())).i() };
        GetStaticObjectField => |a| { a.u(); a.u(); let m = member_of(a.u()); local(Some(plain(m.sig.trim_start_matches('L').trim_end_matches(';')))) }; GetStaticIntField => |a| 0;
        NewStringUTF => |a| { a.u(); let p = a.u(); if p == 0 { 0 } else { local(Some(str(&mem::text(p)))) } };
        GetStringUTFLength => |a| { a.u(); string(a.u()).len() as u32 }; GetStringLength => |a| { a.u(); string(a.u()).encode_utf16().count() as u32 };
        GetStringUTFChars => |a| { a.u(); let s = string(a.u()); let c = a.u(); if c != 0 { mem::w8(c, 1) } mem::new_text(&s) }; ReleaseStringUTFChars => |a| { a.u(); a.u(); mem::free(a.u()) };
        GetArrayLength => |a| { a.u(); match get(a.u()).as_deref() { Some(J::Bytes(_, n)) => *n, _ => 0 } }; NewByteArray => |a| { a.u(); let n = a.u(); local(Some(Arc::new(J::Bytes(Guest(mem::calloc(n.max(1))), n)))) };
        GetByteArrayElements => |a| { a.u(); let o = get(a.u()); let c = a.u(); if c != 0 { mem::w8(c, 0) } match o.as_deref() { Some(J::Bytes(p, _)) => p.0, _ => 0 } }; ReleaseByteArrayElements => |a| (); GetPrimitiveArrayCritical => |a| { a.u(); match get(a.u()).as_deref() { Some(J::Bytes(p, _)) => p.0, _ => 0 } }; ReleasePrimitiveArrayCritical => |a| ();
        GetByteArrayRegion => |a| { a.u(); let o = get(a.u()); let (s, n, d) = (a.u(), a.u(), a.u()); if let Some(J::Bytes(p, _)) = o.as_deref() { mem::put(d, mem::slice(p.0 + s, n)) } }; SetByteArrayRegion => |a| { a.u(); let o = get(a.u()); let (s, n, d) = (a.u(), a.u(), a.u()); if let Some(J::Bytes(p, _)) = o.as_deref() { mem::put(p.0 + s, mem::slice(d, n)) } };
        RegisterNatives => |a| 0; MonitorEnter => |a| 0; MonitorExit => |a| 0; GetJavaVM => |a| { a.u(); mem::w32(a.u(), vm()); 0 };
        GetDirectBufferAddress => |a| { a.u(); match get(a.u()).as_deref() { Some(J::Buffer(p, _)) => p.0, _ => 0 } }; GetDirectBufferCapacity => |a| { a.u(); match get(a.u()).as_deref() { Some(J::Buffer(_, n)) => *n as u64, _ => u64::MAX } };
        AttachCurrentThread => |a| { a.u(); mem::w32(a.u(), env()); 0 }; DetachCurrentThread => |a| { end_locals(); 0 }; GetEnv => |a| { a.u(); mem::w32(a.u(), env()); 0 };
    }
    let table = mem::calloc(233 * 4);
    for i in 0..233 { mem::w32(table + i * 4, jit::stub("JNI", missing::<0>)) }
    const AT: &[(u32, &str)] = &[(4, "GetVersion"), (6, "FindClass"), (15, "ExceptionOccurred"), (16, "ExceptionDescribe"), (17, "ExceptionClear"), (19, "PushLocalFrame"), (20, "PopLocalFrame"), (21, "NewGlobalRef"), (22, "DeleteGlobalRef"), (23, "DeleteLocalRef"), (24, "IsSameObject"), (25, "NewLocalRef"), (26, "EnsureLocalCapacity"),
        (28, "NewObject"), (29, "NewObjectV"), (31, "GetObjectClass"), (32, "IsInstanceOf"), (33, "GetMethodID"), (94, "GetFieldID"), (95, "GetObjectField"), (100, "GetIntField"), (113, "GetStaticMethodID"), (144, "GetStaticFieldID"), (145, "GetStaticObjectField"), (150, "GetStaticIntField"),
        (164, "GetStringLength"), (167, "NewStringUTF"), (168, "GetStringUTFLength"), (169, "GetStringUTFChars"), (170, "ReleaseStringUTFChars"), (171, "GetArrayLength"), (176, "NewByteArray"), (184, "GetByteArrayElements"), (192, "ReleaseByteArrayElements"), (200, "GetByteArrayRegion"), (208, "SetByteArrayRegion"),
        (215, "RegisterNatives"), (217, "MonitorEnter"), (218, "MonitorExit"), (219, "GetJavaVM"), (222, "GetPrimitiveArrayCritical"), (223, "ReleasePrimitiveArrayCritical"), (226, "NewGlobalRef"), (227, "DeleteGlobalRef"), (228, "ExceptionCheck"), (230, "GetDirectBufferAddress"), (231, "GetDirectBufferCapacity")];
    for (i, n) in AT { mem::w32(table + i * 4, jit::stub(n, t[n])) }
    macro_rules! calls { ($($k:literal)*) => { $( for (i, f) in [(34 + $k * 3, [call::<0, $k, 3> as Hle, call::<1, $k, 3>, call::<2, $k, 3>]), (64 + $k * 3, [call::<0, $k, 4>, call::<1, $k, 4>, call::<2, $k, 4>]), (114 + $k * 3, [call::<0, $k, 3>, call::<1, $k, 3>, call::<2, $k, 3>])] { for (n, f) in f.iter().enumerate() { mem::w32(table + (i + n as u32) * 4, jit::stub("CallMethod", *f)) } } )* } }
    calls!(0 1 2 3 4 5 6 7 8 9);
    let machine = mem::calloc(8 * 4);
    for (i, n) in [(4, "AttachCurrentThread"), (5, "DetachCurrentThread"), (6, "GetEnv"), (7, "AttachCurrentThread")] { mem::w32(machine + i * 4, jit::stub(n, t[n])) }
    let p = mem::calloc(8);
    mem::w32(p, table); mem::w32(p + 4, machine);
    let _ = ENV.set((p, p + 4));
}

// ---- files inside the game package ----
struct Open { data: Vec<u8>, pos: usize }
static OPEN: Mutex<Option<HashMap<u32, Open>>> = Mutex::new(None);
static DIRS: Mutex<Option<HashMap<u32, (Vec<u32>, usize)>>> = Mutex::new(None);
pub fn assets(t: &mut Table) {
    use crate::assets::game;
    host! { t;
        AAssetManager_fromJava => |a| 0x1000;
        AAssetManager_open => |a| { a.u(); let n = a.s(); let g = game(); match g.find(&format!("assets/{n}")).and_then(|e| g.bytes(e).ok()) { Some(data) => { let id = mem::calloc(16); OPEN.lock().unwrap().get_or_insert_with(HashMap::new).insert(id, Open { data, pos: 0 }); id } None => 0 } };
        AAsset_getLength => |a| { let h = a.u(); OPEN.lock().unwrap().get_or_insert_with(HashMap::new).get(&h).map(|o| o.data.len() as u32).unwrap_or(0) };
        AAsset_read => |a| { let (h, p, n) = (a.u(), a.u(), a.u() as usize); match OPEN.lock().unwrap().get_or_insert_with(HashMap::new).get_mut(&h) { Some(o) => { let k = n.min(o.data.len() - o.pos); mem::put(p, &o.data[o.pos..o.pos + k]); o.pos += k; k as i32 } None => -1 } };
        AAsset_close => |a| { let h = a.u(); if OPEN.lock().unwrap().get_or_insert_with(HashMap::new).remove(&h).is_some() { mem::free(h) } };
        AAsset_openFileDescriptor => |a| -1;
        AAssetManager_openDir => |a| { a.u(); let p = format!("assets/{}/", a.s().trim_end_matches('/')); let v = game().entries.iter().filter_map(|e| e.name.strip_prefix(&p)).filter(|r| !r.is_empty() && !r.contains('/')).map(mem::new_text).collect(); let id = mem::calloc(16); DIRS.lock().unwrap().get_or_insert_with(HashMap::new).insert(id, (v, 0)); id };
        AAssetDir_getNextFileName => |a| { let h = a.u(); match DIRS.lock().unwrap().get_or_insert_with(HashMap::new).get_mut(&h) { Some((v, i)) if *i < v.len() => { *i += 1; v[*i - 1] } _ => 0 } };
        AAssetDir_rewind => |a| { let h = a.u(); if let Some(d) = DIRS.lock().unwrap().get_or_insert_with(HashMap::new).get_mut(&h) { d.1 = 0 } };
        AAssetDir_close => |a| { let h = a.u(); if let Some((v, _)) = DIRS.lock().unwrap().get_or_insert_with(HashMap::new).remove(&h) { for p in v { mem::free(p) } mem::free(h) } };
        slCreateEngine => |a| 12;
    }
}
