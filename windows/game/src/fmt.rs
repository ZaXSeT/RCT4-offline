//! printf and scanf as the game's C code expects them.
use crate::{abi::Va, mem};

fn sci(v: f64, p: usize, upper: bool, alt: bool) -> String {
    let s = format!("{v:.p$e}");
    let (m, e) = s.split_once('e').unwrap();
    let e: i32 = e.parse().unwrap();
    format!("{m}{}{}{}{:02}", if alt && p == 0 { "." } else { "" }, if upper { 'E' } else { 'e' }, if e < 0 { '-' } else { '+' }, e.abs())
}
pub fn float(v: f64, conv: u8, p: Option<usize>, alt: bool) -> String {
    let upper = conv.is_ascii_uppercase();
    if !v.is_finite() { let s = if v.is_nan() { "nan" } else if v < 0.0 { "-inf" } else { "inf" }; return if upper { s.to_uppercase() } else { s.into() }; }
    match conv | 32 {
        b'f' => format!("{v:.*}", p.unwrap_or(6)),
        b'e' => sci(v, p.unwrap_or(6), upper, alt),
        _ => {
            let p = p.unwrap_or(6).max(1);
            if v == 0.0 { return if v.is_sign_negative() { "-0".into() } else { "0".into() }; }
            let e: i32 = format!("{v:.*e}", p - 1).split_once('e').unwrap().1.parse().unwrap();
            let trim = |s: String| if alt || !s.contains('.') { s } else { s.trim_end_matches('0').trim_end_matches('.').to_string() };
            if e < -4 || e >= p as i32 {
                let s = sci(v, p - 1, upper, false);
                let k = s.find(['e', 'E']).unwrap();
                format!("{}{}", trim(s[..k].into()), &s[k..])
            } else { trim(format!("{v:.*}", (p as i32 - 1 - e).max(0) as usize)) }
        }
    }
}

pub fn printf(f: &[u8], va: &mut Va) -> Vec<u8> {
    let (mut out, mut i) = (Vec::with_capacity(f.len() + 32), 0);
    while i < f.len() {
        if f[i] != b'%' { out.push(f[i]); i += 1; continue }
        i += 1;
        let (mut left, mut plus, mut space, mut alt, mut zero) = (false, false, false, false, false);
        while i < f.len() { match f[i] { b'-' => left = true, b'+' => plus = true, b' ' => space = true, b'#' => alt = true, b'0' => zero = true, _ => break } i += 1 }
        let num = |i: &mut usize, va: &mut Va| if *i < f.len() && f[*i] == b'*' { *i += 1; va.u() as i32 } else {
            let mut n = 0; while *i < f.len() && f[*i].is_ascii_digit() { n = n * 10 + (f[*i] - 48) as i32; *i += 1 } n };
        let mut width = num(&mut i, va);
        if width < 0 { left = true; width = -width }
        let mut prec = None;
        if i < f.len() && f[i] == b'.' { i += 1; let p = num(&mut i, va); if p >= 0 { prec = Some(p as usize) } }
        let mut long = 0;
        while i < f.len() { match f[i] { b'l' => long += 1, b'h' => long -= 1, b'q' | b'j' | b'L' => long = 2, b'z' | b't' => {} _ => break } i += 1 }
        if i >= f.len() { break }
        let conv = f[i]; i += 1;
        let mut sign = String::new();
        let body: Vec<u8> = match conv {
            b'%' => { out.push(b'%'); continue }
            b'c' => { zero = false; vec![va.u() as u8] }
            b's' => {
                zero = false;
                let p = va.u();
                if p == 0 { b"(null)".to_vec() } else {
                    let mut n = 0; let max = prec.unwrap_or(usize::MAX);
                    while (n as usize) < max && mem::r8(p + n) != 0 { n += 1 }
                    mem::slice(p, n).to_vec()
                }
            }
            b'd' | b'i' => {
                let v = if long >= 2 { va.l() as i64 } else { let v = va.u() as i32; match long { -1 => v as i16 as i64, -2 => v as i8 as i64, _ => v as i64 } };
                if v < 0 { sign.push('-') } else if plus { sign.push('+') } else if space { sign.push(' ') }
                let mut s = v.unsigned_abs().to_string();
                if let Some(p) = prec { zero = false; if p == 0 && v == 0 { s.clear() } while s.len() < p { s.insert(0, '0') } }
                s.into_bytes()
            }
            b'u' | b'x' | b'X' | b'o' | b'p' => {
                let v = if long >= 2 && conv != b'p' { va.l() } else { let v = va.u(); match long { -1 => v as u16 as u64, -2 => v as u8 as u64, _ => v as u64 } };
                let mut s = match conv { b'u' => v.to_string(), b'X' => format!("{v:X}"), b'o' => format!("{v:o}"), _ => format!("{v:x}") };
                if let Some(p) = prec { zero = false; if p == 0 && v == 0 { s.clear() } while s.len() < p { s.insert(0, '0') } }
                if conv == b'p' || alt && v != 0 && conv | 32 == b'x' { sign.push_str(if conv == b'X' { "0X" } else { "0x" }) }
                s.into_bytes()
            }
            b'f' | b'F' | b'e' | b'E' | b'g' | b'G' => {
                let v = f64::from_bits(va.l());
                let mut s = float(v, conv, prec, alt);
                if s.starts_with('-') { s.remove(0); sign.push('-') } else if plus { sign.push('+') } else if space { sign.push(' ') }
                if !v.is_finite() { zero = false }
                s.into_bytes()
            }
            b'n' => { let p = va.u(); mem::w32(p, out.len() as u32); continue }
            _ => { crate::log!("printf conversion {}", conv as char); vec![conv] }
        };
        let pad = (width as usize).saturating_sub(body.len() + sign.len());
        if !left && !zero { out.resize(out.len() + pad, b' ') }
        out.extend(sign.as_bytes());
        if !left && zero { out.resize(out.len() + pad, b'0') }
        out.extend(body);
        if left { out.resize(out.len() + pad, b' ') }
    }
    out
}

