//! OpenGL ES 2 calls of the game on the desktop driver.
use crate::{abi::{Args, Table}, host, mem};
use std::cell::Cell;


#[link(name = "opengl32")]
extern "system" { fn wglGetProcAddress(n: *const u8) -> *const u8; }
#[link(name = "kernel32")]
extern "system" { fn GetProcAddress(m: *const u8, n: *const u8) -> *const u8; fn LoadLibraryA(n: *const u8) -> *const u8; }
/// A function of a Windows library that older systems may lack.
pub fn library(dll: &std::ffi::CStr, name: &std::ffi::CStr) -> Option<*const u8> { unsafe { let m = LoadLibraryA(dll.as_ptr() as _); if m.is_null() { return None; } let p = GetProcAddress(m, name.as_ptr() as _); (!p.is_null()).then_some(p) } }
pub fn address(n: &str) -> usize {
    let c = format!("{n}\0");
    unsafe {
        let p = wglGetProcAddress(c.as_ptr());
        if (p as usize) > 3 && p as isize != -1 { return p as usize; }
        let p = GetProcAddress(LoadLibraryA(c"opengl32.dll".as_ptr() as _), c.as_ptr());
        if p.is_null() { crate::stop(&format!("The graphics driver has no {n}. Please update it.")) }
        p as usize
    }
}
type P = *const u8;
thread_local! { static BOUND_TEXTURE: Cell<u32> = const { Cell::new(0) }; static TEXTURES: std::cell::RefCell<std::collections::HashMap<u32, i32>> = std::cell::RefCell::new(Default::default()); }
/// Size of the main level of every texture, for the statistics in the log.
fn note(bytes: i32) { TEXTURES.with(|t| { let mut t = t.borrow_mut(); let e = t.entry(BOUND_TEXTURE.get()).or_insert(0); *e = bytes.max(*e) }) }
pub fn textures() -> (usize, i64) { TEXTURES.with(|t| { let t = t.borrow(); (t.len(), t.values().map(|v| *v as i64).sum()) }) }
thread_local! { static BOUND: Cell<(u32, u32)> = const { Cell::new((0, 0)) }; }
fn ptr(a: u32) -> P { if a == 0 { std::ptr::null() } else { mem::host(a) } }
/// Vertex data is an offset while a buffer is bound, otherwise an address in guest memory.
fn source(a: u32, elements: bool) -> P { let b = BOUND.get(); if (if elements { b.1 } else { b.0 }) != 0 { a as usize as P } else { ptr(a) } }

macro_rules! f { ($n:ident($($t:ty),*) $(-> $r:ty)?) => {{ static F: std::sync::OnceLock<usize> = std::sync::OnceLock::new(); let p = *F.get_or_init(|| $crate::gl::address(stringify!($n))); unsafe { std::mem::transmute::<usize, extern "system" fn($($t),*) $(-> $r)?>(p) } }} }
pub(crate) use f;

/// The shaders are written for OpenGL ES. Desktop GLSL needs no precision words.
fn shader(s: &str) -> String {
    let mut o = String::from("#version 120\n#define lowp\n#define mediump\n#define highp\n");
    for l in s.lines() {
        let t = l.trim_start();
        if t.starts_with("precision ") || t.starts_with("#version") || t.starts_with("#extension") { o.push('\n'); continue }
        o += l; o.push('\n');
    }
    o
}
fn strings(count: u32, list: u32, lens: u32) -> String { (0..count).map(|i| { let p = mem::r32(list + i * 4); let n = if lens != 0 { mem::r32(lens + i * 4) as i32 } else { -1 }; if n >= 0 { String::from_utf8_lossy(mem::slice(p, n as u32)).into_owned() } else { mem::text(p) } }).collect() }

