//! Loads the game's 32-bit ARM library and connects its imports.
use crate::{jit, mem};
use std::collections::HashMap;
use std::sync::OnceLock;

pub struct Library {
    pub symbols: HashMap<String, (u32, u32)>, // name to address (with Thumb bit) and size
    sorted: Vec<(u32, u32, String)>,
    pub init: Vec<u32>,
    pub exidx: (u32, u32),
    pub text: (u32, u32),
}
static LIB: OnceLock<Library> = OnceLock::new();
pub fn lib() -> &'static Library { LIB.get().unwrap() }
pub const BASE: u32 = jit::TABLE_BASE;

pub fn load(d: &[u8], resolve: impl Fn(&str) -> u32) {
    let u = |o: usize| u32::from_le_bytes(d[o..o + 4].try_into().unwrap());
    let h = |o: usize| u16::from_le_bytes(d[o..o + 2].try_into().unwrap());
    assert!(d[..4] == *b"\x7fELF" && h(18) == 40, "not an ARM library");
    let (ph, pn) = (u(28) as usize, h(44) as usize);
    let segs: Vec<[u32; 8]> = (0..pn).map(|i| std::array::from_fn(|k| u(ph + i * 32 + k * 4))).collect();
    let end = segs.iter().filter(|s| s[0] == 1).map(|s| s[2] + s[5]).max().unwrap();
    mem::map(BASE, (end + 0xffff) & !0xffff);
    let mut text = (0, 0);
    for s in segs.iter().filter(|s| s[0] == 1) {
        mem::put(BASE + s[2], &d[s[1] as usize..(s[1] + s[4]) as usize]);
        if s[6] & 1 != 0 { text = (BASE + s[2], BASE + s[2] + s[5]) }
    }
    let ex = segs.iter().find(|s| s[0] == 0x7000_0001).map(|s| (BASE + s[2], s[5] / 8)).unwrap_or((0, 0));
    let dy = segs.iter().find(|s| s[0] == 2).expect("no dynamic section");
    let mut tag: HashMap<u32, u32> = HashMap::new();
    let mut a = BASE + dy[2];
    while mem::r32(a) != 0 { tag.entry(mem::r32(a)).or_insert(mem::r32(a + 4)); a += 8 }
    let t = |k: u32| tag.get(&k).copied().unwrap_or(0);
    let (strtab, symtab, hash) = (BASE + t(5), BASE + t(6), BASE + t(4));
    let count = mem::r32(hash + 4);
    let sym = |i: u32| { let s = symtab + i * 16; (mem::text(strtab + mem::r32(s)), mem::r32(s + 4), mem::r32(s + 8), mem::r8(s + 12), mem::r16(s + 14)) };
    let (mut symbols, mut sorted) = (HashMap::new(), Vec::new());
    let mut address = vec![0u32; count as usize];
    for i in 1..count {
        let (name, value, size, info, section) = sym(i);
        if section != 0 {
            address[i as usize] = BASE + value;
            if info & 15 == 2 { sorted.push(((BASE + value) & !1, size, name.clone())) }
            symbols.insert(name, (BASE + value, size));
        } else if !name.is_empty() {
            address[i as usize] = resolve(&name);
        }
    }
    sorted.sort();
    for (at, size) in [(t(17), t(18)), (t(23), t(2))] {
        for k in 0..size / 8 {
            let (o, info) = (BASE + mem::r32(BASE + at + k * 8), mem::r32(BASE + at + k * 8 + 4));
            let s = address[(info >> 8) as usize];
            match info & 255 {
                23 => mem::w32(o, mem::r32(o) + BASE),
                21 | 22 => mem::w32(o, s),
                2 => mem::w32(o, mem::r32(o).wrapping_add(s)),
                0 => {}
                other => panic!("relocation type {other}"),
            }
        }
    }
    let mut init = Vec::new();
    if t(12) != 0 { init.push(BASE + t(12)) }
    for i in 0..t(27) / 4 { let f = mem::r32(BASE + t(25) + i * 4); if f != 0 && f != !0 { init.push(f) } }
    let _ = LIB.set(Library { symbols, sorted, init, exidx: ex, text });
}

impl Library {
    pub fn find(&self, name: &str) -> u32 { self.symbols.get(name).map(|s| s.0).unwrap_or(0) }
    /// Addresses of all functions whose name contains the text.
    pub fn matching(&self, part: &str) -> Vec<u32> { self.sorted.iter().filter(|s| s.2.contains(part)).map(|s| s.0).collect() }
    pub fn name(&self, pc: u32) -> String {
        let p = pc & !1;
        let i = self.sorted.partition_point(|s| s.0 <= p);
        if i > 0 {
            let s = &self.sorted[i - 1];
            if p < s.0 + s.1.max(4) + 64 { return format!("{}+{:x}", demangle(&s.2), p - s.0); }
        }
        format!("{pc:08x}")
    }
    /// Does this word look like a return address? Used only for crash reports.
    pub fn is_return(&self, v: u32) -> bool {
        if v < self.text.0 + 8 || v >= self.text.1 { return false; }
        if v & 1 != 0 { let h = mem::r16(v - 5); let l = mem::r16(v - 3); (h >> 11 == 30 && l >> 11 >= 29) || l >> 7 == 0x8f }
        else { v & 3 == 0 && mem::r32(v - 4) >> 24 & 15 == 11 }
    }
}
pub fn name(pc: u32) -> String {
    if let Some(n) = jit::stub_name(pc) { return n; }
    LIB.get().map(|l| l.name(pc)).unwrap_or_else(|| format!("{pc:08x}"))
}
/// Short readable form of the common C++ names. Not a full demangler.
fn demangle(s: &str) -> String {
    let Some(rest) = s.strip_prefix("_ZNK").or(s.strip_prefix("_ZN")).or(s.strip_prefix("_Z")) else { return s.into() };
    let (mut out, mut r) = (Vec::new(), rest);
    loop {
        let n = r.bytes().take_while(|b| b.is_ascii_digit()).count();
        if n == 0 { if r.starts_with("C1") || r.starts_with("C2") { out.push("new") } if r.starts_with("D0") || r.starts_with("D1") || r.starts_with("D2") { out.push("~") } break }
        let k: usize = r[..n].parse().unwrap_or(0);
        if k == 0 || n + k > r.len() { break }
        out.push(&r[n..n + k]);
        r = &r[n + k..];
    }
    if out.is_empty() { s.into() } else { out.join("::") }
}
