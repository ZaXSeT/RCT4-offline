//! Checks that need no game file. `--check` compares the translator with the engine's own routines.
use crate::{abi::Va, fmt, jit::{self, Ctx}, json, jlib, libc, mem, threads};

extern "win64" fn triple(c: *mut Ctx) { let c = unsafe { &mut *c }; c.r[0] *= 3 }

/// Hand-assembled Thumb and ARM snippets with known results.
#[test]
fn translator() {
    mem::init();
    mem::map(jit::TABLE_BASE, 0x10000);
    jit::init();
    let mut c = threads::context(0);
    let mut at = jit::TABLE_BASE + 0x100;
    let mut thumb = |code: &[u16]| { let p = at; for h in code { mem::w16(at, *h); at += 2 } at = (at + 15) & !15; p | 1 };
    let sum = thumb(&[0x2100, 0x1809, 0x3801, 0xd1fc, 0x1c08, 0x4770]);                    // r0 + (r0 - 1) + ... + 1
    assert_eq!(jit::call(&mut c, sum, &[100]), 5050);
    let wide = thumb(&[0x1880, 0x4159, 0x4770]);                                           // adds, adc
    assert_eq!((jit::call(&mut c, wide, &[u32::MAX, 1, 1, 2]), c.r[1]), (0, 4));
    let (lsl, lsr, asr) = (thumb(&[0x4088, 0x4770]), thumb(&[0x40c8, 0x4770]), thumb(&[0x4108, 0x4770]));
    for n in [0u32, 1, 31, 32, 33, 64, 255] {
        let v = 0x8000_0003u32;
        assert_eq!(jit::call(&mut c, lsl, &[v, n]), if n > 31 { 0 } else { v << n }, "lsl {n}");
        assert_eq!(jit::call(&mut c, lsr, &[v, n]), if n > 31 { 0 } else { v >> n }, "lsr {n}");
        assert_eq!(jit::call(&mut c, asr, &[v, n]), (v as i32 >> n.min(31)) as u32, "asr {n}");
    }
    let less = thumb(&[0x4288, 0xdb01, 0x2000, 0x4770, 0x2001, 0x4770]);                   // signed r0 < r1
    for (a, b) in [(1i32, 2i32), (2, 1), (-1, 1), (i32::MIN, i32::MAX), (i32::MAX, i32::MIN), (5, 5)] { assert_eq!(jit::call(&mut c, less, &[a as u32, b as u32]) != 0, a < b, "{a} < {b}") }
    let store = thumb(&[0xf880, 0x1005, 0x7940, 0x4770]);                                  // strb.w r1,[r0,#5]; ldrb r0,[r0,#5]
    let p = mem::alloc(16);
    assert_eq!(jit::call(&mut c, store, &[p, 0x1ab]), 0xab);
    // Call a host function through r1 and add one: push {lr}; blx r1; adds r0,#1; pop {pc}
    let host = jit::stub("triple", triple);
    let calls = thumb(&[0xb500, 0x4788, 0x3001, 0xbd00]);
    assert_eq!(jit::call(&mut c, calls, &[14, host]), 43);
    let mut arm = |code: &[u32]| { at = (at + 3) & !3; let p = at; for w in code { mem::w32(at, *w); at += 4 } p };
    let scaled = arm(&[0xe080_0101, 0xe12f_ff1e]);                                         // add r0,r0,r1,lsl #2
    assert_eq!(jit::call(&mut c, scaled, &[1, 2]), 9);
    let zeros = arm(&[0xe16f_0f10, 0xe12f_ff1e]);
    for v in [0u32, 1, 0x00ff_0000, u32::MAX] { assert_eq!(jit::call(&mut c, zeros, &[v]), v.leading_zeros()) }
    let mls = arm(&[0xe060_0291, 0xe12f_ff1e]);
    assert_eq!(jit::call(&mut c, mls, &[10, 2, 3]), 4);
    let choose = arm(&[0xe350_0000, 0xb3a0_0001, 0xa3a0_0002, 0xe12f_ff1e]);               // cmp r0,#0; movlt r0,#1; movge r0,#2
    assert_eq!((jit::call(&mut c, choose, &[u32::MAX]), jit::call(&mut c, choose, &[0])), (1, 2));

    // The allocator keeps contents, reuses blocks and returns idle pages.
    let blocks: Vec<u32> = (0..60000u32).map(|i| { let p = mem::alloc(200 + i % 9); mem::w32(p, i); p }).collect();
    assert!(blocks.iter().enumerate().all(|(i, p)| mem::r32(*p) == i as u32 && p % 8 == 0));
    let grown = mem::realloc(blocks[7], 300_000);
    assert_eq!(mem::r32(grown), 7);
    mem::free(grown);
    for (i, p) in blocks.iter().enumerate() { if i != 7 { mem::free(*p) } }
    assert!(mem::trim());
    let p = mem::calloc(5000);
    assert!(mem::slice(p, 5000).iter().all(|b| *b == 0));

    // printf arguments in guest memory: 7, "park" and the double 2.5
    let (list, text) = (mem::alloc(64), mem::new_text("park"));
    let print = |f: &str| { mem::w32(list, 7); mem::w32(list + 4, text); mem::w64(list + 8, 2.5f64.to_bits()); String::from_utf8(fmt::printf(f.as_bytes(), &mut Va::List(list))).unwrap() };
    assert_eq!(print("%03d %-6s|%.2f"), "007 park  |2.50");
    assert_eq!(print("%x %.2s %g%%"), "7 pa 2.5%");
    let read = |s: &str, f: &str| { for i in 0..4 { mem::w32(list + i * 4, p + i * 16) } fmt::scanf(s.as_bytes(), f.as_bytes(), &mut Va::List(list)) };
    assert_eq!((read("12 ab 3.5", "%d %s %f"), mem::r32(p), mem::text(p + 16), f32::from_bits(mem::r32(p + 32))), (3, 12, "ab".into(), 3.5));
    assert_eq!(read("x", "%d"), 0);
}

