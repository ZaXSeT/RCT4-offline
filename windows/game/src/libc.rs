//! The part of Android's C library that the game imports.
use crate::{abi::{Table, Va}, elf, files, fmt, host, jit::{self, Ctx}, mem};
use std::sync::OnceLock;

#[link(name = "kernel32")]
extern "system" { fn GetTimeZoneInformation(p: *mut u8) -> u32; }

fn put_str(d: u32, n: u32, s: &[u8]) { if n > 0 { let k = s.len().min(n as usize - 1); mem::put_text(d, &s[..k]) } }
fn cmp(a: u32, b: u32, n: u32, fold: bool) -> i32 {
    let low = |c: u8| if fold { c.to_ascii_lowercase() } else { c };
    for i in 0..n { let (x, y) = (low(mem::r8(a + i)), low(mem::r8(b + i))); if x != y { return x as i32 - y as i32; } if x == 0 { break } }
    0
}
fn find(h: &[u8], n: &[u8]) -> Option<usize> { if n.is_empty() { Some(0) } else { h.windows(n.len()).position(|w| w == n) } }

// ---- time ----
pub fn offset() -> i64 {
    static O: OnceLock<i64> = OnceLock::new();
    *O.get_or_init(|| { let mut b = [0u8; 172]; let k = unsafe { GetTimeZoneInformation(b.as_mut_ptr()) }; let at = |i: usize| i32::from_le_bytes(b[i..i + 4].try_into().unwrap()) as i64; -60 * (at(0) + if k == 2 { at(168) } else { at(84) }) })
}
pub fn now() -> std::time::Duration { std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap() }
pub fn uptime() -> std::time::Duration { static S: OnceLock<std::time::Instant> = OnceLock::new(); S.get_or_init(std::time::Instant::now).elapsed() + std::time::Duration::from_secs(1000) }
pub fn days(y: i64, m: i64, d: i64) -> i64 { let y = if m <= 2 { y - 1 } else { y }; let e = y.div_euclid(400); let yo = y - e * 400; let doy = (153 * (m + if m > 2 { -3 } else { 9 }) + 2) / 5 + d - 1; e * 146097 + yo * 365 + yo / 4 - yo / 100 + doy - 719468 }
/// Seconds to [sec min hour day month0 year1900 weekday yearday].
pub fn civil(t: i64) -> [i32; 8] {
    let (z, s) = (t.div_euclid(86400), t.rem_euclid(86400));
    let q = z + 719468; let e = q.div_euclid(146097); let doe = q - e * 146097;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365; let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153; let d = doy - (153 * mp + 2) / 5 + 1; let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = yoe + e * 400 + (m <= 2) as i64;
    [(s % 60) as i32, (s / 60 % 60) as i32, (s / 3600) as i32, d as i32, m as i32 - 1, y as i32 - 1900, (z + 4).rem_euclid(7) as i32, (z - days(y, 1, 1)) as i32]
}
fn put_tm(p: u32, t: i64, off: i64) -> u32 { for (i, v) in civil(t + off).iter().enumerate() { mem::w32(p + i as u32 * 4, *v as u32) } mem::w32(p + 32, 0); mem::w32(p + 36, off as u32); mem::w32(p + 40, 0); p }
fn strftime(f: &[u8], tm: u32) -> Vec<u8> {
    let g = |i: u32| mem::r32(tm + i * 4) as i32;
    const D: [&str; 7] = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
    const M: [&str; 12] = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
    let (mut o, mut i) = (String::new(), 0);
    while i < f.len() {
        if f[i] != b'%' || i + 1 >= f.len() { o.push(f[i] as char); i += 1; continue }
        let (w, m) = (D[g(6).rem_euclid(7) as usize], M[g(4).rem_euclid(12) as usize]);
        o += &match f[i + 1] {
            b'Y' => format!("{}", g(5) + 1900), b'y' => format!("{:02}", (g(5) + 1900) % 100), b'm' => format!("{:02}", g(4) + 1), b'd' => format!("{:02}", g(3)), b'e' => format!("{:2}", g(3)),
            b'H' => format!("{:02}", g(2)), b'I' => format!("{:02}", (g(2) + 11) % 12 + 1), b'M' => format!("{:02}", g(1)), b'S' => format!("{:02}", g(0)), b'p' => (if g(2) < 12 { "AM" } else { "PM" }).into(),
            b'A' => w.into(), b'a' => w[..3].into(), b'B' => m.into(), b'b' | b'h' => m[..3].into(), b'j' => format!("{:03}", g(7) + 1),
            b'F' => format!("{}-{:02}-{:02}", g(5) + 1900, g(4) + 1, g(3)), b'T' | b'X' => format!("{:02}:{:02}:{:02}", g(2), g(1), g(0)), b'x' | b'D' => format!("{:02}/{:02}/{:02}", g(4) + 1, g(3), (g(5) + 1900) % 100),
            b'%' => "%".into(), other => format!("%{}", other as char),
        };
        i += 2;
    }
    o.into_bytes()
}

