//! Finding the player's game file, and packing it with this program into one single EXE.
use crate::{window::{self, wide}, zip::Archive};
use std::io::{Error, Read, Result, Write};
use std::path::{Path, PathBuf};

#[link(name = "kernel32")]
extern "system" {
    fn BeginUpdateResourceW(n: *const u16, clear: i32) -> usize; fn UpdateResourceW(h: usize, kind: usize, name: usize, lang: u16, data: *const u8, n: u32) -> i32; fn EndUpdateResourceW(h: usize, discard: i32) -> i32;
}
const NEEDED: [&str; 3] = ["lib/armeabi/librct.so", "assets/obb/main.168.obb", "assets/park-audio.conf"];
/// The launcher icon in several sizes.
const ICONS: [&str; 5] = ["res/drawable-mdpi-v4/ic_launcher.png", "res/drawable-hdpi-v4/ic_launcher.png", "res/drawable-xhdpi-v4/ic_launcher.png", "res/drawable-xxhdpi-v4/ic_launcher.png", "res/drawable-xxxhdpi-v4/ic_launcher.png"];

pub fn valid(p: &Path) -> bool { Archive::open(p).is_ok_and(|a| NEEDED.iter().all(|n| a.find(n).is_some())) }
pub fn icon(a: &Archive, i: usize) -> Option<Vec<u8>> { a.find(ICONS[i]).and_then(|e| a.bytes(e).ok()) }

