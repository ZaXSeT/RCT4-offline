//! Park music. The track stays inside the player's game file and is decoded by Windows a little at a time.
use crate::{assets, audio::Track, prefs::{self, Pref}};
use std::io::Read;
use std::sync::atomic::{AtomicBool, Ordering::SeqCst};

const TRACK: &str = "Bundle/Tycoon/Music/rct_funky_disco_music_v5_128k.mp3";
/// Set by the server when the park is ready, and by the window while it is minimised.
pub static READY: AtomicBool = AtomicBool::new(false);
pub static HIDDEN: AtomicBool = AtomicBool::new(false);

#[repr(C, packed)] struct Mp3 { tag: u16, channels: u16, rate: u32, bytes: u32, align: u16, bits: u16, extra: u16, id: u16, flags: u32, block: u16, frames: u16, delay: u16 }
#[repr(C, packed)] struct Pcm { tag: u16, channels: u16, rate: u32, bytes: u32, align: u16, bits: u16, extra: u16 }
#[repr(C)] struct Header { size: u32, status: u32, user: usize, src: *const u8, src_len: u32, src_used: u32, src_user: usize, dst: *mut u8, dst_len: u32, dst_used: u32, dst_user: usize, driver: [u32; 15] }
/// The Windows audio codec interface. It is loaded only when music really plays.
struct Acm {
    open: extern "system" fn(*mut usize, usize, *const Mp3, *const Pcm, usize, usize, usize, u32) -> u32,
    prepare: extern "system" fn(usize, *mut Header, u32) -> u32,
    convert: extern "system" fn(usize, *mut Header, u32) -> u32,
}
fn codec() -> Option<Acm> {
    let f = |n| crate::gl::library(c"msacm32.dll", n);
    unsafe { Some(Acm { open: std::mem::transmute::<*const u8, _>(f(c"acmStreamOpen")?), prepare: std::mem::transmute::<*const u8, _>(f(c"acmStreamPrepareHeader")?), convert: std::mem::transmute::<*const u8, _>(f(c"acmStreamConvert")?) }) }
}
/// Channels, sample rate and bytes per second from the first frame header.
fn format(h: &[u8]) -> Option<(u16, u32, u32)> {
    if h.len() < 4 || h[0] != 0xff || h[1] & 0xfe != 0xfa { return None; }                 // MPEG 1 layer 3
    let rate = *[44100, 48000, 32000].get((h[2] >> 2 & 3) as usize)?;
    let kbps = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0][(h[2] >> 4) as usize];
    (kbps > 0).then_some((if h[3] >> 6 == 3 { 1 } else { 2 }, rate, kbps * 125))
}
fn volume() -> f32 { match prefs::get("MusicVolume") { Some(Pref::Float(v)) => v.clamp(0.0, 1.0), _ => 0.5 } }
fn silent() -> bool { !READY.load(SeqCst) || HIDDEN.load(SeqCst) || volume() <= 0.0 }
fn nap() { std::thread::sleep(std::time::Duration::from_millis(200)) }

pub fn start() { std::thread::Builder::new().stack_size(128 << 10).spawn(|| { while silent() { nap() } if let Err(e) = play() { crate::log!("music unavailable: {e}") } }).expect("thread"); }
fn play() -> Result<(), String> {
    let open = || assets::stream(TRACK).ok_or("the game file has no music track");
    let mut file = open()?;
    let mut head = [0; 4];
    file.read_exact(&mut head).map_err(|e| e.to_string())?;
    let (channels, rate, bytes) = format(&head).ok_or("unknown music format")?;
    let from = Mp3 { tag: 0x55, channels, rate, bytes, align: 1, bits: 0, extra: 12, id: 1, flags: 2, block: (bytes * 1152 / rate) as u16, frames: 1, delay: 1393 };
    let to = Pcm { tag: 1, channels, rate, bytes: rate * 2 * channels as u32, align: 2 * channels, bits: 16, extra: 0 };
    let codec = codec().ok_or("Windows has no audio codecs")?;
    let mut acm = 0;
    let r = (codec.open)(&mut acm, 0, &from, &to, 0, 0, 0, 4);
    if r != 0 { return Err(format!("Windows has no MP3 decoder ({r})")); }
    let out = Track::with(rate, channels, 100);
    crate::log!("park music: {rate} Hz, {channels} channels");
    let (src, dst) = (vec![0u8; 4096], vec![0u8; 4096 * rate as usize * 2 * channels as usize / bytes as usize + 16384]);
    let mut h = Header { size: std::mem::size_of::<Header>() as u32, status: 0, user: 0, src: src.as_ptr(), src_len: 4096, src_used: 0, src_user: 0, dst: dst.as_ptr() as *mut u8, dst_len: dst.len() as u32, dst_used: 0, dst_user: 0, driver: [0; 15] };
    (codec.prepare)(acm, &mut h, 0);
    let buffer = unsafe { std::slice::from_raw_parts_mut(src.as_ptr() as *mut u8, 4096) };
    buffer[..4].copy_from_slice(&head);
    let (mut have, mut first, mut playing) = (4usize, true, true);
    loop {
        if silent() { if playing { out.pause(); playing = false } nap(); continue }
        if !playing { out.play(); playing = true }
        let n = file.read(&mut buffer[have..]).map_err(|e| e.to_string())?;
        if n == 0 { file = open()?; first = true; have = 0; continue }       // the track loops
        have += n;
        h.src_len = have as u32; h.src_used = 0; h.dst_used = 0;
        let r = (codec.convert)(acm, &mut h, if first { 0x14 } else { 4 });
        first = false;
        if r != 0 { return Err(format!("decoder error {r}")); }
        let used = h.src_used as usize;
        if used == 0 && have == buffer.len() { have = 0; continue }
        buffer.copy_within(used..have, 0);
        have -= used;
        let pcm = unsafe { std::slice::from_raw_parts_mut(h.dst as *mut u8, h.dst_used as usize) };
        let v = (volume() * 256.0) as i32;
        for s in pcm.chunks_exact_mut(2) { let x = (i16::from_le_bytes([s[0], s[1]]) as i32 * v >> 8) as i16; s.copy_from_slice(&x.to_le_bytes()) }
        out.write(pcm);
    }
}
#[cfg(test)]
mod tests {
    #[test]
    fn frame_header() {
        assert_eq!(super::format(&[0xff, 0xfb, 0x90, 0x64]), Some((2, 44100, 16000)));
        assert_eq!(super::format(b"ID3\x03"), None);
        assert_eq!(std::mem::size_of::<super::Header>(), 128);
        assert_eq!(std::mem::size_of::<super::Mp3>(), 30);
    }
}