fn sort(c: &mut Ctx, base: u32, n: u32, size: u32, f: u32) {
    let mut items: Vec<Vec<u8>> = (0..n).map(|i| mem::slice(base + i * size, size).to_vec()).collect();
    let t = mem::alloc(size * 2);
    let mut less = |a: &Vec<u8>, b: &Vec<u8>| { mem::put(t, a); mem::put(t + size, b); jit::call(c, f, &[t, t + size]) as i32 };
    // Merge sort by hand: a guest comparator may be inconsistent, which the standard library does not allow.
    let mut w = 1;
    while w < items.len() {
        let mut out = Vec::with_capacity(items.len());
        for run in items.chunks(w * 2) {
            let (a, b) = run.split_at(w.min(run.len()));
            let (mut i, mut j) = (0, 0);
            while i < a.len() && j < b.len() { if less(&a[i], &b[j]) <= 0 { out.push(a[i].clone()); i += 1 } else { out.push(b[j].clone()); j += 1 } }
            out.extend_from_slice(&a[i..]); out.extend_from_slice(&b[j..]);
        }
        items = out; w *= 2;
    }
    for (i, v) in items.iter().enumerate() { mem::put(base + i as u32 * size, v) }
    mem::free(t);
}
fn die(why: &str, c: *mut Ctx) -> u32 { crate::fatal(why, c) }
fn leave(why: &str) -> u32 { crate::log::write(why); crate::quit(0) }
fn quiet(name: &str) { crate::log::once(&format!("not provided: {name}")) }

/// Data the library refers to by address.
pub fn data(name: &str) -> Option<u32> {
    let table = |f: &dyn Fn(i32) -> i32, short: bool| {
        let t = mem::calloc(if short { 514 } else { 257 });
        for i in -1..256 { if short { mem::w16(t + (i + 1) as u32 * 2, f(i) as u16) } else { mem::w8(t + (i + 1) as u32, f(i) as u8) } }
        let p = mem::alloc(4); mem::w32(p, t); p
    };
    let ch = |i: i32| if (0..128).contains(&i) { i as u8 } else { 0 };
    Some(match name {
        "_ctype_" => table(&|i| { let b = ch(i); if i < 0 || i > 127 { return 0; }
            (b.is_ascii_uppercase() as i32) | (b.is_ascii_lowercase() as i32) << 1 | (b.is_ascii_digit() as i32) << 2 | ((b.is_ascii_whitespace() || b == 11) as i32) << 3 | (b.is_ascii_punctuation() as i32) << 4 | (b.is_ascii_control() as i32) << 5 | ((b.is_ascii_hexdigit() && !b.is_ascii_digit()) as i32) << 6 | ((b == 32) as i32) << 7 }, false),
        "_tolower_tab_" => table(&|i| if i < 0 { -1 } else if i < 128 { (i as u8).to_ascii_lowercase() as i32 } else { i }, true),
        "_toupper_tab_" => table(&|i| if i < 0 { -1 } else if i < 128 { (i as u8).to_ascii_uppercase() as i32 } else { i }, true),
        "__sF" => *files::STDIO.get_or_init(|| mem::calloc(84 * 3)),
        "__stack_chk_guard" => { let p = mem::alloc(4); mem::w32(p, 0x5a17_00a5); p }
        "tzname" => { let p = mem::alloc(8); let u = mem::new_text("UTC"); mem::w32(p, u); mem::w32(p + 4, u); p }
        n if n.starts_with("SL_IID_") => { let p = mem::alloc(4); let g = mem::new_text(n); mem::w32(p, g); p }
        _ => return None,
    })
}

