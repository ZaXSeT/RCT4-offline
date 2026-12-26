//! Zip archives: reading with inflate, and writing. Enough for the game file, its asset pack and texture packs.
use std::collections::HashMap;
use std::fs::File;
use std::io::{Error, ErrorKind, Read, Result, Seek, SeekFrom, Write};
use std::path::Path;
use std::sync::{Arc, Mutex};

fn bad(why: &str) -> Error { Error::new(ErrorKind::InvalidData, why.to_string()) }
pub fn crc(mut c: u32, d: &[u8]) -> u32 {
    static T: std::sync::OnceLock<[u32; 256]> = std::sync::OnceLock::new();
    let t = T.get_or_init(|| std::array::from_fn(|i| (0..8).fold(i as u32, |c, _| c >> 1 ^ 0xedb8_8320 & 0u32.wrapping_sub(c & 1))));
    c = !c;
    for b in d { c = c >> 8 ^ t[(c as u8 ^ b) as usize] }
    !c
}

#[derive(Clone, Debug)]
pub struct Entry { pub name: String, pub size: u32, pub packed: u32, pub crc: u32, pub method: u16, at: u64 }
/// `start` is where the archive begins: other data, such as this program, may come first.
pub struct Archive { file: Arc<Mutex<File>>, pub start: u64, pub entries: Vec<Entry>, index: HashMap<String, usize> }
impl Archive {
    pub fn open(p: &Path) -> Result<Archive> {
        let mut f = File::open(p)?;
        let n = f.seek(SeekFrom::End(0))?;
        Self::read(Arc::new(Mutex::new(f)), 0, n)
    }
    /// An archive that occupies part of a file, such as the asset pack stored inside the game file.
    pub fn read(file: Arc<Mutex<File>>, start: u64, len: u64) -> Result<Archive> {
        let mut f = file.lock().unwrap();
        let tail = len.min(66000);
        f.seek(SeekFrom::Start(start + len - tail))?;
        let mut t = vec![0; tail as usize];
        f.read_exact(&mut t)?;
        let e = (0..t.len().saturating_sub(21)).rev().find(|&i| t[i..i + 4] == *b"PK\x05\x06").ok_or(bad("not a zip file"))?;
        let u = |d: &[u8], o: usize| u32::from_le_bytes(d[o..o + 4].try_into().unwrap());
        let h = |d: &[u8], o: usize| u16::from_le_bytes(d[o..o + 2].try_into().unwrap());
        let (count, size, offset) = (h(&t, e + 10) as usize, u(&t, e + 12) as u64, u(&t, e + 16) as u64);
        // The archive may follow other data, for example the program itself.
        let dir = start + len - tail + e as u64 - size;
        let base = dir.checked_sub(offset).ok_or(bad("damaged zip file"))?;
        let mut d = vec![0; size as usize];
        f.seek(SeekFrom::Start(dir))?;
        f.read_exact(&mut d)?;
        let (mut entries, mut index, mut p) = (Vec::with_capacity(count), HashMap::with_capacity(count), 0);
        for _ in 0..count {
            if p + 46 > d.len() || d[p..p + 4] != *b"PK\x01\x02" { return Err(bad("damaged zip directory")); }
            let (n, x, c) = (h(&d, p + 28) as usize, h(&d, p + 30) as usize, h(&d, p + 32) as usize);
            let name = String::from_utf8_lossy(&d[p + 46..p + 46 + n]).into_owned();
            index.insert(name.clone(), entries.len());
            entries.push(Entry { name, size: u(&d, p + 24), packed: u(&d, p + 20), crc: u(&d, p + 16), method: h(&d, p + 10), at: base + u(&d, p + 42) as u64 });
            p += 46 + n + x + c;
        }
        drop(f);
        let start = entries.iter().map(|e: &Entry| e.at).min().unwrap_or(base);
        Ok(Archive { file, start, entries, index })
    }
    /// Correct the addresses in an archive that was appended to other data, so that every zip reader accepts the whole file.
    pub fn relocate(p: &Path) -> Result<()> {
        let mut f = std::fs::OpenOptions::new().read(true).write(true).open(p)?;
        let len = f.seek(SeekFrom::End(0))?;
        let tail = len.min(66000);
        f.seek(SeekFrom::Start(len - tail))?;
        let mut t = vec![0; tail as usize];
        f.read_exact(&mut t)?;
        let e = (0..t.len().saturating_sub(21)).rev().find(|&i| t[i..i + 4] == *b"PK\x05\x06").ok_or(bad("not a zip file"))?;
        let u = |d: &[u8], o: usize| u32::from_le_bytes(d[o..o + 4].try_into().unwrap());
        let (size, offset) = (u(&t, e + 12), u(&t, e + 16));
        let dir = (len - tail + e as u64 - size as u64) as u32;
        let shift = dir - offset;
        let mut d = vec![0; size as usize];
        f.seek(SeekFrom::Start(dir as u64))?;
        f.read_exact(&mut d)?;
        let mut p = 0;
        while p + 46 <= d.len() {
            let v = u(&d, p + 42) + shift;
            d[p + 42..p + 46].copy_from_slice(&v.to_le_bytes());
            p += 46 + [28, 30, 32].iter().map(|o| u16::from_le_bytes([d[p + o], d[p + o + 1]]) as usize).sum::<usize>();
        }
        f.seek(SeekFrom::Start(dir as u64))?;
        f.write_all(&d)?;
        f.seek(SeekFrom::Start(len - tail + e as u64 + 16))?;
        f.write_all(&dir.to_le_bytes())
    }
    pub fn find(&self, name: &str) -> Option<&Entry> { self.index.get(name).map(|&i| &self.entries[i]) }
    fn data_at(&self, e: &Entry) -> Result<u64> {
        let mut f = self.file.lock().unwrap();
        let mut h = [0; 30];
        f.seek(SeekFrom::Start(e.at))?;
        f.read_exact(&mut h)?;
        if h[..4] != *b"PK\x03\x04" { return Err(bad("damaged zip entry")); }
        Ok(e.at + 30 + u16::from_le_bytes([h[26], h[27]]) as u64 + u16::from_le_bytes([h[28], h[29]]) as u64)
    }
    pub fn part(&self, e: &Entry) -> Result<Part> { Ok(Part { file: self.file.clone(), at: self.data_at(e)?, len: e.packed as u64, pos: 0 }) }
    pub fn stream(&self, e: &Entry) -> Result<Box<dyn Read + Send>> {
        let p = self.part(e)?;
        match e.method { 0 => Ok(Box::new(std::io::BufReader::with_capacity(16384, p))), 8 => Ok(Box::new(Inflate::new(p))), _ => Err(bad("unknown zip method")) }
    }
    pub fn bytes(&self, e: &Entry) -> Result<Vec<u8>> {
        let mut v = Vec::with_capacity(e.size as usize);
        self.stream(e)?.read_to_end(&mut v)?;
        if v.len() != e.size as usize || crc(0, &v) != e.crc { return Err(bad("damaged zip data")); }
        Ok(v)
    }
    /// The archive stored without compression inside this one.
    pub fn nested(&self, e: &Entry) -> Result<Archive> { if e.method != 0 { return Err(bad("nested archive is compressed")); } Self::read(self.file.clone(), self.data_at(e)?, e.size as u64) }
}
/// A section of a shared file.
pub struct Part { file: Arc<Mutex<File>>, at: u64, pub len: u64, pub pos: u64 }
impl Read for Part {
    fn read(&mut self, d: &mut [u8]) -> Result<usize> {
        let n = d.len().min((self.len - self.pos) as usize);
        if n == 0 { return Ok(0); }
        let mut f = self.file.lock().unwrap();
        f.seek(SeekFrom::Start(self.at + self.pos))?;
        let n = f.read(&mut d[..n])?;
        self.pos += n as u64;
        Ok(n)
    }
}

