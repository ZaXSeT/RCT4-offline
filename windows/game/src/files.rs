//! Guest file access. Paths below ROOT map to the game's own Windows folder. Nothing else is reachable.
use crate::{abi::{Table, Va}, fmt, host, jit::Ctx, mem};
use std::collections::HashMap;
use std::fs::{self, File, OpenOptions};
use std::io::{ErrorKind, Read, Seek, SeekFrom, Write};
use std::path::PathBuf;
use std::sync::{Arc, Mutex, OnceLock};

pub const ROOT: &str = "/data/data/com.atari.mobile.rct4m";
/// The game package as the game sees it.
pub const GAME: &str = "/data/app/com.atari.mobile.rct4m/base.apk";
pub static GAME_FILE: OnceLock<PathBuf> = OnceLock::new();
#[link(name = "advapi32")]
extern "system" { #[link_name = "SystemFunction036"] fn random(p: *mut u8, n: u32) -> u8; }
const RANDOM: i32 = 99;
pub static HOME: OnceLock<PathBuf> = OnceLock::new();

pub fn path(guest: &str) -> Option<PathBuf> {
    if guest == GAME { return GAME_FILE.get().cloned(); }
    let rest = if let Some(r) = guest.strip_prefix(ROOT) { r } else if guest.starts_with('/') { return None } else { guest };
    let mut p = HOME.get().unwrap().clone();
    for part in rest.split('/') {
        match part { "" | "." => {} ".." => return None, _ => p.push(part.replace(['\\', ':', '*', '?', '"', '<', '>', '|'], "_")) }
    }
    Some(p)
}

pub struct Stream { f: File, buf: Vec<u8>, pos: usize, out: Vec<u8>, eof: bool, err: bool }
impl Stream {
    fn new(f: File) -> Self { Stream { f, buf: Vec::new(), pos: 0, out: Vec::new(), eof: false, err: false } }
    fn flush(&mut self) -> bool { if self.out.is_empty() { return true; } let r = self.f.write_all(&self.out).is_ok(); self.out.clear(); if !r { self.err = true } r }
    fn read(&mut self, d: &mut [u8]) -> usize {
        self.flush();
        let mut n = 0;
        while n < d.len() {
            if self.pos < self.buf.len() {
                let k = (self.buf.len() - self.pos).min(d.len() - n);
                d[n..n + k].copy_from_slice(&self.buf[self.pos..self.pos + k]);
                self.pos += k; n += k;
            } else if d.len() - n >= 8192 {
                match self.f.read(&mut d[n..]) { Ok(0) => { self.eof = true; break } Ok(k) => n += k, Err(_) => { self.err = true; break } }
            } else {
                self.buf.resize(8192, 0); self.pos = 0;
                let k = self.f.read(&mut self.buf).unwrap_or(0);
                self.buf.truncate(k);
                if k == 0 { self.eof = true; break }
            }
        }
        n
    }
    fn sync(&mut self) { self.flush(); let back = self.buf.len() - self.pos; if back > 0 { let _ = self.f.seek(SeekFrom::Current(-(back as i64))); } self.buf.clear(); self.pos = 0 }
    fn write(&mut self, d: &[u8]) -> usize { if !self.buf.is_empty() { self.sync() } self.out.extend(d); if self.out.len() > 16384 && !self.flush() { return 0; } d.len() }
    fn seek(&mut self, to: SeekFrom) -> bool { self.sync(); self.eof = false; self.f.seek(to).is_ok() }
    fn tell(&mut self) -> i64 { let p = self.f.stream_position().unwrap_or(0) as i64; p - (self.buf.len() - self.pos) as i64 + self.out.len() as i64 }
}
static STREAMS: Mutex<Option<HashMap<u32, Arc<Mutex<Stream>>>>> = Mutex::new(None);
/// Descriptors. The C++ library opens a FILE and then works on its descriptor, so streams have one too.
enum Handle { File(File), Stream(Arc<Mutex<Stream>>) }
static FDS: Mutex<Option<HashMap<i32, Handle>>> = Mutex::new(None);
fn new_fd(h: Handle) -> i32 { let mut g = FDS.lock().unwrap(); let g = g.get_or_insert_with(HashMap::new); let id = (100..).find(|k| !g.contains_key(k)).unwrap(); g.insert(id, h); id }
pub static STDIO: OnceLock<u32> = OnceLock::new();

pub fn stream(p: u32) -> Option<Arc<Mutex<Stream>>> { STREAMS.lock().unwrap().get_or_insert_with(HashMap::new).get(&p).cloned() }
fn put_stream(f: File) -> u32 {
    let (p, s) = (mem::calloc(96), Arc::new(Mutex::new(Stream::new(f))));
    mem::w16(p + 14, new_fd(Handle::Stream(s.clone())) as u16);       // FILE._file
    STREAMS.lock().unwrap().get_or_insert_with(HashMap::new).insert(p, s);
    p
}
pub fn errno(c: &Ctx, e: u32) { mem::w32(c.errno, e) }
fn code(e: &std::io::Error) -> u32 { match e.kind() { ErrorKind::NotFound => 2, ErrorKind::PermissionDenied => 13, ErrorKind::AlreadyExists => 17, ErrorKind::DirectoryNotEmpty => 39, _ => 5 } }
fn done(c: &Ctx, r: std::io::Result<()>) -> i32 { match r { Ok(()) => 0, Err(e) => { errno(c, code(&e)); -1 } } }
fn no_path(c: &Ctx, p: &str) -> i32 { crate::log::once(&format!("path outside the game folder: {p}")); errno(c, 2); -1 }

fn is_std(p: u32) -> bool { let s = *STDIO.get().unwrap(); p >= s && p < s + 84 * 3 }
fn write_to(p: u32, d: &[u8]) -> usize {
    if is_std(p) { crate::log::write(&format!("game: {}", String::from_utf8_lossy(d).trim_end())); return d.len(); }
    stream(p).map(|s| s.lock().unwrap().write(d)).unwrap_or(0)
}
fn getc(p: u32) -> i32 { let mut b = [0]; match stream(p) { Some(s) if s.lock().unwrap().read(&mut b) == 1 => b[0] as i32, _ => -1 } }

fn time_of(m: &fs::Metadata) -> u32 { m.modified().ok().and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok()).map(|d| d.as_secs() as u32).unwrap_or(0) }
fn put_stat(at: u32, m: &fs::Metadata) {
    mem::slice(at, 104).fill(0);
    mem::w32(at + 16, if m.is_dir() { 0o040755 } else { 0o100644 });
    mem::w32(at + 20, 1);
    mem::w64(at + 48, m.len());
    mem::w32(at + 56, 4096);
    mem::w64(at + 64, m.len().div_ceil(512));
    for o in [72, 80, 88] { mem::w32(at + o, time_of(m)) }
}
fn stat(c: &Ctx, p: String, at: u32) -> i32 {
    let Some(h) = path(&p) else { return no_path(c, &p) };
    match fs::metadata(h) { Ok(m) => { put_stat(at, &m); 0 } Err(e) => { errno(c, code(&e)); -1 } }
}
fn whence(w: i32, off: i64) -> SeekFrom { match w { 0 => SeekFrom::Start(off.max(0) as u64), 1 => SeekFrom::Current(off), _ => SeekFrom::End(off) } }