pub fn register(t: &mut Table) {
    host! { t;
        malloc => |a| { let n = a.u(); mem::alloc(n) };
        calloc => |a| { let (n, s) = (a.u(), a.u()); mem::calloc(n * s) };
        realloc => |a| { let (p, n) = (a.u(), a.u()); mem::realloc(p, n) };
        free => |a| { let p = a.u(); mem::free(p) };
        memcpy => |a| { let (d, s, n) = (a.u(), a.u(), a.u()); unsafe { std::ptr::copy(mem::host(s), mem::host(d), n as usize) } d };
        memmove => |a| { let (d, s, n) = (a.u(), a.u(), a.u()); unsafe { std::ptr::copy(mem::host(s), mem::host(d), n as usize) } d };
        memset => |a| { let (d, v, n) = (a.u(), a.u(), a.u()); mem::slice(d, n).fill(v as u8); d };
        memcmp => |a| { let (x, y, n) = (a.u(), a.u(), a.u()); mem::slice(x, n).cmp(&mem::slice(y, n)) as i32 };
        memchr => |a| { let (p, v, n) = (a.u(), a.u() as u8, a.u()); mem::slice(p, n).iter().position(|&b| b == v).map(|i| p + i as u32).unwrap_or(0) };
        strlen => |a| { let p = a.u(); mem::len(p) };
        strcpy => |a| { let (d, s) = (a.u(), a.u()); let n = mem::len(s) + 1; unsafe { std::ptr::copy(mem::host(s), mem::host(d), n as usize) } d };
        strncpy => |a| { let (d, s, n) = (a.u(), a.u(), a.u()); let mut end = false; for i in 0..n { let b = if end { 0 } else { mem::r8(s + i) }; end |= b == 0; mem::w8(d + i, b) } d };
        strcat => |a| { let (d, s) = (a.u(), a.u()); let n = mem::len(s) + 1; unsafe { std::ptr::copy(mem::host(s), mem::host(d + mem::len(d)), n as usize) } d };
        strcmp => |a| { let (x, y) = (a.u(), a.u()); cmp(x, y, u32::MAX, false) };
        strcoll => |a| { let (x, y) = (a.u(), a.u()); cmp(x, y, u32::MAX, false) };
        strncmp => |a| { let (x, y, n) = (a.u(), a.u(), a.u()); cmp(x, y, n, false) };
        strcasecmp => |a| { let (x, y) = (a.u(), a.u()); cmp(x, y, u32::MAX, true) };
        strncasecmp => |a| { let (x, y, n) = (a.u(), a.u(), a.u()); cmp(x, y, n, true) };
        strchr => |a| { let p = a.u(); let v = a.u() as u8; let n = mem::len(p) + 1; mem::slice(p, n).iter().position(|&b| b == v).map(|i| p + i as u32).unwrap_or(0) };
        strrchr => |a| { let p = a.u(); let v = a.u() as u8; let n = mem::len(p) + 1; mem::slice(p, n).iter().rposition(|&b| b == v).map(|i| p + i as u32).unwrap_or(0) };
        strstr => |a| { let p = a.u(); let n = a.b(); find(mem::slice(p, mem::len(p)), n).map(|i| p + i as u32).unwrap_or(0) };
        strpbrk => |a| { let p = a.u(); let set = a.b(); mem::slice(p, mem::len(p)).iter().position(|b| set.contains(b)).map(|i| p + i as u32).unwrap_or(0) };
        strdup => |a| { let s = a.b(); let p = mem::alloc(s.len() as u32 + 1); mem::put_text(p, s); p };
        strerror => |a| { let e = a.u(); mem::new_text(&format!("error {e}")) };
        strxfrm => |a| { let (d, s, n) = (a.u(), a.b(), a.u()); put_str(d, n, s); s.len() as u32 };
        strtod => |a| { let s = a.u(); let e = a.u(); let (v, n) = fmt::strtod(mem::slice(s, mem::len(s))); if e != 0 { mem::w32(e, s + n as u32) } v };
        strtol => |a| { let (s, e, b) = (a.u(), a.u(), a.u()); let (v, n) = fmt::strtol(mem::slice(s, mem::len(s)), b); if e != 0 { mem::w32(e, s + n as u32) } v.clamp(i32::MIN as i128, i32::MAX as i128) as i32 };
        strtoul => |a| { let (s, e, b) = (a.u(), a.u(), a.u()); let (v, n) = fmt::strtol(mem::slice(s, mem::len(s)), b); if e != 0 { mem::w32(e, s + n as u32) } if v > u32::MAX as i128 { u32::MAX } else { v as u32 } };
        atoi => |a| { let s = a.b(); fmt::strtol(s, 10).0 as i32 };
        atol => |a| { let s = a.b(); fmt::strtol(s, 10).0 as i32 };
        sprintf => |a| { let d = a.u(); let f = a.b(); let s = fmt::printf(f, &mut Va::Call(a.take())); mem::put_text(d, &s); s.len() as u32 };
        vsprintf => |a| { let d = a.u(); let f = a.b(); let s = fmt::printf(f, &mut Va::List(a.u())); mem::put_text(d, &s); s.len() as u32 };
        snprintf => |a| { let (d, n) = (a.u(), a.u()); let f = a.b(); let s = fmt::printf(f, &mut Va::Call(a.take())); put_str(d, n, &s); s.len() as u32 };
        vsnprintf => |a| { let (d, n) = (a.u(), a.u()); let f = a.b(); let s = fmt::printf(f, &mut Va::List(a.u())); put_str(d, n, &s); s.len() as u32 };
        vasprintf => |a| { let d = a.u(); let f = a.b(); let s = fmt::printf(f, &mut Va::List(a.u())); let p = mem::alloc(s.len() as u32 + 1); mem::put_text(p, &s); mem::w32(d, p); s.len() as u32 };
        sscanf => |a| { let (s, f) = (a.b(), a.b()); fmt::scanf(s, f, &mut Va::Call(a.take())) };
        qsort => |a| { let (b, n, s, f) = (a.u(), a.u(), a.u(), a.u()); sort(a.ctx(), b, n, s, f) };
        isalnum => |a| { (a.u() as u8).is_ascii_alphanumeric() };
        isspace => |a| { let b = a.u() as u8; b.is_ascii_whitespace() || b == 11 };
        isxdigit => |a| { (a.u() as u8).is_ascii_hexdigit() };
        isupper => |a| { (a.u() as u8).is_ascii_uppercase() };
        tolower => |a| { let v = a.u(); if v < 128 { (v as u8).to_ascii_lowercase() as u32 } else { v } };

        pow => |a| { let (x, y) = (a.d(), a.d()); x.powf(y) };
        powf => |a| { let (x, y) = (a.f(), a.f()); x.powf(y) };
        sin => |a| a.d().sin(); cos => |a| a.d().cos(); tan => |a| a.d().tan(); acos => |a| a.d().acos(); exp => |a| a.d().exp(); log10 => |a| a.d().log10();
        sqrt => |a| a.d().sqrt(); floor => |a| a.d().floor(); ceil => |a| a.d().ceil();
        atan2 => |a| { let (y, x) = (a.d(), a.d()); y.atan2(x) };
        fmod => |a| { let (x, y) = (a.d(), a.d()); x % y };
        sinf => |a| a.f().sin(); cosf => |a| a.f().cos(); tanf => |a| a.f().tan(); acosf => |a| a.f().acos(); atanf => |a| a.f().atan();
        sqrtf => |a| a.f().sqrt(); floorf => |a| a.f().floor(); ceilf => |a| a.f().ceil(); roundf => |a| a.f().round();
        atan2f => |a| { let (y, x) = (a.f(), a.f()); y.atan2(x) };
        fmodf => |a| { let (x, y) = (a.f(), a.f()); x % y };
        lround => |a| a.d().round() as i32;
        lroundf => |a| a.f().round() as i32;
        modf => |a| { let v = a.d(); let p = a.u(); mem::w64(p, v.trunc().to_bits()); v.fract() };
        frexp => |a| { let v = a.d(); let p = a.u(); if v == 0.0 || !v.is_finite() { mem::w32(p, 0); v } else { let b = v.to_bits(); let e = (b >> 52 & 0x7ff) as i32; if e == 0 { let w = (v * 2f64.powi(64)).to_bits(); mem::w32(p, ((w >> 52 & 0x7ff) as i32 - 1022 - 64) as u32); f64::from_bits(w & !(0x7ff << 52) | 1022 << 52) } else { mem::w32(p, (e - 1022) as u32); f64::from_bits(b & !(0x7ff << 52) | 1022 << 52) } } };
        srand48 => |a| { let s = a.u() as u64; *SEED.lock().unwrap() = s << 16 | 0x330e };
        lrand48 => |a| { let mut s = SEED.lock().unwrap(); *s = s.wrapping_mul(0x5_deec_e66d).wrapping_add(11) & 0xffff_ffff_ffff; (*s >> 17) as u32 };

        time => |a| { let p = a.u(); let t = now().as_secs() as u32; if p != 0 { mem::w32(p, t) } t };
        gettimeofday => |a| { let p = a.u(); let t = now(); if p != 0 { mem::w32(p, t.as_secs() as u32); mem::w32(p + 4, t.subsec_micros()) } 0 };
        clock_gettime => |a| { let (k, p) = (a.u(), a.u()); let t = if k == 0 { now() } else { uptime() }; mem::w32(p, t.as_secs() as u32); mem::w32(p + 4, t.subsec_nanos()); 0 };
        clock_getres => |a| { a.u(); let p = a.u(); if p != 0 { mem::w32(p, 0); mem::w32(p + 4, 100) } 0 };
        localtime => |a| { let p = a.u(); put_tm(tm_buffer(), mem::r32(p) as i32 as i64, offset()) };
        gmtime => |a| { let p = a.u(); put_tm(tm_buffer(), mem::r32(p) as i32 as i64, 0) };
        localtime_r => |a| { let (p, d) = (a.u(), a.u()); put_tm(d, mem::r32(p) as i32 as i64, offset()) };
        gmtime_r => |a| { let (p, d) = (a.u(), a.u()); put_tm(d, mem::r32(p) as i32 as i64, 0) };
        mktime => |a| { let p = a.u(); let g = |i: u32| mem::r32(p + i * 4) as i32 as i64; let m = g(4); let t = days(g(5) + 1900 + m.div_euclid(12), m.rem_euclid(12) + 1, 1) * 86400 + (g(3) - 1) * 86400 + g(2) * 3600 + g(1) * 60 + g(0) - offset(); put_tm(p, t, offset()); t as i32 };
        strftime => |a| { let (d, n) = (a.u(), a.u()); let f = a.b(); let s = strftime(f, a.u()); if s.len() as u32 >= n { 0 } else { mem::put_text(d, &s); s.len() as u32 } };
        tzset => |a| ();
        nanosleep => |a| { let p = a.u(); std::thread::sleep(std::time::Duration::new(mem::r32(p) as u64, mem::r32(p + 4))); 0 };

        __errno => |a| a.ctx().errno;
        __cxa_atexit => |a| 0; __cxa_finalize => |a| (); atexit => |a| 0;
        __stack_chk_fail => |a| die("guest stack corrupted", a.c);
        abort => |a| die("abort called by the game", a.c);
        exit => |a| { let n = a.u(); leave(&format!("game exit {n}")) };
        _exit => |a| leave("game exit");
        getenv => |a| 0; putenv => |a| 0;
        setlocale => |a| { a.u(); mem::new_text("C") };
        sysconf => |a| match a.u() { 39 | 40 => 4096, 96 | 97 => 4, 98 => 262144, _ => -1 };
        getauxval => |a| 0;
        uname => |a| { let p = a.u(); mem::slice(p, 390).fill(0); for (i, s) in ["Linux", "localhost", "4.4.0", "1", "armv7l"].iter().enumerate() { mem::put_text(p + i as u32 * 65, s.as_bytes()) } 0 };
        getpid => |a| 1000; getuid => |a| 10000; geteuid => |a| 10000; getegid => |a| 10000; getpwuid => |a| 0;
        getrusage => |a| { a.u(); let p = a.u(); mem::slice(p, 72).fill(0); 0 };
        fork => |a| { quiet("fork"); -1 }; execvp => |a| -1; waitpid => |a| -1; kill => |a| 0; dup2 => |a| -1; pipe => |a| { quiet("pipe"); -1 };
        sigaction => |a| 0; bsd_signal => |a| 0; sigprocmask => |a| 0; pthread_sigmask => |a| 0; raise => |a| die("raise called by the game", a.c);
        openlog => |a| (); closelog => |a| (); syslog => |a| ();
        dlopen => |a| { let n = a.s(); crate::log::debug(&format!("dlopen {n}")); 0 }; dlsym => |a| 0; dlclose => |a| 0; dlerror => |a| mem::new_text("not available");
        __google_potentially_blocking_region_begin => |a| (); __google_potentially_blocking_region_end => |a| ();
        __gnu_Unwind_Find_exidx => |a| { a.u(); let p = a.u(); let (at, n) = elf::lib().exidx; mem::w32(p, n); at };
        __android_log_print => |a| { a.u(); let tag = a.s(); let f = a.b(); let s = fmt::printf(f, &mut Va::Call(a.take())); crate::log::debug(&format!("{tag}: {}", String::from_utf8_lossy(&s))); 1 };
        __android_log_write => |a| { a.u(); let (tag, s) = (a.s(), a.s()); crate::log::debug(&format!("{tag}: {s}")); 1 };

        setjmp => |a| { let p = a.u(); let c = a.ctx(); for i in 4..15 { mem::w32(p + 8 + i * 4, c.r[i as usize]) } 0 };
        sigsetjmp => |a| { let p = a.u(); let c = a.ctx(); for i in 4..15 { mem::w32(p + 8 + i * 4, c.r[i as usize]) } 0 };
        longjmp => |a| { let (p, v) = (a.u(), a.u()); let c = a.ctx(); for i in 4..15 { c.r[i as usize] = mem::r32(p + 8 + i * 4) } v.max(1) };
        siglongjmp => |a| { let (p, v) = (a.u(), a.u()); let c = a.ctx(); for i in 4..15 { c.r[i as usize] = mem::r32(p + 8 + i * 4) } v.max(1) };

        wctype => |a| { let s = a.s(); ["alnum", "alpha", "blank", "cntrl", "digit", "graph", "lower", "print", "punct", "space", "upper", "xdigit"].iter().position(|n| *n == s).map(|i| i as u32 + 1).unwrap_or(0) };
        iswctype => |a| { let (c, k) = (a.u(), a.u()); if c > 127 { false } else { let b = c as u8; match k { 1 => b.is_ascii_alphanumeric(), 2 => b.is_ascii_alphabetic(), 3 => b == 32 || b == 9, 4 => b.is_ascii_control(), 5 => b.is_ascii_digit(), 6 => b.is_ascii_graphic(), 7 => b.is_ascii_lowercase(), 8 => b.is_ascii_graphic() || b == 32, 9 => b.is_ascii_punctuation(), 10 => b.is_ascii_whitespace(), 11 => b.is_ascii_uppercase(), 12 => b.is_ascii_hexdigit(), _ => false } } };
        towupper => |a| { let v = a.u(); if v < 128 { (v as u8).to_ascii_uppercase() as u32 } else { v } };
        towlower => |a| { let v = a.u(); if v < 128 { (v as u8).to_ascii_lowercase() as u32 } else { v } };
        wctob => |a| { let v = a.u(); if v < 128 { v as i32 } else { -1 } }; btowc => |a| { let v = a.u(); if v < 128 { v as i32 } else { -1 } };
        wcslen => |a| { let p = a.u(); let mut n = 0; while mem::r32(p + n * 4) != 0 { n += 1 } n };
        wmemcpy => |a| { let (d, s, n) = (a.u(), a.u(), a.u()); unsafe { std::ptr::copy(mem::host(s), mem::host(d), n as usize * 4) } d };
        wmemmove => |a| { let (d, s, n) = (a.u(), a.u(), a.u()); unsafe { std::ptr::copy(mem::host(s), mem::host(d), n as usize * 4) } d };
        wmemset => |a| { let (d, v, n) = (a.u(), a.u(), a.u()); for i in 0..n { mem::w32(d + i * 4, v) } d };
        wmemchr => |a| { let (p, v, n) = (a.u(), a.u(), a.u()); (0..n).find(|i| mem::r32(p + i * 4) == v).map(|i| p + i * 4).unwrap_or(0) };
        wmemcmp => |a| { let (x, y, n) = (a.u(), a.u(), a.u()); (0..n).map(|i| mem::r32(x + i * 4).cmp(&mem::r32(y + i * 4)) as i32).find(|&v| v != 0).unwrap_or(0) };
        wcrtomb => |a| { let (d, v) = (a.u(), a.u()); if d == 0 { 1 } else { let mut b = [0; 4]; let s = char::from_u32(v).unwrap_or('?').encode_utf8(&mut b); mem::put(d, s.as_bytes()); s.len() as u32 } };
        mbrtowc => |a| { let (d, s, n) = (a.u(), a.u(), a.u()); if s == 0 || n == 0 { 0 } else { let b = mem::r8(s); let k = match b { 0..=0x7f => 1, 0xc0..=0xdf => 2, 0xe0..=0xef => 3, _ => 4u32 }.min(n); let v = String::from_utf8_lossy(mem::slice(s, k)).chars().next().unwrap_or('?'); if d != 0 { mem::w32(d, v as u32) } if b == 0 { 0 } else { k } } };
        wcscoll => |a| { let (x, y) = (a.u(), a.u()); let mut i = 0; loop { let (p, q) = (mem::r32(x + i), mem::r32(y + i)); if p != q { break if p < q { -1 } else { 1 } } if p == 0 { break 0 } i += 4 } };
        wcsxfrm => |a| { quiet("wcsxfrm"); 0 }; wcsftime => |a| 0;
    }
}
static SEED: std::sync::Mutex<u64> = std::sync::Mutex::new(0x1234_abcd_330e);
fn tm_buffer() -> u32 { static B: OnceLock<u32> = OnceLock::new(); *B.get_or_init(|| mem::calloc(64)) }