// ---- inflate ----
struct Huff { count: [u16; 16], symbol: Vec<u16>, fast: Vec<u16> }
impl Huff {
    fn new(len: &[u8]) -> Huff {
        let mut count = [0u16; 16];
        for l in len { count[*l as usize] += 1 }
        count[0] = 0;
        let mut at = [0u16; 16];
        for i in 1..15 { at[i + 1] = at[i] + count[i] }
        let mut symbol = vec![0; len.len()];
        for (s, l) in len.iter().enumerate() { if *l != 0 { symbol[at[*l as usize] as usize] = s as u16; at[*l as usize] += 1 } }
        // Codes of up to 9 bits come from one lookup: symbol * 16 + length.
        let mut fast = vec![0u16; 512];
        let (mut code, mut index) = (0u32, 0usize);
        for l in 1..10u32 {
            for _ in 0..count[l as usize] {
                let mut r = code.reverse_bits() >> (32 - l);
                while r < 512 { fast[r as usize] = symbol[index] << 4 | l as u16; r += 1 << l }
                code += 1; index += 1;
            }
            code <<= 1;
        }
        Huff { count, symbol, fast }
    }
}
pub struct Inflate<R> { r: R, buf: Vec<u8>, pos: usize, end: usize, bits: u64, n: u32, win: Vec<u8>, w: usize, read: usize, state: u8, last: bool, left: usize, dist: usize, lit: Option<(Huff, Huff)> }
impl<R: Read> Inflate<R> {
    pub fn new(r: R) -> Self { Inflate { r, buf: vec![0; 16384], pos: 0, end: 0, bits: 0, n: 0, win: vec![0; 32768], w: 0, read: 0, state: 0, last: false, left: 0, dist: 0, lit: None } }
    fn fill(&mut self) -> Result<()> {
        while self.n <= 48 {
            if self.pos == self.end { self.end = self.r.read(&mut self.buf)?; self.pos = 0; if self.end == 0 { return Ok(()); } }
            self.bits |= (self.buf[self.pos] as u64) << self.n;
            self.pos += 1; self.n += 8;
        }
        Ok(())
    }
    fn take(&mut self, k: u32) -> Result<u32> {
        if self.n < k { self.fill()?; if self.n < k { return Err(bad("zip data ends early")); } }
        let v = self.bits as u32 & ((1u64 << k) - 1) as u32;
        self.bits >>= k; self.n -= k;
        Ok(v)
    }
    fn symbol(&mut self, second: bool) -> Result<u16> {
        if self.n < 16 { self.fill()? }
        let h = self.lit.as_ref().unwrap();
        let h = if second { &h.1 } else { &h.0 };
        let f = h.fast[self.bits as usize & 511];
        if f != 0 { let l = f as u32 & 15; if l > self.n { return Err(bad("zip data ends early")); } self.bits >>= l; self.n -= l; return Ok(f >> 4); }
        let (mut code, mut first, mut index) = (0i32, 0i32, 0i32);
        for l in 1..16 {
            code |= (self.bits >> (l - 1) & 1) as i32;
            let c = h.count[l] as i32;
            if code - c < first { if l as u32 > self.n { break } let s = h.symbol[(index + code - first) as usize]; self.bits >>= l; self.n -= l as u32; return Ok(s); }
            index += c; first = (first + c) << 1; code <<= 1;
        }
        Err(bad("wrong zip code"))
    }
    fn block(&mut self) -> Result<()> {
        if self.last { self.state = 3; return Ok(()); }
        self.last = self.take(1)? == 1;
        match self.take(2)? {
            0 => { let k = self.n & 7; self.take(k)?; let l = self.take(16)?; let c = self.take(16)?; if l != !c & 0xffff { return Err(bad("wrong zip block")); } self.left = l as usize; self.state = 1 }
            1 => { let mut l = [8u8; 288]; l[144..256].fill(9); l[256..280].fill(7); self.lit = Some((Huff::new(&l), Huff::new(&[5; 30]))); self.state = 2 }
            2 => {
                let (nl, nd, nc) = (self.take(5)? as usize + 257, self.take(5)? as usize + 1, self.take(4)? as usize + 4);
                let mut l = [0u8; 320];
                const O: [usize; 19] = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15];
                for o in O.iter().take(nc) { l[*o] = self.take(3)? as u8 }
                self.lit = Some((Huff::new(&l[..19]), Huff::new(&[])));
                let (mut v, mut i) = ([0u8; 320], 0);
                while i < nl + nd {
                    let s = self.symbol(false)?;
                    if s < 16 { v[i] = s as u8; i += 1; continue }
                    let (x, k) = match s { 16 => { if i == 0 { return Err(bad("wrong zip table")); } (v[i - 1], 3 + self.take(2)?) } 17 => (0, 3 + self.take(3)?), _ => (0, 11 + self.take(7)?) };
                    if i + k as usize > nl + nd { return Err(bad("wrong zip table")); }
                    for _ in 0..k { v[i] = x; i += 1 }
                }
                self.lit = Some((Huff::new(&v[..nl]), Huff::new(&v[nl..nl + nd])));
                self.state = 2;
            }
            _ => return Err(bad("wrong zip block type")),
        }
        Ok(())
    }
    fn put(&mut self, b: u8) { self.win[self.w & 32767] = b; self.w += 1 }
}
impl<R: Read> Read for Inflate<R> {
    fn read(&mut self, d: &mut [u8]) -> Result<usize> {
        const LB: [u16; 29] = [3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258];
        const LX: [u8; 29] = [0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0];
        const DB: [u16; 30] = [1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577];
        let mut n = 0;
        while n < d.len() {
            if self.read < self.w { d[n] = self.win[self.read & 32767]; self.read += 1; n += 1; continue }
            // Produce at most 16 KB before handing it out, so the window never overruns the reader.
            let limit = self.w + 16384;
            while self.w < limit && self.state != 3 {
                if self.dist > 0 { while self.left > 0 && self.w < limit { let b = self.win[(self.w - self.dist) & 32767]; self.put(b); self.left -= 1 } if self.left == 0 { self.dist = 0 } continue }
                match self.state {
                    0 => self.block()?,
                    1 => { if self.left == 0 { self.state = 0; continue } let b = self.take(8)? as u8; self.put(b); self.left -= 1 }
                    _ => {
                        let s = self.symbol(false)? as usize;
                        if s < 256 { self.put(s as u8); continue }
                        if s == 256 { self.state = 0; continue }
                        if s > 285 { return Err(bad("wrong zip length")); }
                        self.left = LB[s - 257] as usize + self.take(LX[s - 257] as u32)? as usize;
                        let k = self.symbol(true)? as usize;
                        if k > 29 { return Err(bad("wrong zip distance")); }
                        self.dist = DB[k] as usize + self.take((k as u32 / 2).saturating_sub(1))? as usize;
                        if self.dist > self.w { return Err(bad("zip distance too far back")); }
                    }
                }
            }
            if self.read == self.w { break }
        }
        Ok(n)
    }
}

