//! Guest memory. One reserved 4 GB window makes a 32-bit guest address an offset from BASE.
//! Windows commits pages only on request, so the game uses little real memory.
use std::collections::BTreeMap;
use std::sync::Mutex;

#[link(name = "kernel32")]
extern "system" {
    fn VirtualAlloc(at: *mut u8, size: usize, kind: u32, protect: u32) -> *mut u8;
    fn VirtualFree(at: *mut u8, size: usize, kind: u32) -> i32;
    fn VirtualUnlock(at: *mut u8, size: usize) -> i32;
    fn SetProcessWorkingSetSize(p: isize, a: usize, b: usize) -> i32;
}
const COMMIT: u32 = 0x1000;
const RESERVE: u32 = 0x2000;
const DECOMMIT: u32 = 0x4000;
const RESET: u32 = 0x80000;
pub const RW: u32 = 4;
pub const RWX: u32 = 0x40;

pub static mut BASE: *mut u8 = std::ptr::null_mut();

pub fn reserve(size: usize, protect: u32) -> *mut u8 {
    let p = unsafe { VirtualAlloc(std::ptr::null_mut(), size, RESERVE, protect) };
    assert!(!p.is_null(), "cannot reserve {size} bytes");
    p
}
pub fn commit(at: *mut u8, size: usize, protect: u32) {
    let p = unsafe { VirtualAlloc(at, size, COMMIT, protect) };
    assert!(!p.is_null(), "out of memory, {size} bytes");
}
pub fn init() {
    unsafe { BASE = reserve(0x1_0001_0000, 1) }
}
pub fn host(a: u32) -> *mut u8 {
    unsafe { BASE.add(a as usize) }
}
pub fn map(at: u32, size: u32) {
    commit(host(at), size as usize, RW)
}

struct Space {
    next: u32,
    holes: BTreeMap<u32, u32>,
}
static SPACE: Mutex<Space> = Mutex::new(Space { next: 0x2000_0000, holes: BTreeMap::new() });

/// Fresh zeroed pages for stacks, large blocks and files.
pub fn map_new(size: u32) -> u32 {
    let size = (size + 0xffff) & !0xffff;
    let mut s = SPACE.lock().unwrap();
    let hole = s.holes.iter().find(|(_, &n)| n >= size).map(|(&a, &n)| (a, n));
    let at = if let Some((a, n)) = hole {
        s.holes.remove(&a);
        if n > size { s.holes.insert(a + size, n - size); }
        a
    } else {
        let a = s.next;
        assert!(a < 0xf000_0000 - size, "guest address space is full");
        s.next += size;
        a
    };
    drop(s);
    map(at, size);
    at
}
pub fn unmap(at: u32, size: u32) {
    let mut size = (size + 0xffff) & !0xffff;
    unsafe { VirtualFree(host(at), size as usize, DECOMMIT); }
    let mut s = SPACE.lock().unwrap();
    if let Some(n) = s.holes.remove(&(at + size)) { size += n; }
    if let Some((&a, &n)) = s.holes.range(..at).next_back() {
        if a + n == at { s.holes.insert(a, n + size); return; }
    }
    s.holes.insert(at, size);
}

macro_rules! access { ($r:ident $w:ident $t:ty) => {
    pub fn $r(a: u32) -> $t { unsafe { (host(a) as *const $t).read_unaligned() } }
    pub fn $w(a: u32, v: $t) { unsafe { (host(a) as *mut $t).write_unaligned(v) } }
} }
access!(r8 w8 u8);
access!(r16 w16 u16);
access!(r32 w32 u32);
access!(r64 w64 u64);

pub fn slice(a: u32, n: u32) -> &'static mut [u8] {
    if n == 0 { return &mut []; }
    unsafe { std::slice::from_raw_parts_mut(host(a), n as usize) }
}
pub fn len(a: u32) -> u32 {
    let mut n = 0;
    while r8(a + n) != 0 { n += 1; }
    n
}
pub fn text(a: u32) -> String {
    if a == 0 { return "(null)".into(); }
    String::from_utf8_lossy(slice(a, len(a))).into_owned()
}
pub fn put(a: u32, b: &[u8]) { slice(a, b.len() as u32).copy_from_slice(b) }
pub fn put_text(a: u32, s: &[u8]) { put(a, s); w8(a + s.len() as u32, 0) }

// ---- malloc ----
// Size classes for small blocks. Blocks above 64 KB get their own pages and return them to Windows.
const BIG: u32 = 0x0b16_b10c;
struct Heap { free: [u32; 64], cursor: u32, limit: u32, used: usize, peak: usize, idle: usize, spare: Vec<(u32, u32)> }
static HEAP: Mutex<Heap> = Mutex::new(Heap { free: [0; 64], cursor: 0, limit: 0, used: 0, peak: 0, idle: 0, spare: Vec::new() });

