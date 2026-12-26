//! The game window: graphics context, mouse as touch, keyboard and screenshots.
use crate::gl::f;
use std::cell::RefCell;
use std::sync::atomic::{AtomicBool, AtomicIsize, Ordering::SeqCst};

type H = isize;
#[repr(C)] struct Class { size: u32, style: u32, proc_: extern "system" fn(H, u32, usize, isize) -> isize, cls: i32, wnd: i32, inst: H, icon: H, cursor: H, brush: H, menu: *const u16, name: *const u16, small: H }
#[repr(C)] #[derive(Clone, Copy, Default)] struct Rect { l: i32, t: i32, r: i32, b: i32 }
#[repr(C)] struct Msg { h: H, m: u32, w: usize, l: isize, time: u32, x: i32, y: i32, private: u32 }
#[repr(C)] struct Pixels { size: u16, version: u16, flags: u32, kind: u8, color: u8, a: [u8; 13], depth: u8, stencil: u8, aux: u8, layer: u8, reserved: u8, masks: [u32; 3] }
#[repr(C)] #[derive(Clone, Copy)] struct Placement { len: u32, flags: u32, show: u32, min: [i32; 2], max: [i32; 2], normal: Rect }
#[repr(C)] struct Monitor { size: u32, all: Rect, work: Rect, flags: u32 }
#[link(name = "user32")]
extern "system" {
    fn RegisterClassExW(c: *const Class) -> u16; fn CreateWindowExW(ex: u32, c: *const u16, n: *const u16, s: u32, x: i32, y: i32, w: i32, h: i32, p: H, m: H, i: H, l: H) -> H;
    fn DefWindowProcW(h: H, m: u32, w: usize, l: isize) -> isize; fn PeekMessageW(m: *mut Msg, h: H, a: u32, b: u32, r: u32) -> i32; fn TranslateMessage(m: *const Msg) -> i32; fn DispatchMessageW(m: *const Msg) -> isize;
    fn GetDC(h: H) -> H; fn ShowWindow(h: H, c: i32) -> i32; fn AdjustWindowRectEx(r: *mut Rect, s: u32, m: i32, e: u32) -> i32; fn LoadCursorW(i: H, n: usize) -> H; fn LoadIconW(i: H, n: usize) -> H;
    fn SetCapture(h: H) -> H; fn ReleaseCapture() -> i32; fn GetClientRect(h: H, r: *mut Rect) -> i32; fn ScreenToClient(h: H, p: *mut [i32; 2]) -> i32;
    fn GetWindowLongW(h: H, i: i32) -> i32; fn SetWindowLongW(h: H, i: i32, v: i32) -> i32; fn SetWindowPos(h: H, a: H, x: i32, y: i32, w: i32, hh: i32, f: u32) -> i32; fn GetWindowPlacement(h: H, p: *mut Placement) -> i32; fn SetWindowPlacement(h: H, p: *const Placement) -> i32;
    fn MonitorFromWindow(h: H, f: u32) -> H; fn GetMonitorInfoW(m: H, i: *mut Monitor) -> i32; fn SetProcessDPIAware() -> i32; fn MessageBoxW(h: H, t: *const u16, c: *const u16, k: u32) -> i32; fn WaitMessage() -> i32;
    fn SystemParametersInfoW(a: u32, b: u32, p: *mut Rect, c: u32) -> i32; fn CreateIconFromResourceEx(p: *const u8, n: u32, icon: i32, ver: u32, w: i32, h: i32, f: u32) -> H; fn SendMessageW(h: H, m: u32, w: usize, l: isize) -> isize; fn IsZoomed(h: H) -> i32;
}
#[link(name = "gdi32")]
extern "system" { fn ChoosePixelFormat(d: H, p: *const Pixels) -> i32; fn SetPixelFormat(d: H, i: i32, p: *const Pixels) -> i32; fn SwapBuffers(d: H) -> i32; }
#[link(name = "opengl32")]
extern "system" { fn wglCreateContext(d: H) -> H; fn wglMakeCurrent(d: H, c: H) -> i32; fn wglGetProcAddress(n: *const u8) -> *const u8; fn glGetString(n: u32) -> *const i8; }
#[link(name = "kernel32")]
extern "system" { fn GetModuleHandleW(n: *const u16) -> H; }