/// Builds an archive in memory. Texture sheets are already compressed, so entries are stored as they are.
#[derive(Default)]
pub struct Writer { pub out: Vec<u8>, dir: Vec<u8>, count: u16, name: Option<String>, start: usize }
impl Writer {
    pub fn begin(&mut self, name: &str) {
        self.end();
        self.start = self.out.len();
        self.out.extend(b"PK\x03\x04\x14\0\0\x08\0\0\0\0\x21\0");
        self.out.extend([0; 12]);
        self.out.extend((name.len() as u16).to_le_bytes());
        self.out.extend([0, 0]);
        self.out.extend(name.as_bytes());
        self.name = Some(name.into());
    }
    pub fn end(&mut self) {
        let Some(name) = self.name.take() else { return };
        let data = self.start + 30 + name.len();
        let (c, n) = (crc(0, &self.out[data..]), (self.out.len() - data) as u32);
        for (o, v) in [(14, c), (18, n), (22, n)] { self.out[self.start + o..self.start + o + 4].copy_from_slice(&v.to_le_bytes()) }
        self.dir.extend(b"PK\x01\x02\x14\0");
        self.dir.extend(&self.out[self.start + 4..self.start + 30]);
        self.dir.extend([0; 10]);
        self.dir.extend((self.start as u32).to_le_bytes());
        self.dir.extend(name.as_bytes());
        self.count += 1;
    }
    pub fn finish(&mut self) -> Vec<u8> {
        self.end();
        let at = self.out.len() as u32;
        self.out.extend(&self.dir);
        self.out.extend(b"PK\x05\x06\0\0\0\0");
        self.out.extend(self.count.to_le_bytes()); self.out.extend(self.count.to_le_bytes());
        self.out.extend((self.dir.len() as u32).to_le_bytes()); self.out.extend(at.to_le_bytes()); self.out.extend([0, 0]);
        std::mem::take(&mut self.out)
    }
}
impl Write for Writer { fn write(&mut self, d: &[u8]) -> Result<usize> { self.out.extend(d); Ok(d.len()) } fn flush(&mut self) -> Result<()> { Ok(()) } }