pub fn register(t: &mut Table) {
    host! { t;
        fopen => |a| {
            let (p, m) = (a.s(), a.s());
            let mut o = OpenOptions::new();
            let plus = m.contains('+');
            match m.as_bytes().first() {
                Some(b'r') => o.read(true).write(plus),
                Some(b'w') => o.write(true).create(true).truncate(true).read(plus),
                _ => o.append(true).create(true).read(plus),
            };
            match path(&p) {
                None => { no_path(a.ctx(), &p); 0 }
                Some(h) if h.is_dir() => { errno(a.ctx(), 21); 0 }
                Some(h) => match o.open(&h) { Ok(f) => put_stream(f), Err(e) => { crate::log::debug(&format!("fopen {p} {m}: {e}")); errno(a.ctx(), code(&e)); 0 } }
            }
        };
        fclose => |a| { let p = a.u(); if is_std(p) { 0 } else { match STREAMS.lock().unwrap().get_or_insert_with(HashMap::new).remove(&p) { Some(s) => { s.lock().unwrap().flush(); fd_close(mem::r16(p + 14) as i32); mem::free(p); 0 } None => -1 } } };
        fread => |a| { let (p, size, n, f) = (a.u(), a.u(), a.u(), a.u()); if size == 0 || n == 0 { 0 } else { match stream(f) { Some(s) => s.lock().unwrap().read(mem::slice(p, size * n)) as u32 / size, None => 0 } } };
        fwrite => |a| { let (p, size, n, f) = (a.u(), a.u(), a.u(), a.u()); if size == 0 || n == 0 { 0 } else { write_to(f, mem::slice(p, size * n)) as u32 / size } };
        fflush => |a| { let p = a.u(); if p != 0 && !is_std(p) { if let Some(s) = stream(p) { s.lock().unwrap().flush(); } } 0 };
        fseek => |a| { let (f, o, w) = (a.u(), a.i(), a.i()); match stream(f) { Some(s) if s.lock().unwrap().seek(whence(w, o as i64)) => 0, _ => -1 } };
        fseeko => |a| { let (f, o, w) = (a.u(), a.i(), a.i()); match stream(f) { Some(s) if s.lock().unwrap().seek(whence(w, o as i64)) => 0, _ => -1 } };
        ftell => |a| { let f = a.u(); stream(f).map(|s| s.lock().unwrap().tell() as i32).unwrap_or(-1) };
        ftello => |a| { let f = a.u(); stream(f).map(|s| s.lock().unwrap().tell() as i32).unwrap_or(-1) };
        feof => |a| { let f = a.u(); stream(f).map(|s| s.lock().unwrap().eof).unwrap_or(false) };
        ferror => |a| { let f = a.u(); stream(f).map(|s| s.lock().unwrap().err).unwrap_or(false) };
        clearerr => |a| { let f = a.u(); if let Some(s) = stream(f) { let mut s = s.lock().unwrap(); s.eof = false; s.err = false } };
        setvbuf => |a| 0;
        getc => |a| { let f = a.u(); getc(f) };
        getwc => |a| { let f = a.u(); getc(f) };
        ungetc => |a| { let (ch, f) = (a.u(), a.u()); if let Some(s) = stream(f) { let mut s = s.lock().unwrap(); s.eof = false; if s.pos > 0 { s.pos -= 1; let p = s.pos; s.buf[p] = ch as u8 } else { s.buf.insert(0, ch as u8) } } ch };
        ungetwc => |a| -1;
        fgets => |a| {
            let (p, n, f) = (a.u(), a.u(), a.u());
            let mut k = 0;
            while k + 1 < n { let ch = getc(f); if ch < 0 { break } mem::w8(p + k, ch as u8); k += 1; if ch == 10 { break } }
            if k == 0 { 0 } else { mem::w8(p + k, 0); p }
        };
        putc => |a| { let (ch, f) = (a.u(), a.u()); write_to(f, &[ch as u8]); ch & 255 };
        fputc => |a| { let (ch, f) = (a.u(), a.u()); write_to(f, &[ch as u8]); ch & 255 };
        putwc => |a| { let (ch, f) = (a.u(), a.u()); write_to(f, &[ch as u8]); ch };
        fputs => |a| { let s = a.b(); let f = a.u(); write_to(f, s); 0 };
        puts => |a| { let s = a.b(); write_to(*STDIO.get().unwrap(), s); 0 };
        printf => |a| { let f = a.b(); let s = fmt::printf(f, &mut Va::Call(a.take())); write_to(*STDIO.get().unwrap(), &s); s.len() as u32 };
        fprintf => |a| { let p = a.u(); let f = a.b(); let s = fmt::printf(f, &mut Va::Call(a.take())); write_to(p, &s); s.len() as u32 };
        vfprintf => |a| { let p = a.u(); let f = a.b(); let s = fmt::printf(f, &mut Va::List(a.u())); write_to(p, &s); s.len() as u32 };
        remove => |a| { let p = a.s(); match path(&p) { Some(h) => { let r = if h.is_dir() { fs::remove_dir(h) } else { fs::remove_file(h) }; done(a.ctx(), r) } None => no_path(a.ctx(), &p) } };
        unlink => |a| { let p = a.s(); match path(&p) { Some(h) => done(a.ctx(), fs::remove_file(h)), None => no_path(a.ctx(), &p) } };
        rmdir => |a| { let p = a.s(); match path(&p) { Some(h) => done(a.ctx(), fs::remove_dir(h)), None => no_path(a.ctx(), &p) } };
        mkdir => |a| { let p = a.s(); match path(&p) { Some(h) if h.exists() => { errno(a.ctx(), 17); -1 } Some(h) => done(a.ctx(), fs::create_dir(h)), None => no_path(a.ctx(), &p) } };
        rename => |a| { let (p, q) = (a.s(), a.s()); match (path(&p), path(&q)) { (Some(x), Some(y)) => done(a.ctx(), fs::rename(x, y)), _ => no_path(a.ctx(), &p) } };
        access => |a| { let p = a.s(); match path(&p) { Some(h) if h.exists() => 0, Some(_) => { errno(a.ctx(), 2); -1 } None => no_path(a.ctx(), &p) } };
        stat => |a| { let (p, s) = (a.s(), a.u()); stat(a.ctx(), p, s) };
        lstat => |a| { let (p, s) = (a.s(), a.u()); stat(a.ctx(), p, s) };
        chmod => |a| 0; umask => |a| 0o22; utime => |a| 0;
        truncate => |a| { let (p, n) = (a.s(), a.u()); match path(&p) { Some(h) => done(a.ctx(), OpenOptions::new().write(true).open(h).and_then(|f| f.set_len(n as u64))), None => no_path(a.ctx(), &p) } };
        mkstemp => |a| -1; fdopen => |a| 0;
        getcwd => |a| { let (p, n) = (a.u(), a.u()); if p == 0 || n < 8 { 0 } else { mem::put_text(p, ROOT.as_bytes()); p } };
        chdir => |a| 0;
        dirname => |a| { let p = a.s(); mem::new_text(match p.trim_end_matches('/').rsplit_once('/') { Some(("", _)) => "/", Some((d, _)) => d, None => "." }) };
        open => |a| {
            let (p, flags) = (a.s(), a.u());
            let mut o = OpenOptions::new();
            o.read(flags & 3 != 1).write(flags & 3 != 0).create(flags & 0o100 != 0 && flags & 3 != 0).truncate(flags & 0o1000 != 0 && flags & 3 != 0);
            if flags & 0o2000 != 0 { o.append(true); }
            match path(&p) {
                None if p == "/dev/urandom" || p == "/dev/random" => RANDOM,
                None => no_path(a.ctx(), &p),
                Some(h) => match o.open(h) { Ok(f) => new_fd(Handle::File(f)), Err(e) => { errno(a.ctx(), code(&e)); -1 } }
            }
        };
        lseek => |a| { let (fd, o, w) = (a.i(), a.i(), a.i()); with(fd, |f| f.seek(whence(w, o as i64)).map(|v| v as i32)) };
        fsync => |a| 0;
        fstat => |a| { let (fd, at) = (a.i(), a.u()); if fd == RANDOM { mem::slice(at, 104).fill(0); mem::w32(at + 16, 0o020666); mem::w32(at + 12, 9) } if fd == RANDOM { 0 } else { with(fd, |f| { put_stat(at, &f.metadata()?); Ok(0) }) } };
        opendir => |a| {
            let p = a.s();
            match path(&p).map(fs::read_dir) {
                Some(Ok(d)) => { let v: Vec<(String, bool)> = d.flatten().map(|e| (e.file_name().to_string_lossy().into_owned(), e.path().is_dir())).collect(); let id = mem::calloc(288); DIRS.lock().unwrap().get_or_insert_with(HashMap::new).insert(id, (v, 0)); id }
                _ => { errno(a.ctx(), 2); 0 }
            }
        };
        readdir => |a| {
            let d = a.u();
            match DIRS.lock().unwrap().get_or_insert_with(HashMap::new).get_mut(&d) {
                Some((v, i)) if *i < v.len() => { let (n, dir) = &v[*i]; *i += 1; mem::w64(d, *i as u64); mem::w64(d + 8, *i as u64); mem::w16(d + 16, 280); mem::w8(d + 18, if *dir { 4 } else { 8 }); mem::put_text(d + 19, &n.as_bytes()[..n.len().min(255)]); d }
                _ => 0,
            }
        };
        closedir => |a| { let d = a.u(); if DIRS.lock().unwrap().get_or_insert_with(HashMap::new).remove(&d).is_some() { mem::free(d) } 0 };
    }
}
static DIRS: Mutex<Option<HashMap<u32, (Vec<(String, bool)>, usize)>>> = Mutex::new(None);
fn with(fd: i32, f: impl FnOnce(&mut File) -> std::io::Result<i32>) -> i32 {
    let mut g = FDS.lock().unwrap();
    match g.get_or_insert_with(HashMap::new).get_mut(&fd) {
        Some(Handle::File(x)) => f(x).unwrap_or(-1),
        Some(Handle::Stream(s)) => { let s = s.clone(); drop(g); let mut s = s.lock().unwrap(); s.sync(); f(&mut s.f).unwrap_or(-1) }
        None => -1,
    }
}
/// Used by read, write and close, which sockets share.
pub fn fd_read(fd: i32, d: &mut [u8]) -> i32 { if fd == RANDOM { unsafe { random(d.as_mut_ptr(), d.len() as u32); } return d.len() as i32; } with(fd, |f| f.read(d).map(|n| n as i32)) }
pub fn fd_write(fd: i32, d: &[u8]) -> i32 { if fd == 1 || fd == 2 { crate::log::write(&format!("game: {}", String::from_utf8_lossy(d).trim_end())); return d.len() as i32; } with(fd, |f| f.write(d).map(|n| n as i32)) }
pub fn fd_close(fd: i32) -> bool { fd == RANDOM || FDS.lock().unwrap().get_or_insert_with(HashMap::new).remove(&fd).is_some() }
/// Write everything that is still buffered. Called before the program ends.
pub fn flush_all() { if let Some(m) = STREAMS.lock().unwrap().as_ref() { for s in m.values() { s.lock().unwrap().flush(); } } }