/// Parse the longest number at the start of s. Returns the value and its length.
pub fn strtod(s: &[u8]) -> (f64, usize) {
    let ws = s.iter().take_while(|b| b.is_ascii_whitespace()).count();
    let t = &s[ws..];
    let mut i = 0;
    if i < t.len() && (t[i] == b'-' || t[i] == b'+') { i += 1 }
    let word = t[i..].iter().take(8).map(|b| b.to_ascii_lowercase()).collect::<Vec<_>>();
    for (w, v) in [(&b"infinity"[..], f64::INFINITY), (b"inf", f64::INFINITY), (b"nan", f64::NAN)] {
        if word.starts_with(w) { return (if t[0] == b'-' { -v } else { v }, ws + i + w.len()); }
    }
    let first = i;
    while i < t.len() && t[i].is_ascii_digit() { i += 1 }
    let mut digits = i - first;
    if i < t.len() && t[i] == b'.' { let k = i + 1; i = k; while i < t.len() && t[i].is_ascii_digit() { i += 1 } digits += i - k }
    if digits == 0 { return (0.0, 0); }
    if i < t.len() && t[i] | 32 == b'e' {
        let mut k = i + 1;
        if k < t.len() && (t[k] == b'-' || t[k] == b'+') { k += 1 }
        if k < t.len() && t[k].is_ascii_digit() { while k < t.len() && t[k].is_ascii_digit() { k += 1 } i = k }
    }
    (std::str::from_utf8(&t[..i]).unwrap().parse().unwrap_or(0.0), ws + i)
}
pub fn strtol(s: &[u8], base: u32) -> (i128, usize) {
    let mut i = s.iter().take_while(|b| b.is_ascii_whitespace()).count();
    let neg = i < s.len() && s[i] == b'-';
    if i < s.len() && (s[i] == b'-' || s[i] == b'+') { i += 1 }
    let mut base = base;
    let hex = i + 2 < s.len() && s[i] == b'0' && s[i + 1] | 32 == b'x' && s[i + 2].is_ascii_hexdigit();
    if hex && (base == 0 || base == 16) { i += 2; base = 16 } else if base == 0 { base = if i < s.len() && s[i] == b'0' { 8 } else { 10 } }
    let start = i;
    let mut v: i128 = 0;
    while i < s.len() { match (s[i] as char).to_digit(base) { Some(d) => { if v < 1 << 80 { v = v * base as i128 + d as i128 } i += 1 } None => break } }
    if i == start { return (0, 0); }
    (if neg { -v } else { v }, i)
}

