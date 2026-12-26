//! RCT4 Offline for Windows. Runs the ARM game library from the player's own exported game file.
//! This program contains no game code or assets.
#![allow(static_mut_refs)]
#![windows_subsystem = "windows"]
mod abi; mod assets; mod audio; mod dex; mod elf; mod files; mod fmt; mod font; mod gl; mod jit; mod jlib; mod jni; mod json; mod libc; mod log; mod mem; mod music; mod native; mod net; mod prefs; mod regex; mod server; mod setup; mod threads; mod window; mod zip;
#[cfg(test)] mod tests;
use jit::Ctx;

/// Android's data folder of the game, as the game sees it.
pub const FILES: &str = "/data/data/com.atari.mobile.rct4m/files";

#[link(name = "kernel32")]
extern "system" { fn AddVectoredExceptionHandler(first: u32, f: extern "system" fn(*const *const u64) -> i32) -> *mut u8; }

pub fn quit(code: i32) -> ! { files::flush_all(); std::process::exit(code) }
fn report(c: *mut Ctx) -> String {
    if c.is_null() { return String::new(); }
    let c = unsafe { &*c };
    let mut s = String::new();
    for i in 0..15 { s += &format!("r{i}={:08x}{}", c.r[i], if i % 8 == 7 { "\n" } else { " " }) }
    s += &format!("\n  lr {}", elf::name(c.r[14]));
    let (mut a, mut n) = (c.r[13], 0);
    let end = (c.stack.0 + c.stack.1).min(a.saturating_add(16384));
    while a >= c.stack.0 && a + 4 <= end && n < 32 { let v = mem::r32(a); if elf::lib().is_return(v) { s += &format!("\n  {}", elf::name(v)); n += 1 } a += 4 }
    s
}
pub fn fatal(why: &str, c: *mut Ctx) -> ! {
    log::write(&format!("FATAL {why}\n{}", report(c)));
    files::flush_all();
    crashed();
    std::process::exit(3)
}
/// Tell the player once. Developers run with --verbose and read the log.
fn crashed() {
    static ONCE: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
    if ONCE.swap(true, std::sync::atomic::Ordering::SeqCst) || log::VERBOSE.load(std::sync::atomic::Ordering::Relaxed) { return; }
    let at = files::HOME.get().map(|h| h.join("log.txt").display().to_string()).unwrap_or_default();
    window::message(&format!("The game had to stop. Your park is saved up to the last few seconds.\n\nDetails: {at}"));
}
/// Access violations inside translated code: say which guest function was running.
extern "system" fn fault(info: *const *const u64) -> i32 {
    unsafe {
        let (rec, ctx) = (*info as *const u32, *info.add(1) as *const u8);
        if *rec != 0xc000_0005 { return 0; }
        let reg = |o: usize| (ctx.add(o) as *const u64).read_unaligned();
        let at = (*info).add(5).read();
        let base = mem::BASE as u64;
        let c = reg(0x90) as *mut Ctx;                 // rbx
        if reg(0xe8) != base { log::write(&format!("FATAL host access violation at {:x}, address {at:x}", reg(0xf8))); std::process::exit(4) }
        fatal(&format!("bad memory access at guest {:08x} in block {}", at.wrapping_sub(base), jit::block_at(reg(0xf8) as usize).map(elf::name).unwrap_or_else(|| format!("host {:x}", reg(0xf8)))), c)
    }
}