/// Order: the program itself, the file used last time, an APK in the same folder, then ask.
pub fn locate(home: &Path, args: &[String]) -> Option<PathBuf> {
    let me = std::env::current_exe().ok()?;
    if let Some(p) = args.iter().skip(1).find(|a| a.to_lowercase().ends_with(".apk")).map(PathBuf::from) { return accept(home, &me, p); }
    if valid(&me) { return Some(me); }
    let memory = home.join("game.txt");
    if let Some(p) = std::fs::read_to_string(&memory).ok().map(|s| PathBuf::from(s.trim())).filter(|p| valid(p)) { return Some(p); }
    let near = std::fs::read_dir(me.parent()?).ok()?.flatten().map(|e| e.path()).find(|p| p.extension().is_some_and(|x| x.eq_ignore_ascii_case("apk")) && valid(p));
    if let Some(p) = near { return Some(p); }
    accept(home, &me, choose()?)
}
fn accept(home: &Path, me: &Path, p: PathBuf) -> Option<PathBuf> {
    if !valid(&p) { window::message("This is not the RCT4 Offline game file.\n\nChoose the APK that the RCT4 Offline installer made from your own copy of the game."); return None; }
    let _ = std::fs::write(home.join("game.txt"), p.to_string_lossy().as_bytes());
    if window::ask("Make one single game file?\n\nYes: write \"RCT4 Offline Game.exe\" next to this program. It contains your game and needs no other file.\nNo: only play, and keep using the APK where it is.") {
        let to = me.with_file_name("RCT4 Offline Game.exe");
        match pack(me, &p, &to) { Ok(()) => { window::inform(&format!("Done. From now on, start this file:\n\n{}", to.display())); return Some(to); } Err(e) => window::message(&format!("The single game file could not be written.\n\n{e}")) }
    }
    Some(p)
}
/// Write a copy of this program followed by the game file. A zip archive is read from its end, so both work as one file.
pub fn pack(me: &Path, game: &Path, to: &Path) -> Result<()> {
    if !valid(game) { return Err(Error::other("not the RCT4 Offline game file")); }
    let old = Archive::open(me).map(|a| a.start).unwrap_or(u64::MAX);
    let temp = to.with_extension("part");
    let r = (|| {
        std::io::copy(&mut std::fs::File::open(me)?.take(old), &mut std::fs::File::create(&temp)?)?;
        let a = Archive::open(game)?;
        set_icon(&temp, &a);
        let mut from = std::fs::File::open(game)?;
        std::io::Seek::seek(&mut from, std::io::SeekFrom::Start(a.start))?;
        let mut out = std::fs::OpenOptions::new().append(true).open(&temp)?;
        std::io::copy(&mut from, &mut out)?;
        out.flush()?;
        drop(out);
        Archive::relocate(&temp)?;
        if !valid(&temp) { return Err(Error::other("the new file failed its check")); }
        std::fs::rename(&temp, to)
    })();
    if r.is_err() { let _ = std::fs::remove_file(&temp); }
    r
}
fn set_icon(exe: &Path, a: &Archive) {
    let (mut dir, mut images) = (vec![0u8, 0, 1, 0], Vec::new());
    for i in 0..ICONS.len() { if let Some(d) = icon(a, i).filter(|d| d.len() > 24) { images.push(d) } }
    dir.extend((images.len() as u16).to_le_bytes());
    for (i, d) in images.iter().enumerate() { dir.extend([d[19], d[23], 0, 0, 1, 0, 32, 0]); dir.extend((d.len() as u32).to_le_bytes()); dir.extend((i as u16 + 1).to_le_bytes()) }
    unsafe {
        let h = BeginUpdateResourceW(wide(&exe.to_string_lossy()).as_ptr(), 0);
        if h == 0 || images.is_empty() { return; }
        for (i, d) in images.iter().enumerate() { UpdateResourceW(h, 3, i + 1, 0, d.as_ptr(), d.len() as u32); }
        UpdateResourceW(h, 14, 1, 0, dir.as_ptr(), dir.len() as u32);
        EndUpdateResourceW(h, 0);
    }
}
/// Put a park from a private backup file into the save folder. The previous park moves to a folder of its own.
pub fn import(home: &Path, from: &Path) -> std::result::Result<(), String> {
    use crate::{dex::V, jlib::{self, Data}};
    let text = std::fs::read_to_string(from).map_err(|e| e.to_string())?;
    let part = |v: &V, k: &str| -> Option<V> { let V::O(o) = v else { return None }; let Data::Json(m) = o.data() else { return None }; m.get(k).cloned() };
    let all = crate::json::parse(&text)?;
    let park = part(&all, "park").or_else(|| part(&all, "home").and_then(|h| part(&h, "park"))).ok_or("This is not a park backup.")?;
    let player = part(&park, "player_data").ok_or("The backup has no player data.")?;
    if part(&park, "buildings_data").is_none() || part(&player, "money").is_none() { return Err("The backup is incomplete.".into()); }
    if let V::O(o) = &park { if let Data::Json(m) = o.data() { m.remove("player_data"); m.remove("sync_timestamp"); } }
    let e = |e: std::io::Error| e.to_string();
    let old = home.join(format!("old-park-{}", crate::libc::now().as_secs()));
    std::fs::create_dir_all(home.join("files")).map_err(e)?;
    let mut moved: Vec<PathBuf> = std::fs::read_dir(home.join("files")).map_err(e)?.flatten().map(|f| f.path()).filter(|p| p.file_name().is_some_and(|n| n.to_string_lossy().starts_with("rct4m"))).collect();
    if home.join("shared_prefs").is_dir() { moved.push(home.join("shared_prefs")) }
    if !moved.is_empty() { std::fs::create_dir_all(&old).map_err(e)?; }
    for p in moved { std::fs::rename(&p, old.join(p.file_name().unwrap())).map_err(e)?; }
    std::fs::write(home.join("files/rct4m_park_1.json"), jlib::text(&park)).map_err(e)?;
    std::fs::write(home.join("files/rct4m_state_1.txt"), jlib::text(&player)).map_err(e)
}
#[repr(C)] struct OpenFile { size: u32, owner: usize, inst: usize, filter: *const u16, custom: usize, custom_n: u32, index: u32, file: *mut u16, file_n: u32, title: usize, title_n: u32, dir: usize, caption: *const u16, flags: u32, rest: [usize; 6] }
fn choose() -> Option<PathBuf> {
    let f: extern "system" fn(*mut OpenFile) -> i32 = unsafe { std::mem::transmute(crate::gl::library(c"comdlg32.dll", c"GetOpenFileNameW")?) };
    let (mut b, filter, caption) = (vec![0u16; 2048], wide("RCT4 Offline game (*.apk)\0*.apk\0"), wide("Choose your RCT4 Offline APK"));
    let mut o: OpenFile = unsafe { std::mem::zeroed() };
    o.size = std::mem::size_of::<OpenFile>() as u32; o.filter = filter.as_ptr(); o.file = b.as_mut_ptr(); o.file_n = 2048; o.caption = caption.as_ptr(); o.flags = 0x0008_1804;
    if f(&mut o) == 0 { return None; }
    b.truncate(b.iter().position(|c| *c == 0).unwrap_or(0));
    Some(PathBuf::from(String::from_utf16_lossy(&b)))
}
#[cfg(test)]
mod tests {
    #[test]
    fn dialog_structure() { assert_eq!(std::mem::size_of::<super::OpenFile>(), 152); }
    #[test]
    fn park_import() {
        let home = std::env::temp_dir().join(format!("rct4-import-{}", std::process::id()));
        std::fs::create_dir_all(home.join("files")).unwrap();
        std::fs::create_dir_all(home.join("shared_prefs")).unwrap();
        std::fs::write(home.join("files/rct4m_state_1.txt"), "old").unwrap();
        let f = home.join("backup.json");
        std::fs::write(&f, r#"{"format":1,"park":{"player_data":{"money":1125881,"level":84,"rate":1.5},"sync_timestamp":5,"buildings_data":[{"id":"road_1_0"}]}}"#).unwrap();
        super::import(&home, &f).unwrap();
        assert_eq!(std::fs::read_to_string(home.join("files/rct4m_state_1.txt")).unwrap(), r#"{"money":1125881,"level":84,"rate":1.5}"#);
        assert_eq!(std::fs::read_to_string(home.join("files/rct4m_park_1.json")).unwrap(), r#"{"buildings_data":[{"id":"road_1_0"}]}"#);
        assert!(!home.join("shared_prefs").exists());
        std::fs::write(&f, r#"{"format":1,"park":{"player_data":{}}}"#).unwrap();
        assert!(super::import(&home, &f).is_err() && home.join("files/rct4m_state_1.txt").exists());
        std::fs::remove_dir_all(home).unwrap();
    }
}