fn class(n: u32) -> usize {
    if n <= 512 { return ((n + 15) >> 4) as usize; }
    let (mut c, mut s) = (32, 512);
    loop {
        for q in 1..=4 { c += 1; if n <= s + s / 4 * q { return c; } }
        s *= 2;
    }
}
fn class_size(c: usize) -> u32 {
    if c <= 32 { return (c as u32) << 4; }
    let k = c as u32 - 33;
    let s = 512 << (k / 4);
    s + s / 4 * (k % 4 + 1)
}
fn cell(c: usize) -> u32 { (class_size(c) + 8 + 15) & !15 }

pub fn alloc(n: u32) -> u32 {
    let n = n.max(1);
    if n > 65536 - 16 {
        let p = map_new(n + 16);
        w32(p + 8, n);
        w32(p + 12, BIG);
        let mut h = HEAP.lock().unwrap();
        h.used += n as usize;
        h.peak = h.peak.max(h.used);
        return p + 16;
    }
    let c = class(n);
    let size = cell(c);
    let mut h = HEAP.lock().unwrap();
    h.used += size as usize;
    h.peak = h.peak.max(h.used);
    let p = h.free[c];
    if p != 0 {
        h.free[c] = r32(p);
        h.idle -= size as usize;
        w32(p - 8, n);
        return p;
    }
    if h.cursor + size > h.limit {
        let (a, b) = (h.cursor, h.limit);
        if b > a && b - a >= 256 { h.spare.push((a, b)) }
        if let Some(i) = h.spare.iter().position(|s| s.1 - s.0 >= size) { (h.cursor, h.limit) = h.spare.swap_remove(i) }
        else {
            let chunk = 1 << 20;
            h.cursor = map_new(chunk) + 8;
            h.limit = h.cursor + chunk - 16;
        }
    }
    let p = h.cursor + 8;
    h.cursor += size;
    w32(p - 8, n);
    w32(p - 4, c as u32);
    p
}
pub fn calloc(n: u32) -> u32 {
    let p = alloc(n);
    slice(p, n).fill(0);
    p
}
pub fn free(p: u32) {
    if p == 0 { return; }
    let (n, c) = (r32(p - 8), r32(p - 4));
    if c == BIG {
        HEAP.lock().unwrap().used -= n as usize;
        unmap(p - 16, n + 16);
        return;
    }
    if c == 0 || c >= 64 { crate::log!("free of unknown block {p:08x}"); return; }
    let mut h = HEAP.lock().unwrap();
    h.used -= cell(c as usize) as usize;
    h.idle += cell(c as usize) as usize;
    w32(p, h.free[c as usize]);
    h.free[c as usize] = p;
}
/// Give whole free pages back to Windows. Loading a park leaves many of them behind.
pub fn trim() -> bool {
    let mut h = HEAP.lock().unwrap();
    if h.idle < 4 << 20 { return false; }
    let mut cells: Vec<(u32, u32, u8)> = Vec::new();                  // start, size and class of every free block
    for c in 1..64 { let mut p = std::mem::take(&mut h.free[c]); while p != 0 { cells.push((p - 8, cell(c), c as u8)); p = r32(p) } }
    cells.sort_unstable();
    let (mut i, mut freed) = (0, 0);
    while i < cells.len() {
        let (start, mut end, mut k) = (cells[i].0, cells[i].0, i);
        while k < cells.len() && cells[k].0 == end { end += cells[k].1; k += 1 }
        let (a, b) = ((start + 4095) & !4095, end & !4095);
        if b > a && end - start >= 8192 {
            unsafe { VirtualAlloc(host(a), (b - a) as usize, RESET, RW); VirtualUnlock(host(a), (b - a) as usize); }
            h.spare.push((start, end));
            h.idle -= (end - start) as usize;
            freed += b - a;
        } else {
            for &(s, _, c) in cells[i..k].iter().rev() { w32(s + 8, h.free[c as usize]); h.free[c as usize] = s + 8 }
        }
        i = k;
    }
    crate::log::debug(&format!("returned {} KB, {} KB in use, {} KB idle", freed / 1024, h.used / 1024, h.idle / 1024));
    freed > 0
}
/// Let Windows take back every page that is not in active use, such as start-up code and driver setup data.
pub fn relax() { unsafe { SetProcessWorkingSetSize(-1, usize::MAX, usize::MAX); } }
pub fn realloc(p: u32, n: u32) -> u32 {
    if p == 0 { return alloc(n); }
    if n == 0 { free(p); return 0; }
    let (old, c) = (r32(p - 8), r32(p - 4));
    if c != BIG && n <= class_size(c as usize) { w32(p - 8, n); return p; }
    let q = alloc(n);
    let k = old.min(n);
    slice(q, k).copy_from_slice(slice(p, k));
    free(p);
    q
}
pub fn heap_use() -> (usize, usize) { let h = HEAP.lock().unwrap(); (h.used, h.peak) }
/// A guest copy of a host string. The caller owns it.
pub fn new_text(s: &str) -> u32 { let p = alloc(s.len() as u32 + 1); put_text(p, s.as_bytes()); p }
