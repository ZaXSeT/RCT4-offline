//! Sound output through the Windows wave interface.
use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, Ordering::SeqCst};

#[repr(C)] struct Format { tag: u16, channels: u16, rate: u32, bytes: u32, block: u16, bits: u16, extra: u16 }
#[repr(C)] struct Header { data: *const u8, len: u32, recorded: u32, user: usize, flags: u32, loops: u32, next: usize, reserved: usize }
#[link(name = "winmm")]
extern "system" {
    fn waveOutOpen(h: *mut usize, id: u32, f: *const Format, cb: usize, inst: usize, flags: u32) -> u32;
    fn waveOutPrepareHeader(h: usize, p: *mut Header, n: u32) -> u32;
    fn waveOutUnprepareHeader(h: usize, p: *mut Header, n: u32) -> u32;
    fn waveOutWrite(h: usize, p: *mut Header, n: u32) -> u32;
    fn waveOutReset(h: usize) -> u32;
    fn waveOutPause(h: usize) -> u32;
    fn waveOutRestart(h: usize) -> u32;
    fn waveOutClose(h: usize) -> u32;
}
struct Block { data: Vec<u8>, head: Box<Header> }
struct State { wave: usize, blocks: Vec<Block> }
unsafe impl Send for State {}
/// One output stream. write() waits while enough sound is queued, which paces the mixer.
pub struct Track { state: Mutex<State>, block: usize, count: usize, rate: u32, silent: AtomicBool }
const SIZE: u32 = std::mem::size_of::<Header>() as u32;
fn channels(config: i32) -> u16 { if config == 4 || config == 2 { 1 } else { 2 } }
pub fn minimum(rate: i32, config: i32) -> i32 { rate / 50 * 2 * channels(config) as i32 }
impl Track {
    /// The stream Android's AudioTrack constructor asks for.
    pub fn new(rate: u32, config: i32) -> Track { Self::with(rate, channels(config), 20) }
    /// Four blocks of the given length are queued.
    pub fn with(rate: u32, ch: u16, block_ms: u32) -> Track {
        let f = Format { tag: 1, channels: ch, rate, bytes: rate * 2 * ch as u32, block: 2 * ch, bits: 16, extra: 0 };
        let mut wave = 0;
        let r = unsafe { waveOutOpen(&mut wave, u32::MAX, &f, 0, 0, 0) };
        if r != 0 { crate::log!("sound output unavailable: {r}") }
        let block = (rate * block_ms / 1000 * 2 * ch as u32) as usize;
        Track { state: Mutex::new(State { wave, blocks: Vec::new() }), block, count: 4, rate: f.bytes, silent: AtomicBool::new(r != 0) }
    }
    pub fn play(&self) { let s = self.state.lock().unwrap(); if s.wave != 0 { unsafe { waveOutRestart(s.wave); } } }
    pub fn pause(&self) { let s = self.state.lock().unwrap(); if s.wave != 0 { unsafe { waveOutPause(s.wave); } } }
    pub fn stop(&self) { let s = self.state.lock().unwrap(); if s.wave != 0 { unsafe { waveOutReset(s.wave); } } }
    pub fn write(&self, mut d: &[u8]) {
        if self.silent.load(SeqCst) { std::thread::sleep(std::time::Duration::from_micros(d.len() as u64 * 1_000_000 / self.rate as u64)); return; }
        while !d.is_empty() {
            let mut s = self.state.lock().unwrap();
            let wave = s.wave;
            let free = if s.blocks.len() < self.count { s.blocks.push(Block { data: Vec::with_capacity(self.block), head: Box::new(unsafe { std::mem::zeroed() }) }); Some(s.blocks.len() - 1) } else { s.blocks.iter().position(|b| unsafe { std::ptr::read_volatile(&b.head.flags) } & 1 != 0) };
            let Some(i) = free else { drop(s); std::thread::sleep(std::time::Duration::from_millis(4)); continue };
            let b = &mut s.blocks[i];
            unsafe {
                if b.head.flags & 2 != 0 { waveOutUnprepareHeader(wave, &mut *b.head, SIZE); }
                let n = d.len().min(self.block);
                b.data.clear(); b.data.extend(&d[..n]); d = &d[n..];
                *b.head = Header { data: b.data.as_ptr(), len: n as u32, recorded: 0, user: 0, flags: 0, loops: 0, next: 0, reserved: 0 };
                waveOutPrepareHeader(wave, &mut *b.head, SIZE);
                if waveOutWrite(wave, &mut *b.head, SIZE) != 0 { self.silent.store(true, SeqCst); return; }
            }
        }
    }
}
impl Drop for Track { fn drop(&mut self) { let mut s = self.state.lock().unwrap(); if s.wave != 0 { unsafe { let w = s.wave; waveOutReset(w); for b in s.blocks.iter_mut() { waveOutUnprepareHeader(w, &mut *b.head, SIZE); } waveOutClose(w); } } } }