/// Something the player has to know about, then the end.
pub fn stop(why: &str) -> ! { log!("stopped: {why}"); window::message(why); quit(1) }

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let opt = |k: &str| args.iter().position(|a| a == k).and_then(|i| args.get(i + 1)).cloned();
    let has = |k: &str| args.iter().any(|a| a == k);
    if let (Some(to), Some(game)) = (opt("--pack"), opt("--game")) {
        let r = std::env::current_exe().and_then(|me| setup::pack(&me, game.as_ref(), to.as_ref()));
        println!("{}", match &r { Ok(()) => format!("packed {to}"), Err(e) => format!("failed: {e}") });
        std::process::exit(r.is_err() as i32)
    }
    let home = opt("--home").map(std::path::PathBuf::from).unwrap_or_else(|| std::path::PathBuf::from(std::env::var("USERPROFILE").unwrap_or_else(|_| ".".into())).join("Saved Games").join("RCT4 Offline"));
    if let Err(e) = std::fs::create_dir_all(&home) { window::message(&format!("The save folder cannot be created.\n\n{}\n{e}", home.display())); return; }
    // The lock file stays open without sharing, so a second copy cannot touch the same saves.
    let lock = { use std::os::windows::fs::OpenOptionsExt; std::fs::OpenOptions::new().write(true).create(true).truncate(true).share_mode(0).open(home.join("lock")) };
    if lock.is_err() { window::message("RCT4 Offline is already running."); return; }
    log::open(&home.join("log.txt"));
    log::VERBOSE.store(has("--verbose"), std::sync::atomic::Ordering::Relaxed);
    std::panic::set_hook(Box::new(|i| { log::write(&format!("PANIC {i}\n{}", dex::trace())); crashed() }));
    if let Some(f) = opt("--import").or_else(|| args.iter().skip(1).find(|a| a.to_lowercase().ends_with(".json")).cloned()) {
        if !window::ask("Load this park backup?\n\nYour current park is kept in an \"old-park\" folder next to the saves.") { return; }
        if let Err(e) = setup::import(&home, f.as_ref()) { stop(&format!("The park could not be loaded.\n\n{e}")) }
    }
    let Some(game) = opt("--game").map(std::path::PathBuf::from).or_else(|| setup::locate(&home, &args)) else { return };
    files::HOME.set(home.clone()).unwrap();
    if let Err(e) = std::fs::create_dir_all(files::path(FILES).unwrap()) { stop(&format!("The save folder cannot be written.\n\n{e}")) }
    prefs::load();
    if let Err(e) = assets::open(&game) { stop(&format!("The game file cannot be read.\n\n{}\n{e}", game.display())) }
    files::GAME_FILE.set(game).unwrap();
    let test = has("--ask") || has("--check") || has("--audit");
    let size = std::fs::read_to_string(home.join("window.txt")).ok().and_then(|s| { let v: Vec<i32> = s.split_whitespace().filter_map(|n| n.parse().ok()).collect(); (v.len() == 2 && v[0] >= 320 && v[1] >= 200).then(|| (v[0], v[1])) });
    let w = (!test).then(|| window::Window::open(size));
    if let Some(w) = &w { for (i, large) in [(0, false), (3, true)] { if let Some(d) = setup::icon(assets::game(), i) { w.icon(&d, large) } } }
    let begin = std::time::Instant::now();
    let unpacked = assets::unpack("high", |i, n| if let Some(w) = &w { if i == 0 { w.show() } w.progress(i as f32 / n as f32) });
    if let Err(e) = unpacked { stop(&format!("The game data could not be prepared. Check the free disk space.\n\n{e}")) }
    log!("asset pack in {:?}", begin.elapsed());
    if let Err(e) = server::start() { stop(&format!("The park server did not start.\n\n{e}")) }
    if has("--audit") { for m in dex::missing() { println!("{m}") } return; }
    if let Some(r) = opt("--ask") {
        let q = format!("GET {r} HTTP/1.1\r\nHost: 127.0.0.1:8192\r\n\r\n");
        println!("{}", String::from_utf8_lossy(&server::handle(q.as_bytes()).0));
        return;
    }
    mem::init();
    jit::init();
    unsafe { AddVectoredExceptionHandler(1, fault); }
    let mut t = abi::Table::new();
    files::register(&mut t); libc::register(&mut t); threads::register(&mut t); net::register(&mut t); gl::register(&mut t); jni::assets(&mut t);
    if has("--gl") { gl::check(&mut t); gl::CHECK.store(true, std::sync::atomic::Ordering::Relaxed) }
    let missing = std::cell::RefCell::new(Vec::new());
    let so = { let g = assets::game(); match g.find("lib/armeabi/librct.so").map(|e| g.bytes(e)) { Some(Ok(d)) => d, _ => stop("The game file is damaged. Make a new one with the RCT4 Offline installer.") } };
    elf::load(&so, |n| {
        if let Some(p) = libc::data(n) { return p; }
        match t.get(n) { Some(f) => jit::stub(n, *f), None => { missing.borrow_mut().push(n.to_string()); jit::stub(n, unprovided) } }
    });
    drop(so);
    if !missing.borrow().is_empty() { log!("missing {:?}", missing.borrow()) }
    let mut c = threads::context(1 << 20);
    if has("--check") { let n = native::check(&mut c); quit((n > 0) as i32) }
    native::install();
    if let Some(l) = opt("--trace") { for n in l.split(',') { let v = elf::lib().matching(n); log!("tracing {} functions like {n}", v.len()); jit::with(|j| j.trace.extend(v)) } }
    let begin = std::time::Instant::now();
    for f in &elf::lib().init { jit::call(&mut c, *f, &[]); }
    log!("{} constructors in {:?}, {} blocks, {} KB of code, heap {:?}", elf::lib().init.len(), begin.elapsed(), jit::with(|j| j.blocks), jit::with(|j| j.code_size()) / 1024, mem::heap_use());
    jni::init();
    play(&mut c, w.unwrap())
}

