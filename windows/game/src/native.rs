//! Soft-float helpers of the game library done by the host processor, and a check that both agree.
use crate::{elf, jit::{self, Ctx, Jit}, mem};

// r0..r3 lie next to each other in the context, so a double is one 64-bit load.
const SS: u8 = 0xf3;
const SD: u8 = 0xf2;
fn arith(j: &mut Jit, p: u8, op: u8, a: u8, b: u8) { j.b(&[p, 0x0f, 0x10, 0x43, a, p, 0x0f, op, 0x43, b, p, 0x0f, 0x11, 0x43, 0]) }
fn compare(j: &mut Jit, double: bool, a: u8, b: u8, set: &[u8]) {
    j.b(&[if double { SD } else { SS }, 0x0f, 0x10, 0x43, a]);
    if double { j.b(&[0x66]) }
    j.b(&[0x0f, 0x2e, 0x43, b]);
    j.b(set);
    j.b(&[0x0f, 0xb6, 0xc0, 0x89, 0x03]);
}
const ABOVE: &[u8] = &[0x0f, 0x97, 0xc0];
const ABOVE_EQ: &[u8] = &[0x0f, 0x93, 0xc0];
const EQUAL: &[u8] = &[0x0f, 0x9b, 0xc0, 0x0f, 0x94, 0xc1, 0x20, 0xc8];
const PARITY: &[u8] = &[0x0f, 0x9a, 0xc0];
extern "win64" fn slow_f2i(c: *mut Ctx) { let c = unsafe { &mut *c }; c.r[0] = f32::from_bits(c.r[0]) as i32 as u32 }
extern "win64" fn slow_f2u(c: *mut Ctx) { let c = unsafe { &mut *c }; c.r[0] = f32::from_bits(c.r[0]) as u32 }
fn double(c: &Ctx) -> f64 { f64::from_bits(c.r[0] as u64 | (c.r[1] as u64) << 32) }
extern "win64" fn slow_d2i(c: *mut Ctx) { let c = unsafe { &mut *c }; c.r[0] = double(c) as i32 as u32 }
extern "win64" fn slow_d2u(c: *mut Ctx) { let c = unsafe { &mut *c }; c.r[0] = double(c) as u32 }
fn to_int(j: &mut Jit, p: u8, f: extern "win64" fn(*mut Ctx)) {
    j.b(&[p, 0x0f, 0x2c, 0x43, 0, 0x3d]); j.d(0x8000_0000);
    let slow = j.skip(4);
    j.b(&[0x89, 0x03, 0xeb, 15]); j.land(slow); j.b(&[0x48, 0x89, 0xd9]); j.call_host(f as *const () as u64);
}
fn to_uint(j: &mut Jit, p: u8, f: extern "win64" fn(*mut Ctx)) {
    j.b(&[p, 0x48, 0x0f, 0x2c, 0x43, 0, 0x89, 0xc1, 0x48, 0x39, 0xc1]);      // rax as integer; does it fit 32 bits?
    let slow = j.skip(5);
    j.b(&[0x89, 0x03, 0xeb, 15]); j.land(slow); j.b(&[0x48, 0x89, 0xd9]); j.call_host(f as *const () as u64);
}
fn divide(j: &mut Jit, signed: bool, rest: bool) {
    if signed { j.b(&[0x48, 0x63, 0x03, 0x48, 0x63, 0x4b, 4, 0x48, 0x99]) } else { j.b(&[0x8b, 0x03, 0x8b, 0x4b, 4, 0x31, 0xd2]) }
    j.b(&[0x85, 0xc9]);
    let zero = j.skip(4);
    if signed { j.b(&[0x48, 0xf7, 0xf9]) } else { j.b(&[0xf7, 0xf1]) }
    j.b(&[0x89, 0x03]);
    if rest { j.b(&[0x89, 0x53, 4]) }
    j.b(&[0xeb, 6]); j.land(zero); j.b(&[0xc7, 0x03, 0, 0, 0, 0]);
}

