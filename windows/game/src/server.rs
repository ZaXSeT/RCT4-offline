//! The park server. Its classes come from the player's game file and run inside this program.
use crate::{assets, dex, jlib};

/// Length of the first complete HTTP request in the buffer.
pub fn complete(b: &[u8]) -> Option<usize> {
    let h = b.windows(4).position(|w| w == b"\r\n\r\n")? + 4;
    let head = String::from_utf8_lossy(&b[..h]).to_ascii_lowercase();
    let n = head.lines().find_map(|l| l.strip_prefix("content-length:")).and_then(|v| v.trim().parse::<usize>().ok()).unwrap_or(0);
    (b.len() >= h + n).then_some(h + n)
}
pub fn handle(req: &[u8]) -> (Vec<u8>, bool) { (jlib::request(req.to_vec()), true) }

const MAIN: &str = "Lcom/atari/mobile/rct4m/OfflineServer;";
pub fn start() -> Result<(), String> {
    dex::init(jlib::hosts());
    let g = assets::game();
    let mut found = false;
    for e in g.entries.iter().filter(|e| e.name.starts_with("classes") && e.name.ends_with(".dex")).rev() {
        let d = g.bytes(e).map_err(|e| e.to_string())?;
        if !d.windows(MAIN.len()).any(|w| w == MAIN.as_bytes()) { continue }
        dex::load(d, |n| n.starts_with("Lcom/atari/mobile/rct4m/"));
        found = dex::class(MAIN).is_some();
        if found { break }
    }
    if !found { return Err("This is not an RCT4 Offline game file.".into()); }
    let context = dex::object("Landroid/content/Context;", jlib::Data::Nothing);
    dex::call(MAIN, "start(o)", &[context]).map(|_| ()).map_err(|e| jlib::text(&e))
}