#[test]
fn numbers() {
    for (v, c, p, want) in [(0.0001, b'g', None, "0.0001"), (1e10, b'g', None, "1e+10"), (123456.0, b'g', None, "123456"), (0.5, b'e', Some(2), "5.00e-01"), (1.0 / 3.0, b'f', Some(3), "0.333")] { assert_eq!(fmt::float(v, c, p, false), want) }
    assert_eq!(fmt::strtod(b"  -12.5e1x"), (-125.0, 9));
    assert_eq!((fmt::strtol(b"0x1fz", 0), fmt::strtol(b"-077", 0), fmt::strtol(b"zz", 10)), ((31, 4), (-63, 4), (0, 0)));
}

#[test]
fn calendar() {
    assert_eq!(libc::civil(1_798_271_814), [54, 56, 7, 26, 11, 126, 6, 359]);          // Saturday 26 December 2026, 07:56:54 UTC
    assert_eq!(libc::civil(951_782_400), [0, 0, 0, 29, 1, 100, 2, 59]);                // leap day in 2000
    for t in (0..4_000_000_000i64).step_by(86_399_977) { let c = libc::civil(t).map(|v| v as i64); assert_eq!(libc::days(c[5] + 1900, c[4] + 1, c[3]) * 86400 + c[2] * 3600 + c[1] * 60 + c[0], t) }
}

/// The server depends on Android's JSON habits: order, integer types and escaped slashes.
#[test]
fn json_text() {
    let s = r#"{"b":1,"a":[1.0,2.5,-3000000000,null,true,"x\/y\"\u00e9\n"],"c":{}}"#;
    let v = json::parse(s).unwrap();
    assert_eq!(jlib::text(&v), "{\"b\":1,\"a\":[1,2.5,-3000000000,null,true,\"x\\/y\\\"é\\n\"],\"c\":{}}");
    for bad in ["", "{", "{\"a\"}", "[1,", "{\"a\":1 \"b\":2}", "\"open"] { assert!(json::parse(bad).is_err(), "{bad}") }
    let mut m = json::Map::default();
    for i in 0..40 { m.set(&format!("k{i}"), jlib::string(&i.to_string())) }
    for i in 0..30 { assert!(m.remove(&format!("k{i}")).is_some()) }
    assert_eq!(m.iter().map(|e| e.0.to_string()).collect::<Vec<_>>().join(","), (30..40).map(|i| format!("k{i}")).collect::<Vec<_>>().join(","));
    assert!(m.has("k35") && !m.has("k5") && m.len() == 10);
}
