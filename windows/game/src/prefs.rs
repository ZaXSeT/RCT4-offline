//! The game's settings store, in the same XML format Android uses, so a save folder can move between both.
use std::collections::BTreeMap;
use std::path::PathBuf;
use std::sync::Mutex;

#[derive(Clone, Debug, PartialEq)]
pub enum Pref { Str(String), Int(i32), Long(i64), Float(f32), Bool(bool) }
static ALL: Mutex<BTreeMap<String, Pref>> = Mutex::new(BTreeMap::new());
fn file() -> PathBuf { crate::files::HOME.get().unwrap().join("shared_prefs").join("rct.xml") }

fn escape(s: &str) -> String { let mut o = String::with_capacity(s.len() + 16); for c in s.chars() { match c { '&' => o += "&amp;", '<' => o += "&lt;", '>' => o += "&gt;", '"' => o += "&quot;", c if (c as u32) < 32 => o += &format!("&#{};", c as u32), c => o.push(c) } } o }
fn unescape(s: &str) -> String {
    let (mut o, mut r) = (String::with_capacity(s.len()), s);
    while let Some(i) = r.find('&') {
        o += &r[..i];
        let Some(e) = r[i..].find(';') else { break };
        let n = &r[i + 1..i + e];
        match n { "amp" => o.push('&'), "lt" => o.push('<'), "gt" => o.push('>'), "quot" => o.push('"'), "apos" => o.push('\''), _ => if let Some(c) = n.strip_prefix("#x").and_then(|h| u32::from_str_radix(h, 16).ok()).or(n.strip_prefix('#').and_then(|d| d.parse().ok())).and_then(char::from_u32) { o.push(c) } }
        r = &r[i + e + 1..];
    }
    o + r
}
pub fn load() {
    let Ok(t) = std::fs::read_to_string(file()) else { return };
    let mut m = ALL.lock().unwrap();
    let mut r = &t[..];
    while let Some(i) = r.find('<') {
        r = &r[i + 1..];
        let Some(e) = r.find('>') else { break };
        let tag = &r[..e];
        let attr = |k: &str| tag.find(&format!("{k}=\"")).and_then(|i| { let v = &tag[i + k.len() + 2..]; v.find('"').map(|e| unescape(&v[..e])) });
        let kind = tag.split([' ', '/']).next().unwrap_or("");
        r = &r[e + 1..];
        let Some(name) = attr("name") else { continue };
        let v = attr("value").unwrap_or_default();
        let p = match kind {
            "string" => if tag.ends_with('/') { Some(Pref::Str(String::new())) } else { r.find("</string>").map(|e| { let s = unescape(&r[..e]); r = &r[e..]; Pref::Str(s) }) },
            "int" => v.parse().ok().map(Pref::Int), "long" => v.parse().ok().map(Pref::Long), "float" => v.parse().ok().map(Pref::Float), "boolean" => Some(Pref::Bool(v == "true")), _ => None,
        };
        if let Some(p) = p { m.insert(name, p); }
    }
}
pub fn get(k: &str) -> Option<Pref> { ALL.lock().unwrap().get(k).cloned() }
pub fn has(k: &str) -> bool { ALL.lock().unwrap().contains_key(k) }
/// Apply changes and write the file. None removes an entry.
pub fn commit(changes: &mut Vec<(String, Option<Pref>)>, clear: bool) -> bool {
    let mut m = ALL.lock().unwrap();
    let mut dirty = clear && !m.is_empty();
    if clear { m.clear() }
    for (k, v) in changes.drain(..) {
        match v { Some(v) => { if m.get(&k) != Some(&v) { dirty = true; m.insert(k, v); } } None => dirty |= m.remove(&k).is_some() }
    }
    if !dirty { return true; }
    let mut o = String::from("<?xml version='1.0' encoding='utf-8' standalone='yes' ?>\n<map>\n");
    for (k, v) in m.iter() {
        let k = escape(k);
        o += &match v {
            Pref::Str(s) => format!("    <string name=\"{k}\">{}</string>\n", escape(s)), Pref::Int(v) => format!("    <int name=\"{k}\" value=\"{v}\" />\n"),
            Pref::Long(v) => format!("    <long name=\"{k}\" value=\"{v}\" />\n"), Pref::Float(v) => format!("    <float name=\"{k}\" value=\"{v:?}\" />\n"), Pref::Bool(v) => format!("    <boolean name=\"{k}\" value=\"{v}\" />\n"),
        }
    }
    o += "</map>\n";
    let f = file();
    let _ = std::fs::create_dir_all(f.parent().unwrap());
    let t = f.with_extension("new");
    let r = std::fs::write(&t, o).and_then(|_| std::fs::rename(&t, &f));
    if let Err(e) = &r { crate::log!("settings could not be saved: {e}") }
    r.is_ok()
}