#[cfg(test)]
mod tests {
    use super::*;
    /// Zip data after a program: readable before and after its addresses are corrected.
    #[test]
    fn appended_archive() {
        let mut w = Writer::default();
        for (n, d) in [("a.txt", &b"hello"[..]), ("b/c.bin", &[7; 70000])] { w.begin(n); w.write_all(d).unwrap(); }
        let z = w.finish();
        let p = std::env::temp_dir().join(format!("rct4-zip-{}.bin", std::process::id()));
        let mut all = vec![0x4d; 5000]; all.extend(&z);
        std::fs::write(&p, &all).unwrap();
        for round in 0..2 {
            let a = Archive::open(&p).unwrap();
            assert_eq!((a.start, a.entries.len()), (5000, 2), "round {round}");
            assert_eq!(a.bytes(a.find("a.txt").unwrap()).unwrap(), b"hello");
            assert_eq!(a.bytes(a.find("b/c.bin").unwrap()).unwrap(), [7; 70000]);
            Archive::relocate(&p).unwrap();
        }
        let d = std::fs::read(&p).unwrap();
        let e = d.windows(4).rposition(|w| w == b"PK\x05\x06").unwrap();
        let dir = u32::from_le_bytes(d[e + 16..e + 20].try_into().unwrap()) as usize;
        assert_eq!((&d[dir..dir + 4], &d[dir + 42..dir + 46]), (&b"PK\x01\x02"[..], &5000u32.to_le_bytes()[..]));
        std::fs::remove_file(p).unwrap();
    }
    /// A deflate stream made by zlib, with a dynamic table and long matches.
    #[test]
    fn inflate() {
        let raw: Vec<u8> = (0..60000u32).map(|i| b"roller coaster tycoon "[(i % 22) as usize] ^ (i / 997 % 3) as u8).collect();
        let packed = include_bytes!("../tests/deflate.bin");
        let mut o = Vec::new();
        Inflate::new(&packed[..]).read_to_end(&mut o).unwrap();
        assert_eq!(o, raw);
        assert!(Inflate::new(&packed[..packed.len() / 2]).read_to_end(&mut Vec::new()).is_err());
        assert_eq!(crc(0, b"123456789"), 0xcbf4_3926);
    }
}