/// Diagnosis with --gl: count calls and report the first errors with their caller.
pub static CHECK: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
pub static NAMES: std::sync::Mutex<Vec<(&'static str, crate::jit::Hle, u32)>> = std::sync::Mutex::new(Vec::new());
extern "win64" fn checked<const N: usize>(c: *mut crate::jit::Ctx) {
    let args: [u32; 4] = unsafe { [(*c).r[0], (*c).r[1], (*c).r[2], (*c).r[3]] };
    let (name, f) = { let mut n = NAMES.lock().unwrap(); n[N].2 += 1; (n[N].0, n[N].1) };
    f(c);
    if matches!(name, "glScissor" | "glViewport") { crate::log::once(&format!("{name} {:?} from {}", args.map(|v| v as i32), crate::elf::name(unsafe { (*c).r[14] }))) }
    let e = f!(glGetError() -> u32)();
    if e != 0 { crate::log::once(&format!("GL error {e:x} in {name}{args:x?} from {}", crate::elf::name(unsafe { (*c).r[14] }))) }
}
pub fn check(t: &mut Table) {
    macro_rules! wrap { ($($n:literal)*) => { [$(checked::<$n> as crate::jit::Hle),*] } }
    let w = wrap!(0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33 34 35 36 37 38 39 40 41 42 43 44 45 46 47 48 49 50 51 52 53 54 55 56 57 58 59 60 61 62 63 64 65 66 67 68 69);
    let mut v = NAMES.lock().unwrap();
    for (n, f) in t.iter_mut().filter(|e| e.0.starts_with("gl")) { v.push((n, *f, 0)); *f = w[v.len() - 1] }
}
pub fn register(t: &mut Table) {
    host! { t;
        glDisable => |a| f!(glDisable(u32))(a.u()); glEnable => |a| f!(glEnable(u32))(a.u()); glDepthMask => |a| f!(glDepthMask(u8))(a.u() as u8); glActiveTexture => |a| f!(glActiveTexture(u32))(a.u());
        glUniform1f => |a| f!(glUniform1f(i32, f32))(a.i(), a.f()); glUniform2f => |a| f!(glUniform2f(i32, f32, f32))(a.i(), a.f(), a.f()); glUniform3f => |a| f!(glUniform3f(i32, f32, f32, f32))(a.i(), a.f(), a.f(), a.f()); glUniform4f => |a| f!(glUniform4f(i32, f32, f32, f32, f32))(a.i(), a.f(), a.f(), a.f(), a.f());
        glUniform1i => |a| f!(glUniform1i(i32, i32))(a.i(), a.i()); glUniform2fv => |a| f!(glUniform2fv(i32, i32, P))(a.i(), a.i(), ptr(a.u())); glUniform4fv => |a| f!(glUniform4fv(i32, i32, P))(a.i(), a.i(), ptr(a.u())); glUniformMatrix4fv => |a| f!(glUniformMatrix4fv(i32, i32, u8, P))(a.i(), a.i(), a.u() as u8, ptr(a.u()));
        glBindTexture => |a| { let (t, i) = (a.u(), a.u()); BOUND_TEXTURE.set(i); f!(glBindTexture(u32, u32))(t, i) };
        glBindBuffer => |a| { let (t, b) = (a.u(), a.u()); let mut s = BOUND.get(); if t == 0x8893 { s.1 = b } else { s.0 = b } BOUND.set(s); f!(glBindBuffer(u32, u32))(t, b) };
        glVertexAttribPointer => |a| f!(glVertexAttribPointer(u32, i32, u32, u8, i32, P))(a.u(), a.i(), a.u(), a.u() as u8, a.i(), source(a.u(), false));
        glDrawElements => |a| f!(glDrawElements(u32, i32, u32, P))(a.u(), a.i(), a.u(), source(a.u(), true)); glDrawArrays => |a| f!(glDrawArrays(u32, i32, i32))(a.u(), a.i(), a.i());
        glClear => |a| f!(glClear(u32))(a.u()); glBlendFunc => |a| f!(glBlendFunc(u32, u32))(a.u(), a.u()); glDepthFunc => |a| f!(glDepthFunc(u32))(a.u()); glFlush => |a| f!(glFlush())();
        glColorMask => |a| f!(glColorMask(u8, u8, u8, u8))(a.u() as u8, a.u() as u8, a.u() as u8, a.u() as u8); glClearColor => |a| f!(glClearColor(f32, f32, f32, f32))(a.f(), a.f(), a.f(), a.f());
        glGenTextures => |a| f!(glGenTextures(i32, P))(a.i(), ptr(a.u())); glDeleteTextures => |a| { let (n, p) = (a.i(), a.u()); for i in 0..n as u32 { TEXTURES.with(|t| t.borrow_mut().remove(&mem::r32(p + i * 4))); } f!(glDeleteTextures(i32, P))(n, ptr(p)) };
        glTexImage2D => |a| { let (t, l, i, w, h, b, k, y, p) = (a.u(), a.i(), a.i(), a.i(), a.i(), a.i(), a.u(), a.u(), a.u()); note(w * h * match (y, k) { (0x1401, 0x1908) => 4, (0x1401, 0x1907) => 3, (0x1401, 0x1906 | 0x1909) => 1, _ => 2 }); f!(glTexImage2D(u32, i32, i32, i32, i32, i32, u32, u32, P))(t, l, i, w, h, b, k, y, ptr(p)) };
        glTexSubImage2D => |a| f!(glTexSubImage2D(u32, i32, i32, i32, i32, i32, u32, u32, P))(a.u(), a.i(), a.i(), a.i(), a.i(), a.i(), a.u(), a.u(), ptr(a.u()));
        glCompressedTexImage2D => |a| { let (t, l, k, w, h, b, n, p) = (a.u(), a.i(), a.u(), a.i(), a.i(), a.i(), a.i(), a.u()); crate::log::once(&format!("compressed texture format {k:x}")); f!(glCompressedTexImage2D(u32, i32, u32, i32, i32, i32, i32, P))(t, l, if k == 0x8d64 { 0x9274 } else { k }, w, h, b, n, ptr(p)) };
        glTexParameteri => |a| f!(glTexParameteri(u32, u32, i32))(a.u(), a.u(), a.i()); glPixelStorei => |a| f!(glPixelStorei(u32, i32))(a.u(), a.i()); glGenerateMipmap => |a| f!(glGenerateMipmap(u32))(a.u());
        glGetIntegerv => |a| f!(glGetIntegerv(u32, P))(a.u(), ptr(a.u()));
        glGenFramebuffers => |a| f!(glGenFramebuffers(i32, P))(a.i(), ptr(a.u())); glDeleteFramebuffers => |a| f!(glDeleteFramebuffers(i32, P))(a.i(), ptr(a.u())); glBindFramebuffer => |a| f!(glBindFramebuffer(u32, u32))(a.u(), a.u());
        glFramebufferTexture2D => |a| f!(glFramebufferTexture2D(u32, u32, u32, u32, i32))(a.u(), a.u(), a.u(), a.u(), a.i()); glCheckFramebufferStatus => |a| f!(glCheckFramebufferStatus(u32) -> u32)(a.u());
        glGenRenderbuffers => |a| f!(glGenRenderbuffers(i32, P))(a.i(), ptr(a.u())); glBindRenderbuffer => |a| f!(glBindRenderbuffer(u32, u32))(a.u(), a.u()); glRenderbufferStorage => |a| f!(glRenderbufferStorage(u32, u32, i32, i32))(a.u(), a.u(), a.i(), a.i()); glFramebufferRenderbuffer => |a| f!(glFramebufferRenderbuffer(u32, u32, u32, u32))(a.u(), a.u(), a.u(), a.u());
        glReadPixels => |a| f!(glReadPixels(i32, i32, i32, i32, u32, u32, P))(a.i(), a.i(), a.i(), a.i(), a.u(), a.u(), ptr(a.u())); glViewport => |a| f!(glViewport(i32, i32, i32, i32))(a.i(), a.i(), a.i(), a.i()); glScissor => |a| f!(glScissor(i32, i32, i32, i32))(a.i(), a.i(), a.i(), a.i());
        glGenBuffers => |a| f!(glGenBuffers(i32, P))(a.i(), ptr(a.u())); glDeleteBuffers => |a| f!(glDeleteBuffers(i32, P))(a.i(), ptr(a.u())); glBufferData => |a| f!(glBufferData(u32, isize, P, u32))(a.u(), a.u() as isize, ptr(a.u()), a.u()); glBufferSubData => |a| f!(glBufferSubData(u32, isize, isize, P))(a.u(), a.u() as isize, a.u() as isize, ptr(a.u()));
        glGetAttribLocation => |a| { let (p, n) = (a.u(), a.u()); location(p, n, true) }; glGetUniformLocation => |a| { let (p, n) = (a.u(), a.u()); location(p, n, false) }; glEnableVertexAttribArray => |a| f!(glEnableVertexAttribArray(u32))(a.u()); glDisableVertexAttribArray => |a| f!(glDisableVertexAttribArray(u32))(a.u());
        glCreateProgram => |a| f!(glCreateProgram() -> u32)(); glDeleteProgram => |a| { forget(); f!(glDeleteProgram(u32))(a.u()) }; glAttachShader => |a| f!(glAttachShader(u32, u32))(a.u(), a.u()); glLinkProgram => |a| { forget(); f!(glLinkProgram(u32))(a.u()) }; glUseProgram => |a| f!(glUseProgram(u32))(a.u());
        glGetProgramiv => |a| f!(glGetProgramiv(u32, u32, P))(a.u(), a.u(), ptr(a.u())); glGetProgramInfoLog => |a| f!(glGetProgramInfoLog(u32, i32, P, P))(a.u(), a.i(), ptr(a.u()), ptr(a.u()));
        glCreateShader => |a| f!(glCreateShader(u32) -> u32)(a.u()); glDeleteShader => |a| f!(glDeleteShader(u32))(a.u()); glCompileShader => |a| compile(a);
        glShaderSource => |a| { let s = a.u(); let t = shader(&strings(a.u(), a.u(), a.u())); let p = t.as_ptr(); let n = t.len() as i32; f!(glShaderSource(u32, i32, *const P, *const i32))(s, 1, &p, &n) };
        glGetShaderiv => |a| f!(glGetShaderiv(u32, u32, P))(a.u(), a.u(), ptr(a.u())); glGetShaderInfoLog => |a| f!(glGetShaderInfoLog(u32, i32, P, P))(a.u(), a.i(), ptr(a.u()), ptr(a.u()));
    }
}
type Places = std::collections::HashMap<(u32, bool, Box<[u8]>), i32>;
thread_local! { static PLACES: std::cell::RefCell<Places> = std::cell::RefCell::new(Default::default()); }
fn forget() { PLACES.with(|p| p.borrow_mut().clear()) }
/// The game asks for the same shader locations before every draw. The driver would have to stop and answer each time.
fn location(program: u32, name: u32, attribute: bool) -> i32 {
    let key = (program, attribute, Box::from(&*mem::slice(name, mem::len(name))));
    PLACES.with(|p| *p.borrow_mut().entry(key).or_insert_with(|| if attribute { f!(glGetAttribLocation(u32, P) -> i32)(program, ptr(name)) } else { f!(glGetUniformLocation(u32, P) -> i32)(program, ptr(name)) }))
}
fn compile(a: &mut Args) {
    let s = a.u();
    f!(glCompileShader(u32))(s);
    let mut ok = 0i32;
    f!(glGetShaderiv(u32, u32, *mut i32))(s, 0x8b81, &mut ok);
    if ok == 0 { let mut b = vec![0u8; 2000]; let mut n = 0i32; f!(glGetShaderInfoLog(u32, i32, *mut i32, *mut u8))(s, 2000, &mut n, b.as_mut_ptr()); crate::log!("shader {s}: {}", String::from_utf8_lossy(&b[..n as usize])) }
}