type Emit = fn(&mut Jit);
const TABLE: &[(&str, Emit)] = &[
    ("__aeabi_fadd", |j| arith(j, SS, 0x58, 0, 4)), ("__aeabi_fsub", |j| arith(j, SS, 0x5c, 0, 4)), ("__aeabi_frsub", |j| arith(j, SS, 0x5c, 4, 0)),
    ("__aeabi_fmul", |j| arith(j, SS, 0x59, 0, 4)), ("__aeabi_fdiv", |j| arith(j, SS, 0x5e, 0, 4)),
    ("__aeabi_dadd", |j| arith(j, SD, 0x58, 0, 8)), ("__aeabi_dsub", |j| arith(j, SD, 0x5c, 0, 8)), ("__aeabi_drsub", |j| arith(j, SD, 0x5c, 8, 0)),
    ("__aeabi_dmul", |j| arith(j, SD, 0x59, 0, 8)), ("__aeabi_ddiv", |j| arith(j, SD, 0x5e, 0, 8)),
    ("__aeabi_fcmpgt", |j| compare(j, false, 0, 4, ABOVE)), ("__aeabi_fcmpge", |j| compare(j, false, 0, 4, ABOVE_EQ)),
    ("__aeabi_fcmplt", |j| compare(j, false, 4, 0, ABOVE)), ("__aeabi_fcmple", |j| compare(j, false, 4, 0, ABOVE_EQ)),
    ("__aeabi_fcmpeq", |j| compare(j, false, 0, 4, EQUAL)), ("__aeabi_fcmpun", |j| compare(j, false, 0, 4, PARITY)),
    ("__aeabi_dcmpgt", |j| compare(j, true, 0, 8, ABOVE)), ("__aeabi_dcmpge", |j| compare(j, true, 0, 8, ABOVE_EQ)),
    ("__aeabi_dcmplt", |j| compare(j, true, 8, 0, ABOVE)), ("__aeabi_dcmple", |j| compare(j, true, 8, 0, ABOVE_EQ)),
    ("__aeabi_dcmpeq", |j| compare(j, true, 0, 8, EQUAL)), ("__aeabi_dcmpun", |j| compare(j, true, 0, 8, PARITY)),
    ("__aeabi_i2f", |j| j.b(&[0x0f, 0x57, 0xc0, SS, 0x0f, 0x2a, 0x03, SS, 0x0f, 0x11, 0x03])),
    ("__aeabi_i2d", |j| j.b(&[0x0f, 0x57, 0xc0, SD, 0x0f, 0x2a, 0x03, SD, 0x0f, 0x11, 0x03])),
    ("__aeabi_ui2f", |j| j.b(&[0x0f, 0x57, 0xc0, 0x8b, 0x03, SS, 0x48, 0x0f, 0x2a, 0xc0, SS, 0x0f, 0x11, 0x03])),
    ("__aeabi_ui2d", |j| j.b(&[0x0f, 0x57, 0xc0, 0x8b, 0x03, SD, 0x48, 0x0f, 0x2a, 0xc0, SD, 0x0f, 0x11, 0x03])),
    ("__aeabi_f2d", |j| j.b(&[0x0f, 0x57, 0xc0, SS, 0x0f, 0x5a, 0x03, SD, 0x0f, 0x11, 0x03])),
    ("__aeabi_d2f", |j| j.b(&[0x0f, 0x57, 0xc0, SD, 0x0f, 0x5a, 0x03, SS, 0x0f, 0x11, 0x03])),
    ("__aeabi_f2iz", |j| to_int(j, SS, slow_f2i)), ("__aeabi_d2iz", |j| to_int(j, SD, slow_d2i)),
    ("__aeabi_f2uiz", |j| to_uint(j, SS, slow_f2u)), ("__aeabi_d2uiz", |j| to_uint(j, SD, slow_d2u)),
    ("__aeabi_idiv", |j| divide(j, true, false)), ("__aeabi_uidiv", |j| divide(j, false, false)),
    ("__aeabi_idivmod", |j| divide(j, true, true)), ("__aeabi_uidivmod", |j| divide(j, false, true)),
    ("__aeabi_lmul", |j| j.b(&[0x48, 0x8b, 0x03, 0x48, 0x0f, 0xaf, 0x43, 8, 0x48, 0x89, 0x03])),
];
/// Small corrections of the engine's own code: address, expected bytes, new bytes. build.py makes the same changes in the
/// Android version, so a game file that already has them is left alone.
const PATCHES: &[(u32, &[u8], &[u8])] = &[
    // BuildingMover::TouchMove skips its tutorial question, so a new building can be dragged. Offline parks never finish
    // the tutorial. Other uses of the same question stay: they guard menus whose data the offline version lacks.
    (0x540acc, &[0xbf, 0xf7, 0x10, 0xfd, 0x00, 0x28], &[0xc0, 0x46, 0xc0, 0x46, 0x00, 0x28]),
    // MenuBarView::ChangeType leaves out the Cars button of a coaster. The offline configuration has no car or coaster
    // colours and the engine closes when it opens that panel without any.
    (0x5ad54a, &[0x24, 0xf6, 0xfb, 0xf9, 0xb3, 0x49], &[0x12, 0xae, 0x11, 0xaf, 0x2d, 0xe0]),
    // CQuestSystem::IsTutorialCompleted answers yes, so three goals run at once. Only the goal list asks this one.
    (0x519d70, &[0x08, 0xb5, 0xb5, 0xf6], &[0x01, 0x20, 0x70, 0x47]),
    // CQuestSystem::Update also counted hidden introductions as goals. The weights in AddQuest already limit the list.
    (0x51cc94, &[0x9b, 0x1a, 0x0b, 0x2b], &[0x9b, 0x1a, 0xff, 0x2b]),
    // CQuestSystem::LoadSavedQuests made the same mistake and left saved goals out. Its loop skips the active ones.
    (0x51c8e2, &[0x93, 0x42, 0x04, 0xd3], &[0x93, 0x42, 0x04, 0xe0]),
    // CDefaultQuest::LoadSavedData counts the loaded steps, so the window shows 1/2 again after a restart. It used to save
    // the same data back instead.
    (0x52b580, &[0x00, 0x2f, 0x05, 0xd0, 0x00, 0x28, 0x03, 0xd0, 0x03, 0x68, 0x39, 0x1c, 0xdb, 0x68, 0x98, 0x47, 0x2b, 0x68, 0x28, 0x1c, 0x5b, 0x6b, 0x98, 0x47],
        &[0x00, 0x2f, 0x09, 0xd0, 0x00, 0x28, 0x07, 0xd0, 0x04, 0x1c, 0x03, 0x68, 0x39, 0x1c, 0xdb, 0x68, 0x98, 0x47, 0x20, 0x1c, 0xea, 0xf7, 0xd4, 0xfe]),
    // CQuestSystem::CompleteQuest pays right after it has recorded the goal. The engine paid on OK, so closing the game
    // before that lost the reward. OK then finds nothing to pay. The replaced code reported to Google Play Games.
    (0x51a85e, &[0x1c, 0xf7, 0x1f, 0xff, 0x3f, 0xf0, 0x43, 0xfc, 0x31, 0x1c],
        &[0x13, 0xf7, 0xd5, 0xfa, 0x00, 0xf0, 0xab, 0xfc, 0x2d, 0xe0]),
];
pub fn install() {
    for (at, old, new) in PATCHES {
        let code = mem::slice(elf::BASE + at, old.len() as u32);
        if code == *old { code.copy_from_slice(new) } else if code != *new { crate::log!("engine code at {at:x} is unfamiliar and stays unchanged") }
    }
    for (n, f) in TABLE { let p = elf::lib().find(n); if p != 0 { jit::replace(p, *f) } }
}

