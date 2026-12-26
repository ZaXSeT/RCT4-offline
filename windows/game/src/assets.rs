//! The player's own game file. It is read in place and never copied.
use crate::{files, prefs::{self, Pref}, zip::Archive};
use std::io::Read;
use std::sync::OnceLock;
static GAME: OnceLock<Archive> = OnceLock::new();
pub fn game() -> &'static Archive { GAME.get().unwrap() }
pub fn open(p: &std::path::Path) -> std::io::Result<()> { let a = Archive::open(p)?; let _ = GAME.set(a); Ok(()) }
pub fn stream(n: &str) -> Option<Box<dyn Read + Send>> { let g = game(); g.stream(g.find(&format!("assets/{n}"))?).ok() }
pub fn list(dir: &str) -> Vec<String> {
    let p = if dir.is_empty() { "assets/".into() } else { format!("assets/{}/", dir.trim_end_matches('/')) };
    let mut v: Vec<String> = game().entries.iter().filter_map(|e| e.name.strip_prefix(&p)).map(|r| r.split('/').next().unwrap().to_string()).collect();
    v.sort(); v.dedup(); v
}
/// What the Android version does on its first start: copy fonts, sounds and high-resolution packs out of the asset pack.
pub fn unpack(quality: &str, step: impl Fn(usize, usize)) -> std::io::Result<()> {
    let root = files::path(&format!("{}/Bundle/Tycoon", crate::FILES)).unwrap();
    const VERSION: Pref = Pref::Int(168);
    if prefs::get("expansion_version") == Some(VERSION) && root.join("Textures/buildings").is_dir() { return Ok(()); }
    let g = game();
    let pack = g.nested(g.find("assets/obb/main.168.obb").ok_or(std::io::Error::other("the game file has no asset pack"))?)?;
    let wanted: Vec<_> = pack.entries.iter().filter(|e| {
        let parts: Vec<&str> = e.name.split('/').collect();
        if e.name.ends_with('/') { return false; }
        if let Some(stem) = e.name.strip_suffix(".zip") { return match stem.rsplit('_').next().unwrap() { s @ ("low" | "medium" | "high") => s == quality, _ => true }; }
        parts.len() >= 2 && parts[parts.len() - 2] == "Fonts" || parts.contains(&"Sounds")
    }).collect();
    for (i, e) in wanted.iter().enumerate() {
        step(i, wanted.len());
        let to = root.join(&e.name);
        std::fs::create_dir_all(to.parent().unwrap())?;
        std::io::copy(&mut pack.stream(e)?, &mut std::fs::File::create(&to)?)?;
        if to.metadata()?.len() != e.size as u64 { return Err(std::io::Error::other(format!("{} is incomplete", e.name))); }
    }
    prefs::commit(&mut vec![("expansion_version".into(), Some(VERSION))], false);
    Ok(())
}