#[derive(Clone, Copy, Debug)]
pub enum Event { Down(i32, i32), Move(i32, i32), Up(i32, i32), Wheel(i32, i32, i32), Key(i32), Back, Size(i32, i32), Hide, Show, Close, Shot }
thread_local!(static EVENTS: RefCell<Vec<Event>> = const { RefCell::new(Vec::new()) });
fn push(e: Event) { EVENTS.with(|v| { let mut v = v.borrow_mut(); if let (Event::Move(..), Some(Event::Move(..))) = (e, v.last()) { v.pop(); } v.push(e) }) }
static WINDOW: AtomicIsize = AtomicIsize::new(0);
static CLOSE: AtomicBool = AtomicBool::new(false);
static TYPING: AtomicBool = AtomicBool::new(false);
pub fn typing() -> bool { TYPING.load(SeqCst) }
pub fn keyboard(on: bool) { TYPING.store(on, SeqCst) }
pub fn close() { CLOSE.store(true, SeqCst) }
pub fn wide(s: &str) -> Vec<u16> { s.encode_utf16().chain([0]).collect() }
pub fn message(text: &str) { unsafe { MessageBoxW(WINDOW.load(SeqCst), wide(text).as_ptr(), wide("RCT4 Offline").as_ptr(), 0x10); } }
pub fn inform(text: &str) { unsafe { MessageBoxW(WINDOW.load(SeqCst), wide(text).as_ptr(), wide("RCT4 Offline").as_ptr(), 0x40); } }
pub fn ask(text: &str) -> bool { unsafe { MessageBoxW(WINDOW.load(SeqCst), wide(text).as_ptr(), wide("RCT4 Offline").as_ptr(), 0x24) == 6 } }

extern "system" fn proc_(h: H, m: u32, w: usize, l: isize) -> isize {
    let (x, y) = (l as i16 as i32, (l >> 16) as i16 as i32);
    match m {
        0x0201 => { unsafe { SetCapture(h); } push(Event::Down(x, y)); 0 }
        0x0202 => { unsafe { ReleaseCapture(); } push(Event::Up(x, y)); 0 }
        0x0200 => { if w & 1 != 0 { push(Event::Move(x, y)) } 0 }
        0x020a => { let mut p = [x, y]; unsafe { ScreenToClient(h, &mut p); } push(Event::Wheel((w >> 16) as i16 as i32, p[0], p[1])); 0 }
        0x0005 => { if w == 1 { push(Event::Hide) } else { push(Event::Show); push(Event::Size(x, y)) } 0 }
        0x0010 => { push(Event::Close); 0 }
        0x0014 => 1,
        0x0024 => { unsafe { let p = l as *mut i32; *p.add(6) = 900; *p.add(7) = 540; } 0 }          // smallest window that shows the whole status bar
        0x0102 => { if typing() { push(Event::Key(match w { 8 => 0, 13 => 10, c => c as i32 })) } 0 }
        0x0100 if w == 0x1b => { push(Event::Back); 0 }
        0x0100 if w == 0x7a => { fullscreen(h); 0 }
        0x0100 if w == 0x78 => { crate::dump(); 0 }
        0x0100 if w == 0x7b => { push(Event::Shot); 0 }
        0x0104 if w == 0x0d => { fullscreen(h); 0 }
        0x0106 if w == 0x0d => 0,
        _ => unsafe { DefWindowProcW(h, m, w, l) },
    }
}
fn fullscreen(h: H) {
    thread_local!(static OLD: RefCell<Option<(i32, Placement)>> = const { RefCell::new(None) });
    OLD.with(|o| unsafe {
        let mut o = o.borrow_mut();
        if let Some((s, p)) = o.take() { SetWindowLongW(h, -16, s); SetWindowPlacement(h, &p); SetWindowPos(h, 0, 0, 0, 0, 0, 0x27); return; }
        let mut p: Placement = std::mem::zeroed(); p.len = 44; GetWindowPlacement(h, &mut p);
        let s = GetWindowLongW(h, -16);
        let mut m: Monitor = std::mem::zeroed(); m.size = 40; GetMonitorInfoW(MonitorFromWindow(h, 2), &mut m);
        *o = Some((s, p));
        SetWindowLongW(h, -16, s & !0x00cf_0000);
        SetWindowPos(h, 0, m.all.l, m.all.t, m.all.r - m.all.l, m.all.b - m.all.t, 0x24);
    })
}