/// Write where every guest thread is. F9 while the game runs with --verbose.
pub fn dump() { if log::VERBOSE.load(std::sync::atomic::Ordering::Relaxed) { for p in threads::ALL.lock().unwrap().iter() { log!("thread {}\n{}", unsafe { (*(*p as *const Ctx)).id }, report(*p as *mut Ctx)) } } }
/// Diagnosis: when no frame appears for a while, write where the game is.
static FRAMES: std::sync::atomic::AtomicU32 = std::sync::atomic::AtomicU32::new(0);
fn watch(c: &Ctx) {
    use std::sync::atomic::Ordering::Relaxed;
    let c = c as *const Ctx as usize;
    std::thread::spawn(move || {
        let (mut last, mut n) = (0, 0);
        loop {
            std::thread::sleep(std::time::Duration::from_secs(4));
            let f = FRAMES.load(Relaxed);
            if f == last && !music::HIDDEN.load(Relaxed) { n += 1; if n < 4 { log!("no frame since {f}\n{}", report(c as *mut Ctx)) } } else { n = 0 }
            last = f;
        }
    });
}

static SCREEN: std::sync::OnceLock<(i32, i32)> = std::sync::OnceLock::new();
extern "win64" fn whole_screen(c: *mut Ctx) {
    let (c, s) = (unsafe { &mut *c }, SCREEN.get().unwrap());
    log::debug(&format!("ground {} x {}", f32::from_bits(c.r[1]), f32::from_bits(c.r[2])));
    for (r, v) in [(1, s.0), (2, s.1)] { c.r[r] = f32::from_bits(c.r[r]).max(v as f32).to_bits() }
}
/// Android's screen size classes. Larger ones draw larger buttons. The game reads them once, so the monitor decides.
fn class() -> (&'static str, &'static str) { match SCREEN.get().unwrap().1 { ..=1199 => ("normal", "N"), 1200..=1899 => ("large", "L"), _ => ("xlarge", "XL") } }
/// The game lays out its park screen once. Ask it to do that again after the window changed.
fn resize(c: &mut Ctx, w: i32, h: i32) {
    use jni::In::*;
    jni::native(c, "onResize", &[I(w), I(h), S(class().1)]);
    let (instance, layout) = (elf::lib().find("_ZN14MainController8InstanceEv"), elf::lib().find("_ZN14MainController9FixLayoutEv"));
    if instance != 0 && layout != 0 { let m = jit::call(c, instance, &[]); if m != 0 { jit::call(c, layout, &[m]); } }
}
/// The same order of calls as on Android: activity start, surface, then one call per frame.
fn play(c: &mut Ctx, mut w: window::Window) -> ! {
    use jni::{native, In::*};
    use window::Event;
    let (mut wide, mut high) = w.size();
    // Phones never change their screen size, so the ground is built once. Build it for the whole screen.
    SCREEN.set(w.screen()).unwrap();
    let ground = elf::lib().find("_ZN3On57Sandbox10DesertBackC1Eff");
    if ground != 0 { jit::before(ground, whole_screen) }
    log!("JNI version {:x}", jit::call(c, elf::lib().find("JNI_OnLoad"), &[jni::vm(), 0]));
    let id = "7263743474796e63";
    native(c, "setAndroidParameters", &[S(class().0), S("xhigh"), I(wide), I(high), I(2048), S("1.13.5"), I(168), I(0), S("high"), S(id)]);
    native(c, "setDeviceLanguage", &[S("en")]);
    native(c, "onInitialize", &[S(files::GAME), S(FILES), O(jni::plain("android/content/res/AssetManager")), O(jni::plain("com/atari/mobile/rct4m/rct"))]);
    native(c, "onResume", &[]);
    native(c, "onContextLost", &[]);
    native(c, "onResize", &[I(wide), I(high), S(class().1)]);
    native(c, "recreateCoaster", &[]);
    w.show();
    music::start();
    log!("first frame");
    if log::VERBOSE.load(std::sync::atomic::Ordering::Relaxed) { watch(c) }
    let mut shot = false;
    let (mut hidden, mut frames, mut second, mut zoom) = (false, 0u32, std::time::Instant::now(), None::<(f32, f32, i32, i32)>);
    loop {
        for e in w.events(hidden) {
            match e {
                Event::Down(x, y) => { native(c, "onTouchBegan", &[I(1), F(x as f32), F(y as f32)]); }
                Event::Move(x, y) => { native(c, "onTouchMoved", &[I(1), F(x as f32), F(y as f32)]); }
                Event::Up(x, y) => { native(c, "onTouchEnded", &[I(1), F(x as f32), F(y as f32)]); }
                Event::Wheel(d, x, y) => { let (now, goal) = zoom.map(|z| (z.0, z.1)).unwrap_or((100.0, 100.0)); if zoom.is_none() { for (id, s) in [(1, -now), (2, now)] { native(c, "onTouchBegan", &[I(id), F(x as f32 + s), F(y as f32)]); } } zoom = Some((now, (goal * 1.25f32.powf(d as f32 / 120.0)).clamp(20.0, 500.0), x, y)) }
                Event::Key(k) => { native(c, "onKey", &[I(k)]); }
                Event::Back => { native(c, "onBackPressed", &[]); }
                Event::Size(a, b) => if a > 0 && b > 0 && (a, b) != (wide, high) { (wide, high) = (a, b); resize(c, a, b) },
                Event::Hide => if !hidden { hidden = true; music::HIDDEN.store(true, std::sync::atomic::Ordering::SeqCst); native(c, "onPause", &[]); mem::trim(); mem::relax() },
                Event::Show => if hidden { hidden = false; music::HIDDEN.store(false, std::sync::atomic::Ordering::SeqCst); native(c, "onResume", &[]); native(c, "recreateCoaster", &[]); },
                Event::Shot => shot = true,
                Event::Close => { if !hidden { native(c, "onPause", &[]); } if !w.maximised() { let (a, b) = w.size(); if a > 0 { let _ = std::fs::write(files::HOME.get().unwrap().join("window.txt"), format!("{a} {b}")); } } log!("closed"); quit(0) }
            }
        }
        if hidden { continue }
        if let Some((now, goal, x, y)) = zoom {
            let next = now + (goal - now) * 0.35;
            for (id, s) in [(1, -next), (2, next)] { native(c, "onTouchMoved", &[I(id), F(x as f32 + s), F(y as f32)]); }
            zoom = Some((next, goal, x, y));
            if (goal - next).abs() < 1.0 { for (id, s) in [(1, -next), (2, next)] { native(c, "onTouchEnded", &[I(id), F(x as f32 + s), F(y as f32)]); } zoom = None }
        }
        native(c, "onRender", &[]);
        native(c, "executeOnMainThread", &[]);
        if std::mem::take(&mut shot) {
            let p = files::HOME.get().unwrap().join(format!("screenshot-{}.png", libc::now().as_secs()));
            if let Err(e) = w.picture(&p) { log!("screenshot failed: {e}") }
            for (n, _, k) in gl::NAMES.lock().unwrap().iter_mut() { if *k > 0 { log!("{n} {k}") } *k = 0 }
        }
        w.swap();
        frames += 1;
        FRAMES.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        if second.elapsed().as_secs() >= 10 { log!("{:.1} frames per second, guest heap {:?}, textures {:?}, code {} KB", frames as f32 / second.elapsed().as_secs_f32(), mem::heap_use(), gl::textures(), jit::with(|j| j.code_size()) / 1024); if mem::trim() { mem::relax() } frames = 0; second = std::time::Instant::now() }
    }
}
extern "win64" fn unprovided(c: *mut Ctx) { let c = unsafe { &mut *c }; log::once(&format!("call to a function that is not provided, from {}", elf::name(c.r[14]))); c.r[0] = 0 }
