//! Text labels. Reads the game's TrueType fonts and draws alpha masks with the layout rules of the Android version.
use crate::files;
use std::collections::HashMap;
use std::sync::{Arc, Mutex};

pub struct Font { d: Vec<u8>, glyf: usize, loca: usize, long: bool, cmap: usize, hmtx: usize, wide: usize, em: f32, ascent: f32, descent: f32, glyphs: usize }
impl Font {
    fn u16(&self, o: usize) -> usize { self.d.get(o..o + 2).map(|b| u16::from_be_bytes([b[0], b[1]]) as usize).unwrap_or(0) }
    fn i16(&self, o: usize) -> f32 { self.u16(o) as u16 as i16 as f32 }
    fn u32(&self, o: usize) -> usize { self.u16(o) << 16 | self.u16(o + 2) }
    fn new(d: Vec<u8>) -> Option<Font> {
        let mut f = Font { d, glyf: 0, loca: 0, long: false, cmap: 0, hmtx: 0, wide: 0, em: 1000.0, ascent: 0.0, descent: 0.0, glyphs: 0 };
        let t: HashMap<Vec<u8>, usize> = (0..f.u16(4)).filter_map(|i| Some((f.d.get(12 + i * 16..16 + i * 16)?.to_vec(), f.u32(20 + i * 16)))).collect();
        let at = |n: &[u8]| t.get(n).copied();
        let (head, hhea) = (at(b"head")?, at(b"hhea")?);
        (f.glyf, f.loca, f.hmtx) = (at(b"glyf")?, at(b"loca")?, at(b"hmtx")?);
        f.glyphs = f.u16(at(b"maxp")? + 4);
        f.em = f.i16(head + 18); f.long = f.u16(head + 50) == 1;
        f.ascent = f.i16(hhea + 4); f.descent = -f.i16(hhea + 6); f.wide = f.u16(hhea + 34);
        let c = at(b"cmap")?;
        f.cmap = (0..f.u16(c + 2)).map(|i| c + f.u32(c + 8 + i * 8)).find(|&s| f.u16(s) == 4)?;
        Some(f)
    }
    fn glyph(&self, c: char) -> usize {
        let (c, s) = (c as usize, self.cmap);
        if c > 0xffff { return 0; }
        let n = self.u16(s + 6) / 2;
        for i in 0..n {
            let end = self.u16(s + 14 + i * 2);
            if c > end { continue }
            let start = self.u16(s + 16 + n * 2 + i * 2);
            if c < start { return 0; }
            let (delta, r) = (self.u16(s + 16 + n * 4 + i * 2), s + 16 + n * 6 + i * 2);
            let off = self.u16(r);
            let g = if off == 0 { c } else { let g = self.u16(r + off + (c - start) * 2); if g == 0 { return 0; } g };
            return (g + delta) & 0xffff;
        }
        0
    }
    fn advance(&self, g: usize) -> f32 { self.i16(self.hmtx + g.min(self.wide.max(1) - 1) * 4) }
    fn outline(&self, g: usize, m: [f32; 6], out: &mut Vec<[f32; 4]>, depth: u32) {
        if g >= self.glyphs || depth > 5 { return; }
        let l = |i: usize| if self.long { self.u32(self.loca + i * 4) } else { self.u16(self.loca + i * 2) * 2 };
        let (a, b) = (l(g), l(g + 1));
        if b <= a { return; }
        let p = self.glyf + a;
        let n = self.i16(p) as i32;
        if n < 0 {
            let mut q = p + 10;
            loop {
                let (flags, child) = (self.u16(q), self.u16(q + 2));
                q += 4;
                let (dx, dy);
                if flags & 1 != 0 { dx = self.i16(q); dy = self.i16(q + 2); q += 4 } else { dx = self.d[q] as i8 as f32; dy = self.d[q + 1] as i8 as f32; q += 2 }
                let f = |o: usize| self.i16(o) / 16384.0;
                let mut c = [1.0, 0.0, 0.0, 1.0];
                if flags & 8 != 0 { c[0] = f(q); c[3] = c[0]; q += 2 } else if flags & 0x40 != 0 { c[0] = f(q); c[3] = f(q + 2); q += 4 } else if flags & 0x80 != 0 { c = [f(q), f(q + 2), f(q + 4), f(q + 6)]; q += 8 }
                let k = [m[0] * c[0] + m[2] * c[1], m[1] * c[0] + m[3] * c[1], m[0] * c[2] + m[2] * c[3], m[1] * c[2] + m[3] * c[3], m[0] * dx + m[2] * dy + m[4], m[1] * dx + m[3] * dy + m[5]];
                self.outline(child, k, out, depth + 1);
                if flags & 0x20 == 0 { return; }
            }
        }
        let n = n as usize;
        let ends: Vec<usize> = (0..n).map(|i| self.u16(p + 10 + i * 2)).collect();
        let total = ends.last().map(|e| e + 1).unwrap_or(0);
        let mut q = p + 10 + n * 2;
        q += 2 + self.u16(q);
        let mut flags = Vec::with_capacity(total);
        while flags.len() < total { let Some(&f) = self.d.get(q) else { return }; q += 1; flags.push(f); if f & 8 != 0 { for _ in 0..self.d[q] { flags.push(f) } q += 1 } }
        let mut axis = |short: u8, same: u8| { let mut v = 0.0; (0..total).map(|i| { let f = flags[i]; if f & short != 0 { let d = self.d[q] as f32; q += 1; v += if f & same != 0 { d } else { -d } } else if f & same == 0 { v += self.i16(q); q += 2 } v }).collect::<Vec<f32>>() };
        let (xs, ys) = (axis(2, 16), axis(4, 32));
        let pt = |i: usize| (m[0] * xs[i] + m[2] * ys[i] + m[4], m[1] * xs[i] + m[3] * ys[i] + m[5]);
        let mut from = 0;
        for e in ends {
            if e < from { return; }
            let k = e - from + 1;
            let on = |i: usize| flags[from + i % k] & 1 != 0;
            let at = |i: usize| pt(from + i % k);
            let mid = |a: (f32, f32), b: (f32, f32)| ((a.0 + b.0) / 2.0, (a.1 + b.1) / 2.0);
            let s = (0..k).find(|&i| on(i));
            let first = match s { Some(i) => at(i), None => mid(at(0), at(1)) };
            let s = s.unwrap_or(0);
            let (mut cur, mut ctrl) = (first, None);
            let mut line = |a: (f32, f32), b: (f32, f32)| out.push([a.0, a.1, b.0, b.1]);
            let mut curve = |a: (f32, f32), c: (f32, f32), b: (f32, f32)| { let n = (((a.0 - 2.0 * c.0 + b.0).abs() + (a.1 - 2.0 * c.1 + b.1).abs()).sqrt() * 1.5).ceil().clamp(1.0, 16.0) as i32; let mut p = a; for i in 1..=n { let t = i as f32 / n as f32; let u = 1.0 - t; let q = (u * u * a.0 + 2.0 * u * t * c.0 + t * t * b.0, u * u * a.1 + 2.0 * u * t * c.1 + t * t * b.1); line(p, q); p = q } };
            for i in s + 1..=s + k {
                let p = if i == s + k { first } else { at(i) };
                if i == s + k || on(i) { match ctrl.take() { Some(c) => curve(cur, c, p), None => curve(cur, mid(cur, p), p) } cur = p }
                else { if let Some(c) = ctrl { let h = mid(c, p); curve(cur, c, h); cur = h } ctrl = Some(p) }
            }
            from = e + 1;
        }
    }
}
/// Signed-area accumulation: exact coverage without supersampling.
struct Canvas { w: usize, h: usize, a: Vec<f32> }
impl Canvas {
    fn line(&mut self, l: [f32; 4]) {
        let [x0, y0, x1, y1] = l;
        if y0 == y1 { return; }
        let (dir, x0, y0, x1, y1) = if y0 < y1 { (1.0, x0, y0, x1, y1) } else { (-1.0, x1, y1, x0, y0) };
        let slope = (x1 - x0) / (y1 - y0);
        let mut x = if y0 < 0.0 { x0 - y0 * slope } else { x0 };
        for y in y0.max(0.0) as usize..self.h.min(y1.max(0.0).ceil() as usize) {
            let row = y * (self.w + 2);
            let dy = (y as f32 + 1.0).min(y1) - (y as f32).max(y0);
            let next = x + slope * dy;
            let d = dy * dir;
            let lim = self.w as f32;
            let (a, b) = if x < next { (x, next) } else { (next, x) };
            let (a, b) = (a.clamp(0.0, lim), b.clamp(0.0, lim));
            let (ia, ib) = (a.floor(), b.ceil());
            if ib <= ia + 1.0 {
                let m = (a + b) * 0.5 - ia;
                self.a[row + ia as usize] += d - d * m; self.a[row + ia as usize + 1] += d * m;
            } else {
                let s = 1.0 / (b - a);
                let f = a - ia;
                let a0 = 0.5 * s * (1.0 - f) * (1.0 - f);
                let g = b - ib + 1.0;
                let am = 0.5 * s * g * g;
                let i = row + ia as usize;
                let n = (ib - ia) as usize;
                self.a[i] += d * a0;
                if n == 2 { self.a[i + 1] += d * (1.0 - a0 - am) } else {
                    let a1 = s * (1.5 - f);
                    self.a[i + 1] += d * (a1 - a0);
                    for k in 2..n - 1 { self.a[i + k] += d * s }
                    let a2 = a1 + (n as f32 - 3.0) * s;
                    self.a[i + n - 1] += d * (1.0 - a2 - am);
                }
                self.a[i + n] += d * am;
            }
            x = next;
        }
    }
    fn finish(&self) -> Vec<u8> {
        let mut o = Vec::with_capacity(self.w * self.h);
        for y in 0..self.h { let mut s = 0.0; for v in &self.a[y * (self.w + 2)..y * (self.w + 2) + self.w] { s += v; o.push((s.abs().min(1.0) * 255.0 + 0.5) as u8) } }
        o
    }
}