/// Run the library's own ARM routines and the replacements on the same inputs. Returns the number of differences.
pub fn check(c: &mut Ctx) -> u32 {
    let mut seed = 0x9e37_79b9_7f4a_7c15u64;
    let mut next = move || { seed ^= seed << 13; seed ^= seed >> 7; seed ^= seed << 17; seed };
    const F: [u32; 14] = [0, 0x8000_0000, 0x3f80_0000, 0xbf80_0000, 0x7f80_0000, 0xff80_0000, 0x7fc0_0000, 1, 0x007f_ffff, 0x0080_0000, 0x7f7f_ffff, 0x4f00_0000, 0xcf00_0000, 0x4f80_0000];
    let mut inputs = Vec::new();
    for i in 0..60000u32 {
        let (a, b) = (next(), next());
        let near = |x: u64, y: u64| (x & 0x807f_ffff | (0x3f00_0000 + ((x >> 40 & 0x3f) << 23)) | y & 0) as u32;
        let dbl = |x: u64| if i % 3 == 0 { x } else { x & 0x800f_ffff_ffff_ffff | (1003 + (x >> 32 & 0x3f)) << 52 };
        inputs.push(if i < 196 { let (x, y) = (F[i as usize / 14], F[i as usize % 14]); ([x, y], (f32::from_bits(x) as f64).to_bits(), (f32::from_bits(y) as f64).to_bits()) }
            else { ([if i % 3 == 0 { a as u32 } else { near(a, 0) }, if i % 3 == 0 { b as u32 } else { near(b, 0) }], dbl(a), dbl(b)) });
    }
    let mut total = 0;
    for (n, emit) in TABLE {
        let at = elf::lib().find(n);
        if at == 0 { crate::log!("check: {n} is not in the library"); continue }
        let fast = jit::snippet(*emit);
        let (wide, wide_out) = (n.contains("_d") && !n.contains("div") || n.ends_with("ddiv") || n.contains("lmul"), matches!(*n, "__aeabi_i2d" | "__aeabi_ui2d" | "__aeabi_f2d" | "__aeabi_lmul") || n.contains("_dadd") || n.contains("_dsub") || n.contains("_drsub") || n.contains("_dmul") || n.contains("_ddiv") || n.contains("divmod"));
        let mut bad = 0;
        for (f, a, b) in &inputs {
            let args = if wide { [*a as u32, (*a >> 32) as u32, *b as u32, (*b >> 32) as u32] } else { [f[0], f[1], 0, 0] };
            if n.contains("div") && !n.contains("fdiv") && !n.contains("ddiv") && args[1] == 0 { continue }
            let x = (jit::call(c, at, &args), c.r[1]);
            let y = (jit::call(c, fast, &args), c.r[1]);
            let nan = |v: (u32, u32)| if wide_out { f64::from_bits(v.0 as u64 | (v.1 as u64) << 32).is_nan() } else { f32::from_bits(v.0).is_nan() };
            if x.0 != y.0 || wide_out && x.1 != y.1 {
                if nan(x) && nan(y) { continue }
                if bad < 3 { crate::log!("check: {n} {args:08x?} library {x:08x?} host {y:08x?}") }
                bad += 1;
            }
        }
        total += bad;
        if bad > 0 { crate::log!("check: {n} {bad} differences") }
    }
    // Larger routines with known results.
    let text = b"The quick brown fox jumps over the lazy dog";
    let (d, o) = (mem::alloc(4096), mem::alloc(128));
    mem::put(d, text);
    let hex = |p: u32, n: u32| mem::slice(p, n).iter().map(|b| format!("{b:02x}")).collect::<String>();
    for (n, len, want) in [("SHA256", 32, "d7a8fbb307d7809469ca9abcb0082e4f8d5651e46d3cdb762d02d0bf37c9e592"), ("SHA1", 20, "2fd4e1c67a2d28fced849ee1bb76e7391b93eb12"),
        ("SHA512", 64, "07e547d9586f6a73f73fbac0435ed76951218fb7d0c8d788a309d785436bbb642e93a252a954f23912547d1e8a3b5ed6e1bfd7097821233fa0538f3db854fee6")] {
        jit::call(c, elf::lib().find(n), &[d, text.len() as u32, o]);
        let got = hex(o, len);
        if got != want { crate::log!("check: {n} gave {got}"); total += 1 }
    }
    let data: Vec<u8> = (0..4000).map(|_| next() as u8).collect();
    mem::put(d, &data);
    let (mut a, mut b) = (1u32, 0u32);
    for x in &data { a = (a + *x as u32) % 65521; b = (b + a) % 65521 }
    if jit::call(c, elf::lib().find("adler32"), &[1, d, 4000]) != b << 16 | a { crate::log!("check: adler32 differs"); total += 1 }
    let crc = !data.iter().fold(!0u32, |c, x| (0..8).fold(c ^ *x as u32, |c, _| c >> 1 ^ 0xedb8_8320 & 0u32.wrapping_sub(c & 1)));
    if jit::call(c, elf::lib().find("crc32"), &[0, d, 4000]) != crc { crate::log!("check: crc32 differs"); total += 1 }
    mem::free(d); mem::free(o);
    crate::log!("check: {} routines, {} inputs each, {total} differences", TABLE.len() + 5, inputs.len());
    total
}
