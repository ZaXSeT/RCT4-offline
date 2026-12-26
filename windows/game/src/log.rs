//! A small log file next to the saves.
use std::collections::HashSet;
use std::io::Write;
use std::sync::{atomic::{AtomicBool, Ordering}, Mutex};
static OUT: Mutex<Option<std::fs::File>> = Mutex::new(None);
static SEEN: Mutex<Option<HashSet<String>>> = Mutex::new(None);
pub static VERBOSE: AtomicBool = AtomicBool::new(false);
pub fn open(p: &std::path::Path) { *OUT.lock().unwrap() = std::fs::File::create(p).ok() }
pub fn write(s: &str) {
    let t = crate::libc::uptime().as_millis() - 1_000_000;
    if let Some(f) = OUT.lock().unwrap_or_else(|e| e.into_inner()).as_mut() { let _ = writeln!(f, "{:>5}.{:03} {s}", t / 1000, t % 1000); }
}
pub fn debug(s: &str) { if VERBOSE.load(Ordering::Relaxed) { write(s) } }
/// For messages that would otherwise repeat every frame.
pub fn once(s: &str) { if SEEN.lock().unwrap().get_or_insert_with(HashSet::new).insert(s.to_string()) { write(s) } }
#[macro_export]
macro_rules! log { ($($x:tt)*) => { $crate::log::write(&format!($($x)*)) } }