fn load(p: &str) -> Arc<Font> {
    static C: Mutex<Option<HashMap<String, Arc<Font>>>> = Mutex::new(None);
    let mut c = C.lock().unwrap();
    let c = c.get_or_insert_with(HashMap::new);
    if let Some(f) = c.get(p) { return f.clone(); }
    let (dir, name) = p.rsplit_once('/').unwrap_or(("", p));
    let name = name.to_lowercase().replace('-', "_").replace(".otf", ".ttf");
    let read = |p: String| files::path(&p).and_then(|p| std::fs::read(p).ok()).and_then(Font::new);
    let f = Arc::new(read(format!("{}/{dir}/{name}", crate::FILES)).or_else(|| read(format!("{dir}/{name}"))).or_else(|| { crate::log::once(&format!("font not found: {p}")); read(format!("{}/Bundle/Tycoon/Fonts/proximanova_regular.ttf", crate::FILES)) }).expect("no fonts"));
    c.insert(p.into(), f.clone());
    f
}
pub struct Label { pub w: i32, pub h: i32, pub descender: i32, pub mask: Option<Vec<u8>> }

/// bound: 0 none, 1 shrink to fit, 2 wrap, 3 ellipsis. align: 0 left, 1 center, 2 right.
pub fn label(font: &str, mut size: i32, bound: i32, align: i32, limit: i32, text: &str, draw: bool) -> Label {
    let f = load(font);
    let width = |s: &str, k: f32| s.chars().filter(|c| *c >= ' ').map(|c| f.advance(f.glyph(c)) * k).sum::<f32>();
    let scale = |size: i32| size as f32 / f.em;
    let mut k = scale(size);
    let mut lines: Vec<String> = vec![text.into()];
    if bound == 2 && limit > 0 {
        lines.clear();
        for para in text.split('\n') {
            let mut line = String::new();
            for word in para.split_inclusive([' ', '-']) {
                if !line.is_empty() && width((line.clone() + word).trim_end(), k) > limit as f32 { lines.push(std::mem::take(&mut line)) }
                if line.is_empty() && width(word.trim_end(), k) > limit as f32 { for c in word.chars() { if !line.is_empty() && width(&line, k) + width(&c.to_string(), k) > limit as f32 { lines.push(std::mem::take(&mut line)) } line.push(c) } } else { line += word }
            }
            lines.push(line);
        }
    } else if bound == 3 && limit > 0 && width(text, k) > limit as f32 {
        let room = limit as f32 - width("\u{2026}", k);
        let mut s = String::new();
        for c in text.chars() { s.push(c); if width(&s, k) > room { s.pop(); break } }
        lines = vec![if room < 0.0 { String::new() } else { s + "\u{2026}" }];
    }
    let measure = |k: f32| lines.iter().map(|l| width(l.trim_end_matches(if bound == 2 { ' ' } else { '\n' }), k).ceil() as i32).max().unwrap_or(0);
    let mut w = measure(k);
    if bound == 1 { while size > 1 && w > limit { size -= 1; k = scale(size); w = measure(k) } }
    let (up, down) = (f.ascent * k, f.descent * k);
    let wrapped = bound == 2 && limit > 0;
    let step = up.round() + down.round();
    let h = if wrapped { (step * lines.len() as f32 + down).ceil() } else { (up + down + down).ceil() } as i32;
    let mut out = Label { w, h, descender: (-down) as i32, mask: None };
    if !draw || w <= 0 || h <= 0 { if draw { out.mask = Some(Vec::new()) } return out; }
    let mut c = Canvas { w: w as usize, h: h as usize, a: vec![0.0; (w as usize + 2) * h as usize] };
    let mut segments = Vec::new();
    for (i, l) in lines.iter().enumerate() {
        let l = if wrapped { l.trim_end_matches(' ') } else { l };
        let y = if wrapped { down + up.round() + step * i as f32 } else { up + down };
        let lw = width(l, k);
        let mut x = match (wrapped, align) { (true, 1) => (limit as f32 - lw) / 2.0 - (limit / 2) as f32 + (w / 2) as f32, (true, 2) => w as f32 - lw, _ => 0.0 };
        for ch in l.chars().filter(|c| *c >= ' ') {
            let g = f.glyph(ch);
            if g != 0 || ch == ' ' { f.outline(g, [k, 0.0, 0.0, -k, x, y], &mut segments, 0) }
            x += f.advance(g) * k;
        }
    }
    for s in segments { c.line(s) }
    out.mask = Some(c.finish());
    out
}