pub fn scanf(s: &[u8], f: &[u8], va: &mut Va) -> i32 {
    let (mut p, mut i, mut done) = (0, 0, 0);
    let space = |p: &mut usize| while *p < s.len() && s[*p].is_ascii_whitespace() { *p += 1 };
    while i < f.len() {
        if f[i].is_ascii_whitespace() { space(&mut p); i += 1; continue }
        if f[i] != b'%' { if p >= s.len() || s[p] != f[i] { return if done == 0 && p >= s.len() { -1 } else { done } } p += 1; i += 1; continue }
        i += 1;
        let skip = i < f.len() && f[i] == b'*';
        if skip { i += 1 }
        let mut width = 0;
        while i < f.len() && f[i].is_ascii_digit() { width = width * 10 + (f[i] - 48) as usize; i += 1 }
        let mut long = 0;
        while i < f.len() { match f[i] { b'l' => long += 1, b'h' => long -= 1, b'q' | b'j' | b'L' => long = 2, b'z' | b't' => {} _ => break } i += 1 }
        if i >= f.len() { break }
        let conv = f[i]; i += 1;
        if conv == b'n' { if !skip { mem::w32(va.u(), p as u32) } continue }
        if !matches!(conv, b'c' | b'[' | b'%') { space(&mut p) }
        if conv == b'%' { if p < s.len() && s[p] == b'%' { p += 1; continue } return done }
        if p >= s.len() { return if done == 0 { -1 } else { done }; }
        let end = if width > 0 { (p + width).min(s.len()) } else { s.len() };
        match conv {
            b'd' | b'i' | b'u' | b'x' | b'X' | b'o' | b'p' => {
                let (v, n) = strtol(&s[p..end], match conv { b'i' => 0, b'o' => 8, b'd' | b'u' => 10, _ => 16 });
                if n == 0 { return done; }
                p += n;
                if !skip { let q = va.u(); match long { 2.. => mem::w64(q, v as u64), -1 => mem::w16(q, v as u16), -2 => mem::w8(q, v as u8), _ => mem::w32(q, v as u32) } done += 1 }
            }
            b'f' | b'g' | b'e' | b'F' | b'G' | b'E' => {
                let (v, n) = strtod(&s[p..end]);
                if n == 0 { return done; }
                p += n;
                if !skip { let q = va.u(); if long > 0 { mem::w64(q, v.to_bits()) } else { mem::w32(q, (v as f32).to_bits()) } done += 1 }
            }
            b's' | b'c' | b'[' => {
                let start = p;
                match conv {
                    b's' => while p < end && !s[p].is_ascii_whitespace() { p += 1 },
                    b'c' => p = (p + width.max(1)).min(s.len()),
                    _ => {
                        let not = f.get(i) == Some(&b'^');
                        if not { i += 1 }
                        let from = i;
                        if f.get(i) == Some(&b']') { i += 1 }
                        while i < f.len() && f[i] != b']' { i += 1 }
                        let set = &f[from..i.min(f.len())]; i += 1;
                        let has = |c: u8| { let mut k = 0; while k < set.len() { if k + 2 < set.len() && set[k + 1] == b'-' { if (set[k]..=set[k + 2]).contains(&c) { return true } k += 3 } else { if set[k] == c { return true } k += 1 } } false };
                        while p < end && has(s[p]) != not { p += 1 }
                        if p == start { return done; }
                    }
                }
                if !skip { let q = va.u(); mem::put(q, &s[start..p]); if conv != b'c' { mem::w8(q + (p - start) as u32, 0) } done += 1 }
            }
            _ => return done,
        }
    }
    done
}
