//! JSON values as Android's org.json keeps them: insertion order, lenient getters, escaped slashes.
use crate::{dex::V, jlib::{self, Data}};
use std::collections::HashMap;

/// A map that remembers insertion order. Used for JSON objects and Java maps with string-like keys.
#[derive(Default, Clone)]
pub struct Map { items: Vec<Option<(Box<str>, V, V)>>, index: HashMap<Box<str>, u32>, live: usize }
impl Map {
    fn slot(&self, k: &str) -> Option<usize> {
        if self.items.len() <= 12 { return self.items.iter().position(|e| matches!(e, Some(e) if &*e.0 == k)); }
        self.index.get(k).map(|i| *i as usize)
    }
    pub fn get(&self, k: &str) -> Option<&V> { self.slot(k).and_then(|i| self.items[i].as_ref()).map(|e| &e.2) }
    pub fn has(&self, k: &str) -> bool { self.slot(k).is_some() }
    pub fn len(&self) -> usize { self.live }
    pub fn put(&mut self, k: &str, key: V, v: V) -> V {
        if let Some(i) = self.slot(k) { return std::mem::replace(&mut self.items[i].as_mut().unwrap().2, v); }
        self.items.push(Some((k.into(), key, v)));
        self.live += 1;
        if self.items.len() == 13 { for (i, e) in self.items.iter().enumerate() { if let Some(e) = e { self.index.insert(e.0.clone(), i as u32); } } }
        else if self.items.len() > 13 { self.index.insert(k.into(), self.items.len() as u32 - 1); }
        jlib::null()
    }
    pub fn set(&mut self, k: &str, v: V) { self.put(k, jlib::null(), v); }
    pub fn remove(&mut self, k: &str) -> Option<V> {
        let i = self.slot(k)?;
        let e = self.items[i].take()?;
        self.index.remove(k);
        self.live -= 1;
        if self.items.len() > 12 && self.live * 2 < self.items.len() || self.items.len() <= 12 {
            self.items.retain(|e| e.is_some());
            self.index.clear();
            if self.items.len() > 12 { for (i, e) in self.items.iter().enumerate() { self.index.insert(e.as_ref().unwrap().0.clone(), i as u32); } }
        }
        Some(e.2)
    }
    pub fn iter(&self) -> impl Iterator<Item = (&str, &V, &V)> { self.items.iter().flatten().map(|e| (&*e.0, &e.1, &e.2)) }
}