pub struct Window { dc: H, h: H, next: std::time::Instant }
impl Window {
    /// `size` is what the player used last time. Otherwise the window takes three quarters of the screen in 16:9.
    pub fn open(size: Option<(i32, i32)>) -> Window {
        unsafe {
            SetProcessDPIAware();
            let inst = GetModuleHandleW(std::ptr::null());
            let name = wide("RCT4Offline");
            let icon = LoadIconW(inst, 1);
            RegisterClassExW(&Class { size: std::mem::size_of::<Class>() as u32, style: 0x23, proc_, cls: 0, wnd: 0, inst, icon, cursor: LoadCursorW(0, 32512), brush: 0, menu: std::ptr::null(), name: name.as_ptr(), small: icon });
            let mut work = Rect::default(); SystemParametersInfoW(0x30, 0, &mut work, 0);
            let (w, h) = size.unwrap_or_else(|| { let w = ((work.r - work.l) * 3 / 4).min((work.b - work.t) * 3 / 4 * 16 / 9).max(960); (w, w * 9 / 16) });
            let style = 0x00cf_0000;
            let mut r = Rect { l: 0, t: 0, r: w, b: h }; AdjustWindowRectEx(&mut r, style, 0, 0);
            let (ww, hh) = (r.r - r.l, r.b - r.t);
            let hwnd = CreateWindowExW(0, name.as_ptr(), wide("RCT4 Offline").as_ptr(), style, work.l + (work.r - work.l - ww).max(0) / 2, work.t + (work.b - work.t - hh).max(0) / 2, ww, hh, 0, 0, inst, 0);
            WINDOW.store(hwnd, SeqCst);
            let dc = GetDC(hwnd);
            let mut p: Pixels = std::mem::zeroed();
            p.size = 40; p.version = 1; p.flags = 0x25; p.color = 32; p.depth = 24; p.stencil = 8;
            SetPixelFormat(dc, ChoosePixelFormat(dc, &p), &p);
            let c = wglCreateContext(dc);
            if c == 0 || wglMakeCurrent(dc, c) == 0 { message("This computer has no OpenGL driver."); std::process::exit(5) }
            let s = |n| { let p = glGetString(n); if p.is_null() { String::new() } else { std::ffi::CStr::from_ptr(p).to_string_lossy().into_owned() } };
            crate::log!("graphics: {} / {}", s(0x1f01), s(0x1f02));
            if wglGetProcAddress(c"glCreateShader".as_ptr() as _).is_null() { message("The graphics driver is too old. OpenGL 2.1 is required."); std::process::exit(5) }
            let swap = wglGetProcAddress(c"wglSwapIntervalEXT".as_ptr() as _);
            if !swap.is_null() { std::mem::transmute::<*const u8, extern "system" fn(i32) -> i32>(swap)(1); }
            Window { dc, h: hwnd, next: std::time::Instant::now() }
        }
    }
    pub fn icon(&self, png: &[u8], large: bool) { unsafe { let i = CreateIconFromResourceEx(png.as_ptr(), png.len() as u32, 1, 0x30000, 0, 0, 0); if i != 0 { SendMessageW(self.h, 0x80, large as usize, i); } } }
    pub fn maximised(&self) -> bool { unsafe { IsZoomed(self.h) != 0 } }
    /// A plain bar while the game file is prepared for the first time.
    pub fn progress(&self, part: f32) {
        let (w, h) = self.size();
        let bar = |x: i32, y: i32, w: i32, h: i32, c: [f32; 3]| { f!(glScissor(i32, i32, i32, i32))(x, y, w, h); f!(glClearColor(f32, f32, f32, f32))(c[0], c[1], c[2], 1.0); f!(glClear(u32))(0x4000) };
        f!(glEnable(u32))(0xc11);
        bar(0, 0, w, h, [0.05, 0.16, 0.36]);
        bar(w / 4, h / 2 - 8, w / 2, 16, [0.03, 0.09, 0.2]);
        bar(w / 4 + 2, h / 2 - 6, ((w / 2 - 4) as f32 * part.clamp(0.0, 1.0)) as i32, 12, [1.0, 0.85, 0.2]);
        f!(glDisable(u32))(0xc11);
        unsafe { SwapBuffers(self.dc); }
        self.events(false);
    }
    pub fn show(&self) { unsafe { ShowWindow(self.h, 5); } }
    /// The whole screen the window is on.
    pub fn screen(&self) -> (i32, i32) { unsafe { let mut m: Monitor = std::mem::zeroed(); m.size = 40; GetMonitorInfoW(MonitorFromWindow(self.h, 2), &mut m); (m.all.r - m.all.l, m.all.b - m.all.t) } }
    pub fn size(&self) -> (i32, i32) { let mut r = Rect::default(); unsafe { GetClientRect(self.h, &mut r); } (r.r, r.b) }
    pub fn events(&self, wait: bool) -> Vec<Event> {
        unsafe {
            if wait { WaitMessage(); }
            let mut m: Msg = std::mem::zeroed();
            while PeekMessageW(&mut m, 0, 0, 0, 1) != 0 { TranslateMessage(&m); DispatchMessageW(&m); }
        }
        if CLOSE.swap(false, SeqCst) { push(Event::Close) }
        EVENTS.with(|v| std::mem::take(&mut *v.borrow_mut()))
    }
    /// Show the frame. The game runs at 60 frames per second at most.
    pub fn swap(&mut self) {
        unsafe { SwapBuffers(self.dc); }
        let now = std::time::Instant::now();
        if self.next > now { std::thread::sleep(self.next - now) }
        self.next = (self.next + std::time::Duration::from_micros(16_500)).max(now);
    }
    /// Save the back buffer as a PNG file.
    pub fn picture(&self, p: &std::path::Path) -> std::io::Result<()> {
        let (w, h) = self.size();
        let mut d = vec![0u8; (w * h * 4) as usize];
        f!(glBindFramebuffer(u32, u32))(0x8d40, 0);
        f!(glReadPixels(i32, i32, i32, i32, u32, u32, *mut u8))(0, 0, w, h, 0x1908, 0x1401, d.as_mut_ptr());
        let mut raw = Vec::with_capacity(((w * 3 + 1) * h) as usize);
        for y in (0..h as usize).rev() { raw.push(0); for x in 0..w as usize { let i = (y * w as usize + x) * 4; raw.extend(&d[i..i + 3]) } }
        let mut z = vec![0x78, 1];
        for (i, c) in raw.chunks(65535).enumerate() { z.push(((i + 1) * 65535 >= raw.len()) as u8); z.extend((c.len() as u16).to_le_bytes()); z.extend((!(c.len() as u16)).to_le_bytes()); z.extend(c) }
        let (mut a, mut b) = (1u32, 0u32);
        for x in &raw { a = (a + *x as u32) % 65521; b = (b + a) % 65521 }
        z.extend((b << 16 | a).to_be_bytes());
        let mut o = b"\x89PNG\r\n\x1a\n".to_vec();
        let mut part = |n: &[u8], d: &[u8]| { o.extend((d.len() as u32).to_be_bytes()); let mut c = n.to_vec(); c.extend(d); o.extend(&c); o.extend(crate::zip::crc(0, &c).to_be_bytes()) };
        let mut head = Vec::new(); head.extend((w as u32).to_be_bytes()); head.extend((h as u32).to_be_bytes()); head.extend([8, 2, 0, 0, 0]);
        part(b"IHDR", &head); part(b"IDAT", &z); part(b"IEND", &[]);
        std::fs::write(p, o)
    }
}
