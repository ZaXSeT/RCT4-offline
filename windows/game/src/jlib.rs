//! The Java and Android classes that the park server needs.
use crate::{dex::{self, Args, Native, Res, NULL, V}, files, json, prefs::{self, Pref}, regex::{Caps, Regex}, zip};
use std::collections::{HashMap, VecDeque};
use std::io::{Read, Write};
use std::sync::{Arc, Condvar, Mutex, OnceLock};

pub enum Out { File(std::fs::File), Mem(Vec<u8>), Zip(zip::Writer, V), Socket(Arc<Connection>) }
#[derive(Clone)]
pub struct ZipItem { name: String, size: i64, crc: u32 }
pub struct Match { re: Arc<Regex>, text: Vec<char>, region: (usize, usize), next: usize, caps: Option<Caps> }
pub enum Data {
    Nothing, Fields(Vec<(&'static str, V)>), Class(&'static str),
    Str(Box<str>), Text(String), Int(i32), Long(i64), Double(f64), Bool(bool),
    Bytes(Vec<u8>), Nums(Vec<u64>), Objects(Vec<V>),
    Json(json::Map), JsonArray(Vec<V>), JsonNull,
    List(VecDeque<V>), Map(json::Map), Set(json::Map), Iter(VecDeque<V>), Entry(V, V),
    File(String), In(Box<dyn Read + Send>), Wrap(V), Lines(Vec<u8>, usize), Out(Out),
    Archive(Option<zip::Archive>), Item(ZipItem), Regex(Arc<Regex>), Match(Box<Match>), Crc(u32),
    Editor(Vec<(String, Option<Pref>)>), Thrown(Option<String>), Thread(V), Socket(Arc<Connection>),
}
use Data::*;

/// One request to the park server and its reply.
pub struct Connection { request: Mutex<Vec<u8>>, reply: Mutex<(Vec<u8>, bool)>, done: Condvar }
static QUEUE: Mutex<VecDeque<Arc<Connection>>> = Mutex::new(VecDeque::new());
static ARRIVED: Condvar = Condvar::new();
pub fn request(r: Vec<u8>) -> Vec<u8> {
    let c = Arc::new(Connection { request: Mutex::new(r), reply: Mutex::new((Vec::new(), false)), done: Condvar::new() });
    QUEUE.lock().unwrap().push_back(c.clone());
    ARRIVED.notify_one();
    let mut g = c.reply.lock().unwrap();
    while !g.1 { g = c.done.wait(g).unwrap() }
    std::mem::take(&mut g.0)
}

pub fn null() -> V { NULL }
pub fn string(s: &str) -> V { dex::object("Ljava/lang/String;", Str(s.into())) }
pub fn boxed(d: Data) -> V { let c = match d { Int(_) => "Ljava/lang/Integer;", Long(_) => "Ljava/lang/Long;", Double(_) => "Ljava/lang/Double;", _ => "Ljava/lang/Boolean;" }; dex::object(c, d) }
pub fn json_object(m: json::Map) -> V { dex::object("Lorg/json/JSONObject;", Json(m)) }
pub fn json_array(a: Vec<V>) -> V { dex::object("Lorg/json/JSONArray;", JsonArray(a)) }
pub fn json_null() -> V { static N: OnceLock<V> = OnceLock::new(); N.get_or_init(|| dex::object("Lorg/json/JSONObject$1;", JsonNull)).clone() }
fn bytes(b: Vec<u8>) -> V { dex::object("[B", Bytes(b)) }
fn list(v: impl IntoIterator<Item = V>) -> V { dex::object("Ljava/util/ArrayList;", List(v.into_iter().collect())) }
fn iter(v: impl IntoIterator<Item = V>) -> V { dex::object("Ljava/util/Iterator;", Iter(v.into_iter().collect())) }
fn strings(v: impl IntoIterator<Item = String>) -> V { dex::object("[Ljava/lang/String;", Objects(v.into_iter().map(|s| string(&s)).collect())) }
fn file(p: String) -> V { dex::object("Ljava/io/File;", File(p)) }
pub fn throw(class: &str, why: &str) -> V { dex::object(Box::leak(format!("L{class};").into_boxed_str()), Thrown(Some(why.into()))) }
fn io(e: std::io::Error) -> V { throw(if e.kind() == std::io::ErrorKind::NotFound { "java/io/FileNotFoundException" } else { "java/io/IOException" }, &e.to_string()) }
fn bad_json(e: String) -> V { throw("org/json/JSONException", &e) }

pub fn parent(n: &str) -> &'static str {
    let s = n.trim_end_matches(';').rsplit('/').next().unwrap();
    match s {
        "Integer" | "Long" | "Double" | "Float" | "Short" | "Byte" => "Ljava/lang/Number;",
        "String" | "StringBuilder" => "Ljava/lang/CharSequence;",
        "HashMap" | "LinkedHashMap" | "TreeMap" => "Ljava/util/Map;",
        "ArrayList" | "ArrayDeque" => "Ljava/util/List;", "HashSet" | "LinkedHashSet" => "Ljava/util/Set;", "List" | "Set" => "Ljava/util/Collection;", "Collection" => "Ljava/lang/Iterable;",
        "FileInputStream" | "BufferedInputStream" | "DataInputStream" | "ByteArrayInputStream" => "Ljava/io/InputStream;",
        "FileOutputStream" | "ByteArrayOutputStream" | "ZipOutputStream" | "BufferedOutputStream" => "Ljava/io/OutputStream;",
        "FileWriter" | "OutputStreamWriter" => "Ljava/io/Writer;", "FileReader" | "InputStreamReader" | "BufferedReader" => "Ljava/io/Reader;",
        "EOFException" | "FileNotFoundException" | "ZipException" | "SocketException" | "UnsupportedEncodingException" => "Ljava/io/IOException;",
        "IOException" | "JSONException" | "RuntimeException" | "ErrnoException" | "InterruptedException" | "ReflectiveOperationException" => "Ljava/lang/Exception;",
        "ClassNotFoundException" => "Ljava/lang/ReflectiveOperationException;",
        "NumberFormatException" => "Ljava/lang/IllegalArgumentException;",
        "ArrayIndexOutOfBoundsException" | "StringIndexOutOfBoundsException" => "Ljava/lang/IndexOutOfBoundsException;",
        "Exception" | "Error" => "Ljava/lang/Throwable;",
        s if s.ends_with("Exception") => "Ljava/lang/RuntimeException;",
        _ => "Ljava/lang/Object;",
    }
}
pub fn instance(o: &dex::Obj, t: &'static str) -> bool { if t.starts_with('[') { return o.class == t || t == "[Ljava/lang/Object;" && matches!(o.data(), Objects(_)); } dex::is_a(o.class, t) || t == "Ljava/lang/Comparable;" }
/// Contents of a new object before its constructor runs.
pub fn fresh(t: &str, own: bool) -> Data {
    if own { return Fields(Vec::new()); }
    match t.trim_end_matches(';').rsplit('/').next().unwrap() {
        "StringBuilder" => Text(String::new()), "JSONObject" => Json(Default::default()), "JSONArray" => JsonArray(Vec::new()),
        "HashMap" | "LinkedHashMap" | "TreeMap" => Map(Default::default()), "HashSet" | "LinkedHashSet" => Set(Default::default()), "ArrayList" | "ArrayDeque" => List(VecDeque::new()),
        "ByteArrayOutputStream" => Out(self::Out::Mem(Vec::new())), "CRC32" => Crc(0),
        s if s.ends_with("Exception") || s.ends_with("Error") => Thrown(None),
        _ => Nothing,
    }
}
pub fn static_field(t: &str, f: &str) -> V {
    match (t, f) {
        ("Lorg/json/JSONObject;", "NULL") => json_null(),
        ("Ljava/lang/Boolean;", _) => boxed(Bool(f == "TRUE")),
        ("Ljava/io/File;", _) => string("/"),
        ("Landroid/os/Build$VERSION;", "SDK_INT") => V::int(33),
        ("Ljava/util/Locale;", _) => NULL,
        _ => { crate::log!("server: no value for {t}{f}"); NULL }
    }
}

// ---- arrays ----
fn npe(why: &str) -> V { throw("java/lang/NullPointerException", why) }
pub fn new_array(t: &'static str, n: i32) -> V { let n = n as usize; dex::object(t, match t.as_bytes()[1] { b'B' | b'Z' => Bytes(vec![0; n]), b'L' | b'[' => Objects(vec![NULL; n]), _ => Nums(vec![0; n]) }) }
pub fn array_len(v: &V) -> Result<usize, V> { let V::O(o) = v else { return Err(npe("array length")) }; Ok(match o.data() { Bytes(b) => b.len(), Nums(b) => b.len(), Objects(b) => b.len(), _ => panic!("not an array: {}", o.class) }) }
fn outside(i: i32, n: usize) -> V { throw("java/lang/ArrayIndexOutOfBoundsException", &format!("length={n}; index={i}")) }
pub fn array_get(v: &V, i: i32) -> Res {
    let n = array_len(v)?;
    if i < 0 || i as usize >= n { return Err(outside(i, n)); }
    let V::O(o) = v else { unreachable!() };
    Ok(match o.data() { Bytes(b) => V::int(b[i as usize] as i8 as i32), Nums(b) => V::N(b[i as usize]), Objects(b) => b[i as usize].clone(), _ => NULL })
}
pub fn array_put(v: &V, i: i32, x: V) -> Result<(), V> {
    let n = array_len(v)?;
    if i < 0 || i as usize >= n { return Err(outside(i, n)); }
    let V::O(o) = v else { unreachable!() };
    match o.data() { Bytes(b) => b[i as usize] = x.i() as u8, Nums(b) => if let V::N(x) = x { b[i as usize] = x }, Objects(b) => b[i as usize] = x, _ => {} }
    Ok(())
}

// ---- strings ----
fn double(d: f64) -> String {
    if d.is_nan() { return "NaN".into(); }
    if d.is_infinite() { return if d > 0.0 { "Infinity" } else { "-Infinity" }.into(); }
    let a = d.abs();
    if d == 0.0 || (1e-3..1e7).contains(&a) { let s = format!("{d}"); return if s.contains('.') { s } else { s + ".0" }; }
    let s = format!("{d:e}");
    let (m, e) = s.split_once('e').unwrap();
    format!("{m}{}E{e}", if m.contains('.') { "" } else { ".0" })
}
/// String.valueOf
pub fn text(v: &V) -> String {
    let V::O(o) = v else { return "null".into() };
    match o.data() {
        Str(s) => s.to_string(), Text(s) => s.clone(), Int(v) => v.to_string(), Long(v) => v.to_string(), Double(v) => double(*v), Bool(v) => v.to_string(),
        Json(_) | JsonArray(_) | JsonNull => { let mut s = String::new(); json::write(v, &mut s); s }
        File(p) => p.clone(), Item(z) => z.name.clone(), Class(c) => format!("class {}", c.trim_matches(['L', ';']).replace('/', ".")),
        Thrown(m) => { let c = o.class.trim_matches(['L', ';']).replace('/', "."); match m { Some(m) => format!("{c}: {m}"), None => c } }
        List(l) => format!("[{}]", l.iter().map(text).collect::<Vec<_>>().join(", ")),
        _ => o.class.to_string(),
    }
}
fn borrow(v: &V) -> &str { let V::O(o) = v else { panic!("null string") }; match o.data() { Str(s) => s, Text(s) => s, _ => panic!("{} is not a string", o.class) } }
fn units(s: &str) -> Vec<u16> { s.encode_utf16().collect() }
fn length(s: &str) -> i32 { if s.is_ascii() { s.len() as i32 } else { s.encode_utf16().count() as i32 } }
/// Byte offset to the index Java code sees.
fn index(s: &str, at: Option<usize>) -> V { V::int(at.map(|i| length(&s[..i])).unwrap_or(-1)) }
fn cut(s: &str, a: i32, b: i32) -> Res {
    let n = length(s);
    if a < 0 || b > n || a > b { return Err(throw("java/lang/StringIndexOutOfBoundsException", &format!("begin {a}, end {b}, length {n}"))); }
    Ok(if s.is_ascii() { string(&s[a as usize..b as usize]) } else { string(&String::from_utf16_lossy(&units(s)[a as usize..b as usize])) })
}
fn number<T: std::str::FromStr>(s: &str) -> Result<T, V> { s.strip_prefix('+').unwrap_or(s).parse().map_err(|_| throw("java/lang/NumberFormatException", &format!("For input string: \"{s}\""))) }
fn pattern(p: &str) -> Arc<Regex> {
    static C: Mutex<Option<HashMap<String, Arc<Regex>>>> = Mutex::new(None);
    C.lock().unwrap().get_or_insert_with(HashMap::new).entry(p.into()).or_insert_with(|| Arc::new(Regex::new(p))).clone()
}
fn replace_all(s: &str, re: &Regex, with: &str) -> String {
    let t: Vec<char> = s.chars().collect();
    let (mut o, mut i) = (String::new(), 0);
    while i <= t.len() {
        let Some(c) = re.find(&t, i) else { break };
        let (a, b) = c[0].unwrap();
        o.extend(&t[i..a]);
        let mut w = with.chars();
        while let Some(x) = w.next() { match x { '\\' => o.extend(w.next()), '$' => { let g = w.next().and_then(|d| d.to_digit(10)).unwrap_or(0) as usize; if let Some((p, q)) = c[g] { o.extend(&t[p..q]) } } x => o.push(x) } }
        if b == a { if a < t.len() { o.push(t[a]) } i = b + 1 } else { i = b }
    }
    if i < t.len() { o.extend(&t[i..]) }
    o
}
fn split(s: &str, re: &Regex, limit: i32) -> Vec<String> {
    let t: Vec<char> = s.chars().collect();
    let (mut out, mut i, mut from) = (Vec::new(), 0, 0);
    while limit <= 0 || (out.len() as i32) < limit - 1 {
        let Some(c) = re.find(&t, from) else { break };
        let (a, b) = c[0].unwrap();
        if a >= t.len() { break }
        if b == a { from = b + 1; if a == 0 { continue } } else { from = b }
        if b > 0 { out.push(t[i..a].iter().collect()) }
        i = b;
    }
    if out.is_empty() { return vec![s.into()]; }
    out.push(t[i..].iter().collect());
    if limit == 0 { while out.last().is_some_and(String::is_empty) { out.pop(); } }
    out
}
fn format(f: &str, args: &[V]) -> String {
    let (mut o, mut c, mut k) = (String::new(), f.chars().peekable(), 0);
    while let Some(x) = c.next() {
        if x != '%' { o.push(x); continue }
        let mut spec = String::new();
        while let Some(d) = c.next_if(|d| d.is_ascii_digit() || *d == '.' || *d == '-') { spec.push(d) }
        let kind = c.next().unwrap_or('%');
        if kind == '%' { o.push('%'); continue }
        let v = args.get(k).map(text).unwrap_or_default(); k += 1;
        let s = match kind { 'f' => { let p = spec.split_once('.').and_then(|p| p.1.parse().ok()).unwrap_or(6usize); format!("{:.p$}", v.parse::<f64>().unwrap_or(0.0)) } 'x' => format!("{:x}", v.parse::<i64>().unwrap_or(0)), 'c' => v.parse::<u32>().ok().and_then(char::from_u32).map(String::from).unwrap_or(v), _ => v };
        let width = spec.split('.').next().unwrap().trim_start_matches(['0', '-']).parse::<usize>().unwrap_or(0);
        for _ in s.len()..width { o.push(if spec.starts_with('0') { '0' } else { ' ' }) }
        o += &s;
    }
    o
}
/// The elements of any collection.
fn items(v: &V) -> Vec<V> { let V::O(o) = v else { return Vec::new() }; match o.data() { List(l) => l.iter().cloned().collect(), Set(m) => m.iter().map(|e| e.1.clone()).collect(), JsonArray(a) => a.clone(), _ => panic!("{} is not a collection", o.class) } }
/// Keys and values in the order the Java map returns them. A TreeMap sorts by number or by text.
fn pairs(a: &Args) -> Vec<(V, V)> {
    let mut all: Vec<_> = a.map().iter().map(|(_, k, v)| (k.clone(), v.clone())).collect();
    if matches!(&a.v[0], V::O(o) if o.class == "Ljava/util/TreeMap;") {
        let whole = |v: &V| if let V::O(o) = v { match o.data() { Int(n) => Some(*n as i64), Long(n) => Some(*n), _ => None } } else { None };
        all.sort_by(|(x, _), (y, _)| match (whole(x), whole(y)) { (Some(x), Some(y)) => x.cmp(&y), _ => units(&text(x)).cmp(&units(&text(y))) });
    }
    all
}
fn copy_map(a: &mut Args) -> Res {
    let V::O(o) = &a.v[1] else { return Err(npe("map")) };
    let Map(from) = o.data() else { panic!("{} is not a map", o.class) };
    for (k, key, v) in from.iter() { a.map().put(k, key.clone(), v.clone()); }
    Ok(NULL)
}
fn map_key(v: &V) -> String { match v { V::O(o) if !matches!(o.data(), Str(_)) => format!("\u{1}{}", text(v)), _ => text(v) } }

// ---- streams and files ----
fn input(v: &V) -> &mut dyn Read { let V::O(o) = v else { panic!("null stream") }; match o.data() { In(r) => r, Wrap(v) => input(v), _ => panic!("{} is not a stream", o.class) } }
fn read_all(v: &V) -> Result<Vec<u8>, V> { let mut b = Vec::new(); input(v).read_to_end(&mut b).map_err(io)?; Ok(b) }
fn write(v: &V, d: &[u8]) -> Result<(), V> {
    let V::O(o) = v else { return Err(npe("stream")) };
    match o.data() {
        Wrap(v) => write(v, d),
        Out(Out::File(f)) => f.write_all(d).map_err(io),
        Out(Out::Mem(b)) => { b.extend(d); Ok(()) }
        Out(Out::Zip(z, _)) => { z.out.extend(d); Ok(()) }
        Out(Out::Socket(c)) => { c.reply.lock().unwrap().0.extend(d); Ok(()) }
        _ => Err(throw("java/io/IOException", "Stream Closed")),
    }
}
fn guest(v: &V) -> &str { let V::O(o) = v else { panic!("null file") }; let File(p) = o.data() else { panic!("{} is not a file", o.class) }; p }
fn host(p: &str) -> Result<std::path::PathBuf, V> { files::path(p).ok_or_else(|| throw("java/io/FileNotFoundException", p)) }
fn path(v: &V) -> Result<std::path::PathBuf, V> { host(guest(v)) }
fn meta(v: &V) -> Option<std::fs::Metadata> { files::path(guest(v)).and_then(|p| p.metadata().ok()) }
fn clean(p: &str) -> String { let mut o: Vec<&str> = Vec::new(); for x in p.split('/') { match x { "" | "." => {} ".." => { o.pop(); } x => o.push(x) } } format!("/{}", o.join("/")) }
fn children(v: &V) -> Option<Vec<String>> { let mut n: Vec<String> = std::fs::read_dir(path(v).ok()?).ok()?.flatten().map(|e| e.file_name().to_string_lossy().into_owned()).collect(); n.sort(); Some(n) }
fn filtered(a: &Args) -> Result<Option<Vec<String>>, V> {
    let Some(mut n) = children(&a.v[0]) else { return Ok(None) };
    if let Some(f) = a.v.get(1).filter(|f| !f.null()) { let mut keep = Vec::new(); for x in n { if dex::call_on(f, "accept(os)", &[a.v[0].clone(), string(&x)])?.i() != 0 { keep.push(x) } } n = keep }
    Ok(Some(n))
}
fn item(e: &zip::Entry) -> V { dex::object("Ljava/util/zip/ZipEntry;", Item(ZipItem { name: e.name.clone(), size: e.size as i64, crc: e.crc })) }
fn json_int(v: Option<&V>) -> Option<f64> { let V::O(o) = v? else { return None }; match o.data() { Int(v) => Some(*v as f64), Long(v) => Some(*v as f64), Double(v) => Some(*v), Str(s) => s.trim().parse().ok(), _ => None } }
fn json_long(v: Option<&V>) -> Option<i64> { if let Some(V::O(o)) = v { if let Long(v) = o.data() { return Some(*v); } } json_int(v).map(|v| v as i64) }
fn json_bool(v: Option<&V>) -> Option<bool> { let V::O(o) = v? else { return None }; match o.data() { Bool(b) => Some(*b), Str(s) if s.eq_ignore_ascii_case("true") => Some(true), Str(s) if s.eq_ignore_ascii_case("false") => Some(false), _ => None } }
fn as_kind(v: Option<&V>, class: &str) -> V { match v { Some(V::O(o)) if o.class == class => V::O(o.clone()), _ => NULL } }
const JO: &str = "Lorg/json/JSONObject;";
const JA: &str = "Lorg/json/JSONArray;";
const MISSING: &str = "No value for ";

impl Args<'_> {
    fn s(&self, i: usize) -> &str { borrow(&self.v[i]) }
    fn i(&self, i: usize) -> i32 { self.v[i].i() }
    fn d(&self) -> &mut Data { let V::O(o) = &self.v[0] else { panic!("null receiver") }; o.data() }
    fn me(&self) -> V { self.v[0].clone() }
    fn set(&self, d: Data) -> Res { *self.d() = d; Ok(NULL) }
    fn sb(&self) -> &mut String { let Text(s) = self.d() else { panic!("not a builder") }; s }
    fn json(&self) -> &mut json::Map { let Json(m) = self.d() else { panic!("not an object") }; m }
    fn array(&self) -> &mut Vec<V> { let JsonArray(m) = self.d() else { panic!("not an array") }; m }
    fn map(&self) -> &mut json::Map { match self.d() { Map(m) | Set(m) => m, _ => panic!("not a map") } }
    fn list(&self) -> &mut VecDeque<V> { let List(m) = self.d() else { panic!("not a list") }; m }
    fn bytes(&self, i: usize) -> &mut Vec<u8> { let V::O(o) = &self.v[i] else { panic!("null bytes") }; let Bytes(b) = o.data() else { panic!("not bytes") }; b }
    fn part(&self, i: usize) -> &mut [u8] { let (a, n) = (self.i(i + 1) as usize, self.i(i + 2) as usize); &mut self.bytes(i)[a..a + n] }
    fn matcher(&self) -> &mut Match { let Match(m) = self.d() else { panic!("not a matcher") }; m }
    fn item(&self) -> &ZipItem { let Item(z) = self.d() else { panic!("not an entry") }; z }
    fn json_put(&self, v: V) -> Res { let k = self.s(1); if v.null() { self.json().remove(k); } else { self.json().set(k, v) } Ok(self.me()) }
    fn need(&self) -> Result<&V, V> { self.json().get(self.s(1)).ok_or_else(|| bad_json(format!("{MISSING}{}", self.s(1)))) }
    fn edit(&self, v: Option<Pref>) -> Res { let Editor(e) = self.d() else { panic!("not an editor") }; e.push((self.s(1).into(), v)); Ok(self.me()) }
}
fn log(a: &mut Args) -> Res { crate::log!("{}: {}", a.s(0), a.v[1..].iter().map(text).collect::<Vec<_>>().join(" ")); Ok(V::int(0)) }
fn same(a: &mut Args) -> Res { let (V::O(x), V::O(y)) = (&a.v[0], &a.v[1]) else { return Ok(V::bool(false)) }; Ok(V::bool(Arc::ptr_eq(x, y) || x.class == y.class && match (x.data(), y.data()) { (Str(a), Str(b)) => a == b, (Int(a), Int(b)) => a == b, (Long(a), Long(b)) => a == b, (Bool(a), Bool(b)) => a == b, (Double(a), Double(b)) => a == b, (File(a), File(b)) => a == b, _ => false })) }
fn close(a: &mut Args) -> Res {
    let V::O(o) = &a.v[0] else { return Err(npe("close")) };
    match std::mem::replace(o.data(), Nothing) {
        Out(Out::Zip(mut z, to)) => { write(&to, &z.finish())?; close(&mut Args { v: &[to], method: "" })?; }
        Out(Out::Mem(b)) => *o.data() = Out(Out::Mem(b)),      // closing a memory stream has no effect
        Wrap(v) => { close(&mut Args { v: &[v], method: "" })?; }
        Socket(c) => { c.reply.lock().unwrap().1 = true; c.done.notify_all() }
        _ => {}
    }
    Ok(NULL)
}

macro_rules! table { ($t:expr; $($name:literal => |$a:ident| $body:expr;)*) => { $( $t.insert($name.to_string(), (|$a: &mut Args| -> Res { #[allow(unused_variables)] let $a = $a; $body }) as Native); )* } }
pub fn hosts() -> HashMap<String, Native> {
    let mut t: HashMap<String, Native> = HashMap::new();
    table! { t;
        "Object.<init>" => |a| Ok(NULL); "Object.getClass" => |a| { let V::O(o) = &a.v[0] else { return Err(npe("getClass")) }; Ok(dex::object("Ljava/lang/Class;", Class(o.class))) };
        "Object.equals" => |a| same(a); "Object.toString" => |a| Ok(string(&text(&a.v[0]))); "Object.hashCode" => |a| Ok(V::int(0));
        "Class.getSimpleName" => |a| { let Class(c) = a.d() else { panic!() }; Ok(string(c.trim_end_matches(';').rsplit(['/', '$']).next().unwrap())) };
        "Throwable.<init>()" => |a| Ok(NULL); "Throwable.<init>(s)" => |a| a.set(Thrown(Some(a.s(1).into()))); "Throwable.addSuppressed" => |a| Ok(NULL); "Throwable.printStackTrace" => |a| Ok(NULL);
        "Throwable.getMessage" => |a| { let Thrown(m) = a.d() else { panic!() }; Ok(m.as_ref().map(|m| string(m)).unwrap_or(NULL)) };

        "String.<init>" => |a| { let s = String::from_utf8_lossy(a.bytes(1)).into_owned(); a.set(Str(s.into())) };
        "String.length" => |a| Ok(V::int(length(a.s(0)))); "String.isEmpty" => |a| Ok(V::bool(a.s(0).is_empty()));
        "String.charAt" => |a| { let (s, i) = (a.s(0), a.i(1)); let c = if s.is_ascii() { s.as_bytes().get(i as usize).map(|b| *b as u16) } else { units(s).get(i as usize).copied() }; c.map(|c| V::int(c as i32)).ok_or_else(|| throw("java/lang/StringIndexOutOfBoundsException", &format!("index={i}"))) };
        "String.contains" => |a| Ok(V::bool(a.s(0).contains(a.s(1)))); "String.startsWith" => |a| Ok(V::bool(a.s(0).starts_with(a.s(1)))); "String.endsWith" => |a| Ok(V::bool(a.s(0).ends_with(a.s(1))));
        "String.equalsIgnoreCase" => |a| Ok(V::bool(!a.v[1].null() && a.s(0).to_lowercase() == a.s(1).to_lowercase()));
        "String.format(os[o)" => |a| { let V::O(o) = &a.v[2] else { return Err(npe("format")) }; let Objects(v) = o.data() else { panic!() }; Ok(string(&format(a.s(1), v))) };
        "String.format" => |a| { let V::O(o) = &a.v[1] else { return Err(npe("format")) }; let Objects(v) = o.data() else { panic!() }; Ok(string(&format(a.s(0), v))) };
        "String.getBytes" => |a| Ok(bytes(a.s(0).as_bytes().to_vec()));
        "String.hashCode" => |a| Ok(V::int(a.s(0).encode_utf16().fold(0i32, |h, c| h.wrapping_mul(31).wrapping_add(c as i32))));
        "String.indexOf(I)" => |a| { let s = a.s(0); Ok(index(s, char::from_u32(a.i(1) as u32).and_then(|c| s.find(c)))) };
        "String.indexOf(II)" => |a| { let u = units(a.s(0)); let f = a.i(2).max(0) as usize; Ok(V::int(u.iter().skip(f).position(|c| *c as i32 == a.i(1)).map(|i| (i + f) as i32).unwrap_or(-1))) };
        "String.indexOf(s)" => |a| { let s = a.s(0); Ok(index(s, s.find(a.s(1)))) };
        "String.lastIndexOf(I)" => |a| { let s = a.s(0); Ok(index(s, char::from_u32(a.i(1) as u32).and_then(|c| s.rfind(c)))) };
        "String.lastIndexOf(s)" => |a| { let s = a.s(0); Ok(index(s, s.rfind(a.s(1)))) };
        "String.matches" => |a| Ok(V::bool(pattern(a.s(1)).matches(a.s(0)))); "String.replaceAll" => |a| Ok(string(&replace_all(a.s(0), &pattern(a.s(1)), a.s(2))));
        "String.replace" => |a| Ok(string(&if a.v[1].null() || matches!(a.v[1], V::N(_)) { let c = |i: usize| char::from_u32(a.i(i) as u32).unwrap_or('?').to_string(); a.s(0).replace(&c(1), &c(2)) } else { a.s(0).replace(a.s(1), a.s(2)) }));
        "String.split(s)" => |a| Ok(strings(split(a.s(0), &pattern(a.s(1)), 0))); "String.split(sI)" => |a| Ok(strings(split(a.s(0), &pattern(a.s(1)), a.i(2))));
        "String.substring(I)" => |a| { let s = a.s(0); cut(s, a.i(1), length(s)) }; "String.substring(II)" => |a| cut(a.s(0), a.i(1), a.i(2));
        "String.toCharArray" => |a| Ok(dex::object("[C", Nums(units(a.s(0)).iter().map(|c| *c as u64).collect()))); "String.toLowerCase" => |a| Ok(string(&a.s(0).to_lowercase())); "String.toUpperCase" => |a| Ok(string(&a.s(0).to_uppercase()));
        "String.trim" => |a| Ok(string(a.s(0).trim_matches(|c| c <= ' '))); "String.valueOf(o)" => |a| Ok(string(&text(&a.v[0]))); "String.valueOf(I)" => |a| Ok(string(&a.i(0).to_string())); "String.compareTo" => |a| Ok(V::int(units(a.s(0)).cmp(&units(a.s(1))) as i32));

        "StringBuilder.<init>()" => |a| Ok(NULL); "StringBuilder.<init>(I)" => |a| Ok(NULL); "StringBuilder.<init>(s)" => |a| { let s = a.s(1).to_string(); a.set(Text(s)) };
        "StringBuilder.append(C)" => |a| { a.sb().push(char::from_u32(a.i(1) as u32).unwrap_or('?')); Ok(a.me()) };
        "StringBuilder.append(I)" => |a| { a.sb().push_str(&a.i(1).to_string()); Ok(a.me()) }; "StringBuilder.append(J)" => |a| { a.sb().push_str(&a.v[1].l().to_string()); Ok(a.me()) };
        "StringBuilder.append(Z)" => |a| { a.sb().push_str(if a.i(1) != 0 { "true" } else { "false" }); Ok(a.me()) }; "StringBuilder.append(D)" => |a| { a.sb().push_str(&double(a.v[1].d())); Ok(a.me()) };
        "StringBuilder.append" => |a| { let s = text(&a.v[1]); a.sb().push_str(&s); Ok(a.me()) };
        "StringBuilder.charAt" => |a| Ok(V::int(units(a.sb())[a.i(1) as usize] as i32)); "StringBuilder.indexOf" => |a| { let s = a.s(0); Ok(index(s, s.find(a.s(1)))) }; "StringBuilder.length" => |a| Ok(V::int(length(a.s(0))));
        "StringBuilder.replace" => |a| { let mut u = units(a.sb()); let e = (a.i(2) as usize).min(u.len()); u.splice(a.i(1) as usize..e, units(a.s(3))); *a.sb() = String::from_utf16_lossy(&u); Ok(a.me()) };
        "StringBuilder.setLength" => |a| { let mut u = units(a.sb()); u.resize(a.i(1) as usize, 0); *a.sb() = String::from_utf16_lossy(&u); Ok(NULL) };

        "Integer.parseInt" => |a| Ok(V::int(number(a.s(0))?)); "Integer.toString" => |a| Ok(string(&if a.v.len() == 1 && matches!(a.v[0], V::N(_)) { a.i(0).to_string() } else { text(&a.v[0]) })); "Integer.valueOf" => |a| Ok(boxed(Int(a.i(0))));
        "Number.intValue" => |a| Ok(V::int(json_int(Some(&a.v[0])).unwrap_or(0.0) as i32)); "Number.longValue" => |a| Ok(V::long(json_long(Some(&a.v[0])).unwrap_or(0))); "Number.doubleValue" => |a| Ok(V::double(json_int(Some(&a.v[0])).unwrap_or(0.0)));
        "Long.parseLong(s)" => |a| Ok(V::long(number(a.s(0))?)); "Long.parseLong(sI)" => |a| i64::from_str_radix(a.s(0), a.i(1) as u32).map(V::long).map_err(|_| throw("java/lang/NumberFormatException", a.s(0)));
        "Long.toString" => |a| Ok(string(&if matches!(a.v[0], V::N(_)) { a.v[0].l().to_string() } else { text(&a.v[0]) })); "Long.toHexString" => |a| Ok(string(&format!("{:x}", a.v[0].l()))); "Long.valueOf" => |a| Ok(boxed(Long(a.v[0].l())));
        "Boolean.booleanValue" => |a| { let Bool(b) = a.d() else { panic!() }; Ok(V::bool(*b)) }; "Boolean.valueOf" => |a| Ok(boxed(Bool(a.i(0) != 0)));
        "Math.max(II)" => |a| Ok(V::int(a.i(0).max(a.i(1)))); "Math.min(II)" => |a| Ok(V::int(a.i(0).min(a.i(1)))); "Math.max(JJ)" => |a| Ok(V::long(a.v[0].l().max(a.v[1].l()))); "Math.min(JJ)" => |a| Ok(V::long(a.v[0].l().min(a.v[1].l())));
        "System.currentTimeMillis" => |a| Ok(V::long(crate::libc::now().as_millis() as i64)); "SystemClock.elapsedRealtime" => |a| Ok(V::long(crate::libc::uptime().as_millis() as i64));

        "Map.<init>" => |a| Ok(NULL); "HashMap.<init>" => |a| Ok(NULL); "HashSet.<init>()" => |a| Ok(NULL); "LinkedHashSet.<init>()" => |a| Ok(NULL); "LinkedHashMap.<init>" => |a| Ok(NULL); "TreeMap.<init>()" => |a| Ok(NULL);
        "HashMap.<init>(o)" => |a| copy_map(a); "LinkedHashMap.<init>(o)" => |a| copy_map(a); "TreeMap.<init>(o)" => |a| copy_map(a);
        "ArrayList.<init>(o)" => |a| { let v = items(&a.v[1]); a.list().extend(v); Ok(NULL) }; "ArrayDeque.<init>(o)" => |a| { let v = items(&a.v[1]); a.list().extend(v); Ok(NULL) };
        "HashSet.<init>(o)" => |a| { for v in items(&a.v[1]) { a.map().put(&map_key(&v), v, NULL); } Ok(NULL) }; "LinkedHashSet.<init>(o)" => |a| { for v in items(&a.v[1]) { a.map().put(&map_key(&v), v, NULL); } Ok(NULL) };
        "Collections.emptyMap" => |a| Ok(dex::object("Ljava/util/HashMap;", Map(Default::default()))); "Collection.toArray([o)" => |a| { let V::O(o) = &a.v[1] else { return Err(npe("toArray")) }; Ok(dex::object(o.class, Objects(items(&a.v[0])))) };
        "Collections.addAll" => |a| { let V::O(o) = &a.v[1] else { return Err(npe("addAll")) }; let Objects(v) = o.data() else { panic!() }; let mut changed = false; for x in v { let V::O(c) = &a.v[0] else { return Err(npe("addAll")) }; changed |= match c.data() { List(l) => { l.push_back(x.clone()); true } Set(m) => { let k = map_key(x); let new = !m.has(&k); m.put(&k, x.clone(), NULL); new } _ => panic!() } } Ok(V::bool(changed)) }; "ArrayList.<init>" => |a| Ok(NULL); "ArrayDeque.<init>" => |a| Ok(NULL);
        "Map.get" => |a| Ok(a.map().get(&map_key(&a.v[1])).cloned().unwrap_or(NULL)); "Map.put" => |a| Ok(a.map().put(&map_key(&a.v[1]), a.v[1].clone(), a.v[2].clone())); "Map.containsKey" => |a| Ok(V::bool(a.map().has(&map_key(&a.v[1])))); "Map.remove" => |a| Ok(a.map().remove(&map_key(&a.v[1])).unwrap_or(NULL));
        "Map.size" => |a| Ok(V::int(a.map().len() as i32)); "Map.isEmpty" => |a| Ok(V::bool(a.map().len() == 0));
        "Map.entrySet" => |a| Ok(list(pairs(a).into_iter().map(|(k, v)| dex::object("Ljava/util/Map$Entry;", Entry(k, v))))); "Map.keySet" => |a| Ok(list(pairs(a).into_iter().map(|e| e.0))); "Map.values" => |a| Ok(list(pairs(a).into_iter().map(|e| e.1)));
        "Map$Entry.getKey" => |a| { let Entry(k, _) = a.d() else { panic!() }; Ok(k.clone()) }; "Map$Entry.getValue" => |a| { let Entry(_, v) = a.d() else { panic!() }; Ok(v.clone()) };
        "Collection.add" => |a| Ok(V::bool(match a.d() { List(l) => { l.push_back(a.v[1].clone()); true } _ => { let k = map_key(&a.v[1]); !a.map().has(&k) && { a.map().put(&k, a.v[1].clone(), NULL); true } } }));
        "Collection.contains" => |a| Ok(V::bool(match a.d() { List(l) => { let k = map_key(&a.v[1]); l.iter().any(|x| map_key(x) == k) } _ => a.map().has(&map_key(&a.v[1])) }));
        "Collection.size" => |a| Ok(V::int(match a.d() { List(l) => l.len(), _ => a.map().len() } as i32)); "Collection.isEmpty" => |a| Ok(V::bool(match a.d() { List(l) => l.is_empty(), _ => a.map().len() == 0 }));
        "Collection.iterator" => |a| Ok(match a.d() { List(l) => iter(l.clone()), _ => iter(a.map().iter().map(|e| e.1.clone()).collect::<Vec<_>>()) });
        "List.get" => |a| a.list().get(a.i(1) as usize).cloned().ok_or_else(|| throw("java/lang/IndexOutOfBoundsException", &a.i(1).to_string())); "ArrayDeque.addFirst" => |a| { a.list().push_front(a.v[1].clone()); Ok(NULL) }; "ArrayDeque.addLast" => |a| { a.list().push_back(a.v[1].clone()); Ok(NULL) };
        "Arrays.asList" => |a| { let V::O(o) = &a.v[0] else { return Err(npe("asList")) }; let Objects(v) = o.data() else { panic!() }; Ok(list(v.clone())) };
        "Collections.sort" => |a| { a.list().make_contiguous().sort_by(|x, y| match (json_long(Some(x)), json_long(Some(y))) { (Some(p), Some(q)) if !matches!(x, V::O(o) if matches!(o.data(), Str(_))) => p.cmp(&q), _ => units(&text(x)).cmp(&units(&text(y))) }); Ok(NULL) };
        "Iterator.hasNext" => |a| { let Iter(i) = a.d() else { panic!() }; Ok(V::bool(!i.is_empty())) }; "Iterator.next" => |a| { let Iter(i) = a.d() else { panic!() }; i.pop_front().ok_or_else(|| throw("java/util/NoSuchElementException", "")) };
        "Enumeration.hasMoreElements" => |a| { let Iter(i) = a.d() else { panic!() }; Ok(V::bool(!i.is_empty())) }; "Enumeration.nextElement" => |a| { let Iter(i) = a.d() else { panic!() }; i.pop_front().ok_or_else(|| throw("java/util/NoSuchElementException", "")) };

        "Pattern.compile" => |a| Ok(dex::object("Ljava/util/regex/Pattern;", Regex(pattern(a.s(0))))); "Pattern.quote" => |a| Ok(string(&format!("\\Q{}\\E", a.s(0))));
        "Pattern.matcher" => |a| { let Regex(r) = a.d() else { panic!() }; let t: Vec<char> = a.s(1).chars().collect(); Ok(dex::object("Ljava/util/regex/Matcher;", Match(Box::new(self::Match { re: r.clone(), region: (0, t.len()), text: t, next: 0, caps: None })))) };
        "Matcher.find" => |a| { let m = a.matcher(); m.caps = if m.next > m.text.len() { None } else { m.re.find(&m.text, m.next) }; if let Some(c) = &m.caps { let (s, e) = c[0].unwrap(); m.next = e + (s == e) as usize } Ok(V::bool(m.caps.is_some())) };
        "Matcher.matches" => |a| { let m = a.matcher(); m.caps = m.re.at(&m.text[..m.region.1], m.region.0, true); Ok(V::bool(m.caps.is_some())) };
        "Matcher.region" => |a| { a.matcher().region = (a.i(1) as usize, a.i(2) as usize); Ok(a.me()) };
        "Matcher.group" => |a| { let m = a.matcher(); let g = if a.v.len() > 1 { a.i(1) as usize } else { 0 }; Ok(m.caps.as_ref().and_then(|c| c[g]).map(|(s, e)| string(&m.text[s..e].iter().collect::<String>())).unwrap_or(NULL)) };

        "JSONObject.<init>()" => |a| Ok(NULL); "JSONObject.<init>(o)" => |a| { let V::O(o) = &a.v[1] else { return Err(npe("map")) }; let Map(m) = o.data() else { panic!() }; for (k, _, v) in m.iter() { a.json().set(k, v.clone()) } Ok(NULL) };
        "JSONObject.<init>(s)" => |a| { if a.v[1].null() { return Err(npe("json")); } match json::parse(a.s(1)).map_err(bad_json)? { V::O(o) if o.class == JO => { std::mem::swap(a.d(), o.data()); Ok(NULL) } v => Err(bad_json(format!("Value {} cannot be converted to JSONObject", text(&v).chars().take(80).collect::<String>()))) } };
        "JSONObject.get" => |a| a.need().cloned(); "JSONObject.opt" => |a| Ok(if a.v[1].null() { NULL } else { a.json().get(a.s(1)).cloned().unwrap_or(NULL) }); "JSONObject.has" => |a| Ok(V::bool(!a.v[1].null() && a.json().has(a.s(1)))); "JSONObject.length" => |a| Ok(V::int(a.json().len() as i32));
        "JSONObject.isNull" => |a| Ok(V::bool(!matches!(a.json().get(a.s(1)), Some(V::O(o)) if !matches!(o.data(), JsonNull))));
        "JSONObject.keys" => |a| Ok(iter(a.json().iter().map(|e| string(e.0)).collect::<Vec<_>>())); "JSONObject.remove" => |a| Ok(a.json().remove(a.s(1)).unwrap_or(NULL));
        "JSONObject.getInt" => |a| json_int(Some(a.need()?)).map(|v| V::int(v as i32)).ok_or_else(|| bad_json(format!("Value at {} is not a number", a.s(1)))); "JSONObject.getLong" => |a| json_long(Some(a.need()?)).map(V::long).ok_or_else(|| bad_json(format!("Value at {} is not a number", a.s(1))));
        "JSONObject.getString" => |a| Ok(string(&text(a.need()?)));
        "JSONObject.getJSONObject" => |a| { let v = as_kind(Some(a.need()?), JO); if v.null() { Err(bad_json(format!("Value at {} is not an object", a.s(1)))) } else { Ok(v) } }; "JSONObject.getJSONArray" => |a| { let v = as_kind(Some(a.need()?), JA); if v.null() { Err(bad_json(format!("Value at {} is not an array", a.s(1)))) } else { Ok(v) } };
        "JSONObject.optBoolean" => |a| Ok(json_bool(a.json().get(a.s(1))).map(V::bool).unwrap_or(a.v.get(2).cloned().unwrap_or(NULL))); "JSONObject.optInt" => |a| Ok(json_int(a.json().get(a.s(1))).map(|v| V::int(v as i32)).unwrap_or(a.v.get(2).cloned().unwrap_or(NULL)));
        "JSONObject.optLong" => |a| Ok(json_long(a.json().get(a.s(1))).map(V::long).unwrap_or(a.v.get(2).cloned().unwrap_or(NULL))); "JSONObject.optDouble" => |a| Ok(json_int(a.json().get(a.s(1))).map(V::double).unwrap_or(a.v.get(2).cloned().unwrap_or(V::double(f64::NAN))));
        "JSONObject.optJSONArray" => |a| Ok(as_kind(a.json().get(a.s(1)), JA)); "JSONObject.optJSONObject" => |a| Ok(as_kind(a.json().get(a.s(1)), JO));
        "JSONObject.optString(s)" => |a| Ok(a.json().get(a.s(1)).map(|v| string(&text(v))).unwrap_or_else(|| string(""))); "JSONObject.optString(ss)" => |a| Ok(a.json().get(a.s(1)).map(|v| string(&text(v))).unwrap_or(a.v[2].clone()));
        "JSONObject.put(sD)" => |a| a.json_put(boxed(Double(a.v[2].d()))); "JSONObject.put(sI)" => |a| a.json_put(boxed(Int(a.i(2)))); "JSONObject.put(sJ)" => |a| a.json_put(boxed(Long(a.v[2].l()))); "JSONObject.put(sZ)" => |a| a.json_put(boxed(Bool(a.i(2) != 0))); "JSONObject.put(so)" => |a| a.json_put(a.v[2].clone());
        "JSONObject.getDouble" => |a| json_int(Some(a.need()?)).map(V::double).ok_or_else(|| bad_json(format!("Value at {} is not a number", a.s(1))));
        "JSONArray.<init>()" => |a| Ok(NULL); "JSONArray.<init>(o)" => |a| { let mut v = items(&a.v[1]); a.array().append(&mut v); Ok(NULL) }; "JSONArray.<init>(s)" => |a| { if a.v[1].null() { return Err(npe("json")); } match json::parse(a.s(1)).map_err(bad_json)? { V::O(o) if o.class == JA => { std::mem::swap(a.d(), o.data()); Ok(NULL) } _ => Err(bad_json("Value cannot be converted to JSONArray".into())) } };
        "JSONArray.length" => |a| Ok(V::int(a.array().len() as i32)); "JSONArray.get" => |a| a.array().get(a.i(1) as usize).cloned().ok_or_else(|| bad_json(format!("Index {} out of range", a.i(1)))); "JSONArray.opt" => |a| Ok(a.array().get(a.i(1) as usize).cloned().unwrap_or(NULL));
        "JSONArray.getJSONObject" => |a| { let v = as_kind(a.array().get(a.i(1) as usize), JO); if v.null() { Err(bad_json(format!("Value at {} is not an object", a.i(1)))) } else { Ok(v) } }; "JSONArray.optJSONObject" => |a| Ok(as_kind(a.array().get(a.i(1) as usize), JO)); "JSONArray.optJSONArray" => |a| Ok(as_kind(a.array().get(a.i(1) as usize), JA));
        "JSONArray.optString" => |a| Ok(a.array().get(a.i(1) as usize).map(|v| string(&text(v))).unwrap_or_else(|| string(""))); "JSONArray.optInt" => |a| Ok(V::int(json_int(a.array().get(a.i(1) as usize)).unwrap_or(0.0) as i32));
        "JSONArray.put(I)" => |a| { a.array().push(boxed(Int(a.i(1)))); Ok(a.me()) }; "JSONArray.put(J)" => |a| { a.array().push(boxed(Long(a.v[1].l()))); Ok(a.me()) }; "JSONArray.put(D)" => |a| { a.array().push(boxed(Double(a.v[1].d()))); Ok(a.me()) }; "JSONArray.put(Z)" => |a| { a.array().push(boxed(Bool(a.i(1) != 0))); Ok(a.me()) }; "JSONArray.put(o)" => |a| { a.array().push(a.v[1].clone()); Ok(a.me()) };
        "JSONArray.put(Io)" => |a| { let i = a.i(1) as usize; let l = a.array(); while l.len() <= i { l.push(NULL) } l[i] = a.v[2].clone(); Ok(a.me()) };

        "File.<init>(s)" => |a| { let p = a.s(1).to_string(); a.set(File(p)) }; "File.<init>(os)" => |a| { let p = format!("{}/{}", guest(&a.v[1]).trim_end_matches('/'), a.s(2).trim_matches('/')); a.set(File(p)) }; "File.<init>(ss)" => |a| { let p = format!("{}/{}", a.s(1).trim_end_matches('/'), a.s(2).trim_matches('/')); a.set(File(p)) };
        "File.createTempFile" => |a| { static N: std::sync::atomic::AtomicU32 = std::sync::atomic::AtomicU32::new(0); let p = format!("{}/{}{}{}{}", guest(&a.v[2]), a.s(0), std::process::id(), N.fetch_add(1, std::sync::atomic::Ordering::SeqCst), a.s(1)); std::fs::File::create(host(&p)?).map_err(io)?; Ok(file(p)) };
        "File.delete" => |a| { let p = path(&a.v[0])?; Ok(V::bool(if p.is_dir() { std::fs::remove_dir(p) } else { std::fs::remove_file(p) }.is_ok())) }; "File.exists" => |a| Ok(V::bool(meta(&a.v[0]).is_some())); "File.isDirectory" => |a| Ok(V::bool(meta(&a.v[0]).is_some_and(|m| m.is_dir()))); "File.isFile" => |a| Ok(V::bool(meta(&a.v[0]).is_some_and(|m| m.is_file())));
        "File.length" => |a| Ok(V::long(meta(&a.v[0]).map(|m| m.len()).unwrap_or(0) as i64)); "File.lastModified" => |a| Ok(V::long(meta(&a.v[0]).and_then(|m| m.modified().ok()).and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok()).map(|d| d.as_millis()).unwrap_or(0) as i64));
        "File.getAbsolutePath" => |a| Ok(string(guest(&a.v[0]))); "File.getPath" => |a| Ok(string(guest(&a.v[0]))); "File.getName" => |a| Ok(string(guest(&a.v[0]).rsplit('/').next().unwrap())); "File.getCanonicalFile" => |a| Ok(file(clean(guest(&a.v[0]))));
        "File.getParentFile" => |a| Ok(guest(&a.v[0]).rsplit_once('/').map(|(p, _)| file(p.into())).unwrap_or(NULL)); "File.mkdir" => |a| Ok(V::bool(std::fs::create_dir(path(&a.v[0])?).is_ok())); "File.mkdirs" => |a| { let p = path(&a.v[0])?; Ok(V::bool(!p.exists() && std::fs::create_dir_all(p).is_ok())) };
        "File.renameTo" => |a| Ok(V::bool(std::fs::rename(path(&a.v[0])?, path(&a.v[1])?).is_ok()));
        "File.list" => |a| Ok(filtered(a)?.map(strings).unwrap_or(NULL)); "File.listFiles" => |a| { let p = guest(&a.v[0]).trim_end_matches('/').to_string(); Ok(filtered(a)?.map(|n| dex::object("[Ljava/io/File;", Objects(n.iter().map(|x| file(format!("{p}/{x}"))).collect()))).unwrap_or(NULL)) };

        "FileInputStream.<init>" => |a| { let f = std::fs::File::open(path(&a.v[1])?).map_err(io)?; a.set(In(Box::new(std::io::BufReader::new(f)))) }; "BufferedInputStream.<init>" => |a| a.set(Wrap(a.v[1].clone())); "DataInputStream.<init>" => |a| a.set(Wrap(a.v[1].clone()));
        "InputStream.close" => |a| close(a); "InputStream.read()" => |a| { let mut b = [0]; Ok(V::int(if input(&a.v[0]).read(&mut b).map_err(io)? == 1 { b[0] as i32 } else { -1 })) };
        "InputStream.read([B)" => |a| { let b = a.bytes(1); let n = input(&a.v[0]).read(b).map_err(io)?; Ok(V::int(if n == 0 && !b.is_empty() { -1 } else { n as i32 })) }; "InputStream.read([BII)" => |a| { let b = a.part(1); let n = input(&a.v[0]).read(b).map_err(io)?; Ok(V::int(if n == 0 && !b.is_empty() { -1 } else { n as i32 })) };
        "DataInputStream.readFully([B)" => |a| input(&a.v[0]).read_exact(a.bytes(1)).map(|_| NULL).map_err(|_| throw("java/io/EOFException", "")); "DataInputStream.readFully([BII)" => |a| input(&a.v[0]).read_exact(a.part(1)).map(|_| NULL).map_err(|_| throw("java/io/EOFException", ""));
        "InputStreamReader.<init>" => |a| a.set(Wrap(a.v[1].clone())); "FileReader.<init>" => |a| { let p = if a.method.ends_with("(s)") { a.s(1).to_string() } else { guest(&a.v[1]).to_string() }; let f = std::fs::File::open(host(&p)?).map_err(io)?; a.set(In(Box::new(f))) };
        "BufferedReader.<init>" => |a| { let b = read_all(&a.v[1])?; a.set(Lines(b, 0)) }; "Reader.close" => |a| Ok(NULL);
        "BufferedReader.readLine" => |a| { let Lines(b, p) = a.d() else { return Err(throw("java/io/IOException", "Stream closed")) }; if *p >= b.len() { return Ok(NULL); } let e = b[*p..].iter().position(|c| *c == 10).map(|i| i + *p).unwrap_or(b.len()); let l = &b[*p..e]; *p = e + 1; Ok(string(&String::from_utf8_lossy(l.strip_suffix(b"\r").unwrap_or(l)))) };
        "FileOutputStream.<init>" => |a| { let f = std::fs::File::create(path(&a.v[1])?).map_err(io)?; a.set(Out(self::Out::File(f))) }; "FileOutputStream.getFD" => |a| Ok(dex::object("Ljava/io/FileDescriptor;", Wrap(a.me()))); "FileDescriptor.sync" => |a| { if let Wrap(V::O(o)) = a.d() { if let Out(self::Out::File(f)) = o.data() { let _ = f.sync_all(); } } Ok(NULL) };
        "BufferedOutputStream.<init>" => |a| a.set(Wrap(a.v[1].clone())); "ByteArrayOutputStream.<init>" => |a| Ok(NULL); "ByteArrayOutputStream.toByteArray" => |a| { let Out(self::Out::Mem(b)) = a.d() else { panic!() }; Ok(bytes(b.clone())) }; "ByteArrayOutputStream.toString" => |a| { let Out(self::Out::Mem(b)) = a.d() else { panic!() }; Ok(string(&String::from_utf8_lossy(b))) };
        "OutputStream.write(I)" => |a| { write(&a.v[0], &[a.i(1) as u8])?; Ok(NULL) }; "OutputStream.write([B)" => |a| { write(&a.v[0], a.bytes(1))?; Ok(NULL) }; "OutputStream.write([BII)" => |a| { write(&a.v[0], a.part(1))?; Ok(NULL) }; "OutputStream.flush" => |a| Ok(NULL); "OutputStream.close" => |a| close(a);
        "FileWriter.<init>" => |a| { let f = std::fs::File::create(path(&a.v[1])?).map_err(io)?; a.set(Out(self::Out::File(f))) }; "Writer.write" => |a| { write(&a.v[0], a.s(1).as_bytes())?; Ok(NULL) }; "Writer.close" => |a| close(a);

        "ZipFile.<init>" => |a| { let z = zip::Archive::open(&path(&a.v[1])?).map_err(io)?; a.set(Archive(Some(z))) }; "ZipFile.close" => |a| a.set(Archive(None)); "ZipFile.size" => |a| { let Archive(Some(z)) = a.d() else { panic!() }; Ok(V::int(z.entries.len() as i32)) };
        "ZipFile.entries" => |a| { let Archive(Some(z)) = a.d() else { panic!() }; Ok(iter(z.entries.iter().map(item))) }; "ZipFile.getEntry" => |a| { let Archive(Some(z)) = a.d() else { panic!() }; Ok(z.find(a.s(1)).map(item).unwrap_or(NULL)) };
        "ZipFile.getInputStream" => |a| { let V::O(o) = &a.v[1] else { return Err(npe("entry")) }; let Item(e) = o.data() else { panic!() }; let Archive(Some(z)) = a.d() else { return Err(throw("java/lang/IllegalStateException", "zip file closed")) }; match z.find(&e.name) { Some(e) => Ok(dex::object("Ljava/io/InputStream;", In(z.stream(e).map_err(io)?))), None => Ok(NULL) } };
        "ZipEntry.<init>" => |a| { let n = a.s(1).to_string(); a.set(Item(ZipItem { name: n, size: -1, crc: 0 })) }; "ZipEntry.getName" => |a| Ok(string(&a.item().name)); "ZipEntry.getSize" => |a| Ok(V::long(a.item().size)); "ZipEntry.getCrc" => |a| Ok(V::long(a.item().crc as i64)); "ZipEntry.isDirectory" => |a| Ok(V::bool(a.item().name.ends_with('/')));
        "ZipOutputStream.<init>" => |a| a.set(Out(self::Out::Zip(Default::default(), a.v[1].clone()))); "ZipOutputStream.putNextEntry" => |a| { let V::O(o) = &a.v[1] else { return Err(npe("entry")) }; let Item(e) = o.data() else { panic!() }; let Out(self::Out::Zip(z, _)) = a.d() else { panic!() }; z.begin(&e.name); Ok(NULL) }; "ZipOutputStream.closeEntry" => |a| { let Out(self::Out::Zip(z, _)) = a.d() else { panic!() }; z.end(); Ok(NULL) };
        "CRC32.<init>" => |a| Ok(NULL); "CRC32.update" => |a| { let p = a.part(1); let Crc(c) = a.d() else { panic!() }; *c = zip::crc(*c, p); Ok(NULL) }; "CRC32.getValue" => |a| { let Crc(c) = a.d() else { panic!() }; Ok(V::long(*c as i64)) };
        "URLDecoder.decode" => |a| { let s = a.s(0).as_bytes(); let (mut o, mut i) = (Vec::with_capacity(s.len()), 0); while i < s.len() { match s[i] { b'+' => o.push(b' '), b'%' => { let h = s.get(i + 1..i + 3).and_then(|h| std::str::from_utf8(h).ok()).and_then(|h| u8::from_str_radix(h, 16).ok()).ok_or_else(|| throw("java/lang/IllegalArgumentException", "Illegal escape"))?; o.push(h); i += 2 } c => o.push(c) } i += 1 } Ok(string(&String::from_utf8_lossy(&o))) };
        "Base64.encodeToString" => |a| { let (b, mut o) = (a.bytes(0), String::new()); const T: &[u8] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"; for (n, c) in b.chunks(3).enumerate() { if n > 0 && n % 19 == 0 && a.i(1) & 2 == 0 { o.push('\n') } let v = (c[0] as u32) << 16 | (*c.get(1).unwrap_or(&0) as u32) << 8 | *c.get(2).unwrap_or(&0) as u32; for k in 0..4 { o.push(if k <= c.len() { T[(v >> (18 - k * 6) & 63) as usize] as char } else { '=' }) } } if a.i(1) & 2 == 0 { o.push('\n') } Ok(string(&o)) };

        "Thread.<init>" => |a| a.set(Thread(a.v[1].clone())); "Thread.setDaemon" => |a| Ok(NULL); "Thread.sleep" => |a| { let n = a.v[0].l() as u64; dex::outside(|| std::thread::sleep(std::time::Duration::from_millis(n))); Ok(NULL) };
        "Thread.start" => |a| { let Thread(r) = a.d() else { panic!() }; let r = r.clone(); std::thread::Builder::new().stack_size(1 << 20).spawn(move || dex::inside(|| if let Err(e) = dex::call_on(&r, "run()", &[]) { crate::log!("server thread ended: {}", text(&e)) })).expect("thread"); Ok(NULL) };
        "InetAddress.getByName" => |a| Ok(dex::object("Ljava/net/InetAddress;", Nothing)); "ServerSocket.<init>" => |a| Ok(NULL); "ServerSocket.isClosed" => |a| Ok(V::bool(false));
        "ServerSocket.accept" => |a| { let c = dex::outside(|| { let mut q = QUEUE.lock().unwrap(); loop { if let Some(c) = q.pop_front() { break c } q = ARRIVED.wait(q).unwrap() } }); Ok(dex::object("Ljava/net/Socket;", Socket(c))) };
        "Socket.close" => |a| close(a); "Socket.setSoTimeout" => |a| Ok(NULL); "Socket.getInputStream" => |a| { let Socket(c) = a.d() else { panic!() }; let r = std::mem::take(&mut *c.request.lock().unwrap()); Ok(dex::object("Ljava/io/InputStream;", In(Box::new(std::io::Cursor::new(r))))) }; "Socket.getOutputStream" => |a| { let Socket(c) = a.d() else { panic!() }; Ok(dex::object("Ljava/io/OutputStream;", Out(self::Out::Socket(c.clone())))) };

        "Log.i" => |a| log(a); "Log.w" => |a| log(a); "Log.e" => |a| log(a); "Log.d" => |a| log(a);
        "Context.getApplicationContext" => |a| Ok(a.me()); "Context.getAssets" => |a| Ok(dex::object("Landroid/content/res/AssetManager;", Nothing)); "Context.getFilesDir" => |a| Ok(file(crate::FILES.into())); "Context.getPackageName" => |a| Ok(string("com.atari.mobile.rct4m")); "Context.getSharedPreferences" => |a| Ok(dex::object("Landroid/content/SharedPreferences;", Nothing));
        "AssetManager.open" => |a| crate::assets::stream(a.s(1)).map(|s| dex::object("Ljava/io/InputStream;", In(s))).ok_or_else(|| throw("java/io/FileNotFoundException", a.s(1))); "AssetManager.list" => |a| Ok(strings(crate::assets::list(a.s(1))));
        "Os.setenv" => |a| Ok(NULL); "Os.symlink" => |a| { let to = a.s(1); let from = if a.s(0).starts_with('/') { a.s(0).to_string() } else { format!("{}/{}", to.rsplit_once('/').map(|p| p.0).unwrap_or(""), a.s(0)) }; std::fs::hard_link(host(&clean(&from))?, host(to)?).map(|_| NULL).map_err(|e| throw("android/system/ErrnoException", &e.to_string())) };
        "SharedPreferences.contains" => |a| Ok(V::bool(prefs::has(a.s(1)))); "SharedPreferences.edit" => |a| Ok(dex::object("Landroid/content/SharedPreferences$Editor;", Editor(Vec::new()))); "SharedPreferences.getString" => |a| Ok(match prefs::get(a.s(1)) { Some(Pref::Str(s)) => string(&s), _ => a.v[2].clone() });
        "SharedPreferences.getBoolean" => |a| Ok(match prefs::get(a.s(1)) { Some(Pref::Bool(b)) => V::bool(b), _ => a.v[2].clone() }); "SharedPreferences.getLong" => |a| Ok(match prefs::get(a.s(1)) { Some(Pref::Long(b)) => V::long(b), _ => a.v[2].clone() }); "SharedPreferences.getInt" => |a| Ok(match prefs::get(a.s(1)) { Some(Pref::Int(b)) => V::int(b), _ => a.v[2].clone() });
        "SharedPreferences$Editor.commit" => |a| { let Editor(e) = a.d() else { panic!() }; Ok(V::bool(prefs::commit(e, false))) }; "SharedPreferences$Editor.apply" => |a| { let Editor(e) = a.d() else { panic!() }; prefs::commit(e, false); Ok(NULL) };
        "SharedPreferences$Editor.putString" => |a| { let v = Pref::Str(a.s(2).into()); a.edit(Some(v)) }; "SharedPreferences$Editor.putBoolean" => |a| a.edit(Some(Pref::Bool(a.i(2) != 0))); "SharedPreferences$Editor.putLong" => |a| a.edit(Some(Pref::Long(a.v[2].l()))); "SharedPreferences$Editor.putInt" => |a| a.edit(Some(Pref::Int(a.i(2)))); "SharedPreferences$Editor.remove" => |a| a.edit(None);
        "ParkMusic.start" => |a| Ok(NULL); "ParkMusic.ready" => |a| { crate::music::READY.store(true, std::sync::atomic::Ordering::SeqCst); Ok(NULL) };
    }
    t
}

#[cfg(test)]
mod tests {
    use super::*;
    fn call(name: &str, v: &[V]) -> V { match hosts()[name](&mut Args { v, method: "" }) { Ok(v) => v, Err(_) => panic!("{name} threw") } }
    fn new(class: &'static str) -> V { dex::object(class, fresh(class, false)) }
    #[test]
    fn maps_copy_and_sort() {
        let sorted = new("Ljava/util/TreeMap;");
        for n in [10, 9, 100, -1] { call("Map.put", &[sorted.clone(), boxed(Int(n)), string(&format!("v{n}"))]); }
        assert_eq!(items(&call("Map.values", &[sorted.clone()])).iter().map(text).collect::<Vec<_>>(), ["v-1", "v9", "v10", "v100"]);
        assert_eq!(text(&call("Map.get", &[sorted.clone(), boxed(Int(100))])), "v100");
        let copy = new("Ljava/util/HashMap;");
        call("HashMap.<init>(o)", &[copy.clone(), sorted.clone()]);
        call("Map.put", &[copy.clone(), string("10"), string("text")]);
        assert_eq!((call("Map.size", &[copy.clone()]).i(), call("Map.size", &[sorted.clone()]).i()), (5, 4));
        assert_eq!(text(&call("Map.get", &[copy, boxed(Int(10))])), "v10");
        let names = new("Ljava/util/TreeMap;");
        for n in ["b", "10", "9", "a"] { call("Map.put", &[names.clone(), string(n), NULL]); }
        assert_eq!(items(&call("Map.keySet", &[names.clone()])).iter().map(text).collect::<Vec<_>>(), ["10", "9", "a", "b"]);
        let queue = new("Ljava/util/ArrayDeque;");
        call("ArrayDeque.<init>(o)", &[queue.clone(), call("Map.keySet", &[names])]);
        assert_eq!(items(&queue).len(), 4);
    }
}