struct Reader<'a> { s: &'a [u8], i: usize, depth: u32 }
type Parsed = Result<V, String>;
impl Reader<'_> {
    fn space(&mut self) { while self.i < self.s.len() && matches!(self.s[self.i], b' ' | b'\n' | b'\r' | b'\t') { self.i += 1 } }
    fn fail(&self, why: &str) -> String { format!("{why} at character {}", self.i) }
    fn string(&mut self) -> Result<String, String> {
        self.i += 1;
        let mut out: Vec<u8> = Vec::new();
        loop {
            let from = self.i;
            while self.i < self.s.len() && self.s[self.i] != b'"' && self.s[self.i] != b'\\' { self.i += 1 }
            out.extend(&self.s[from..self.i]);
            if self.i >= self.s.len() { return Err(self.fail("Unterminated string")); }
            if self.s[self.i] == b'"' { self.i += 1; break }
            let c = *self.s.get(self.i + 1).ok_or("Unterminated escape")?;
            self.i += 2;
            match c {
                b'n' => out.push(10), b't' => out.push(9), b'r' => out.push(13), b'b' => out.push(8), b'f' => out.push(12),
                b'u' => {
                    let hex = |s: &Self, at: usize| s.s.get(at..at + 4).and_then(|h| std::str::from_utf8(h).ok()).and_then(|h| u32::from_str_radix(h, 16).ok());
                    let mut v = hex(self, self.i).ok_or_else(|| self.fail("Invalid escape"))?;
                    self.i += 4;
                    if (0xd800..0xdc00).contains(&v) && self.s[self.i..].starts_with(b"\\u") {
                        if let Some(l) = hex(self, self.i + 2).filter(|l| (0xdc00..0xe000).contains(l)) { v = 0x10000 + ((v - 0xd800) << 10) + (l - 0xdc00); self.i += 6 }
                    }
                    out.extend(char::from_u32(v).unwrap_or('?').encode_utf8(&mut [0; 4]).as_bytes());
                }
                c => out.push(c),
            }
        }
        Ok(String::from_utf8(out).unwrap_or_else(|e| String::from_utf8_lossy(e.as_bytes()).into_owned()))
    }
    fn value(&mut self) -> Parsed {
        self.space();
        self.depth += 1;
        if self.depth > 200 { return Err(self.fail("Too deep")); }
        let v = match self.s.get(self.i) {
            None => return Err(self.fail("End of input")),
            Some(b'{') => {
                self.i += 1;
                let mut m = Map::default();
                self.space();
                if self.s.get(self.i) == Some(&b'}') { self.i += 1 } else { loop {
                    self.space();
                    if self.s.get(self.i) != Some(&b'"') { return Err(self.fail("Expected a name")); }
                    let k = self.string()?;
                    self.space();
                    if self.s.get(self.i) != Some(&b':') { return Err(self.fail("Expected ':' after a name")); }
                    self.i += 1;
                    let v = self.value()?;
                    m.set(&k, v);
                    self.space();
                    match self.s.get(self.i) { Some(b',') => self.i += 1, Some(b'}') => { self.i += 1; break } _ => return Err(self.fail("Unterminated object")) }
                } }
                jlib::json_object(m)
            }
            Some(b'[') => {
                self.i += 1;
                let mut a = Vec::new();
                self.space();
                if self.s.get(self.i) == Some(&b']') { self.i += 1 } else { loop {
                    a.push(self.value()?);
                    self.space();
                    match self.s.get(self.i) { Some(b',') => self.i += 1, Some(b']') => { self.i += 1; break } _ => return Err(self.fail("Unterminated array")) }
                } }
                jlib::json_array(a)
            }
            Some(b'"') => jlib::string(&self.string()?),
            _ => {
                let from = self.i;
                while self.i < self.s.len() && !matches!(self.s[self.i], b',' | b'}' | b']' | b':' | b' ' | b'\n' | b'\r' | b'\t') { self.i += 1 }
                let t = std::str::from_utf8(&self.s[from..self.i]).unwrap_or("");
                match t {
                    "" => return Err(self.fail("Expected a value")),
                    "null" => jlib::json_null(), "true" => jlib::boxed(Data::Bool(true)), "false" => jlib::boxed(Data::Bool(false)),
                    _ => if let Ok(v) = t.parse::<i64>() { if v as i32 as i64 == v { jlib::boxed(Data::Int(v as i32)) } else { jlib::boxed(Data::Long(v)) } }
                        else if let Ok(v) = t.parse::<f64>() { jlib::boxed(Data::Double(v)) } else { jlib::string(t) }
                }
            }
        };
        self.depth -= 1;
        Ok(v)
    }
}
pub fn parse(s: &str) -> Parsed { Reader { s: s.as_bytes(), i: 0, depth: 0 }.value() }

pub fn quote(s: &str, o: &mut String) {
    o.push('"');
    for c in s.chars() {
        match c { '"' | '\\' | '/' => { o.push('\\'); o.push(c) } '\t' => o.push_str("\\t"), '\u{8}' => o.push_str("\\b"), '\n' => o.push_str("\\n"), '\r' => o.push_str("\\r"), '\u{c}' => o.push_str("\\f"), c if c < ' ' => o.push_str(&format!("\\u{:04x}", c as u32)), c => o.push(c) }
    }
    o.push('"')
}
pub fn write(v: &V, o: &mut String) {
    let V::O(p) = v else { o.push_str("null"); return };
    match p.data() {
        Data::Json(m) => { o.push('{'); for (i, (k, _, v)) in m.iter().enumerate() { if i > 0 { o.push(',') } quote(k, o); o.push(':'); write(v, o) } o.push('}') }
        Data::JsonArray(a) => { o.push('['); for (i, v) in a.iter().enumerate() { if i > 0 { o.push(',') } write(v, o) } o.push(']') }
        Data::JsonNull => o.push_str("null"),
        Data::Double(d) if *d == (*d as i64) as f64 => o.push_str(&(*d as i64).to_string()),
        Data::Int(_) | Data::Long(_) | Data::Bool(_) | Data::Double(_) => o.push_str(&jlib::text(v)),
        _ => quote(&jlib::text(v), o),
    }
}
