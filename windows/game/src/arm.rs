// ARM (32-bit encoding) half of the translator. Included by jit.rs.

fn arm_is_dp(w: u32) -> bool {
    let i = w >> 25 & 7;
    (i == 1 || i == 0 && w & 0x90 != 0x90) && !(w >> 23 & 3 == 2 && w & 0x100000 == 0)
}
fn arm_writes_pc(w: u32) -> bool {
    let rd = w >> 12 & 15;
    match w >> 25 & 7 {
        0 | 1 if arm_is_dp(w) => rd == 15 && w >> 23 & 3 != 2,
        0 => w & 0x0fff_ffd0 == 0x012f_ff10,                  // bx, blx
        2 => w & 0x100000 != 0 && rd == 15,
        3 => w & 0x10 == 0 && w & 0x100000 != 0 && rd == 15,
        4 => w & 0x108000 == 0x108000,
        5 => true,
        _ => false,
    }
}
/// Flags an ARM instruction may write and read. A conditional write does not hide the old value.
fn arm_flags(w: u32) -> (u8, u8, bool) {
    let c = w >> 28;
    if c == 15 { return (0, 0, false); }
    let (mut s, mut u) = (0, cond_uses(c));
    if arm_is_dp(w) {
        let op = w >> 21 & 15;
        if matches!(op, 5 | 6 | 7) { u |= MC }
        if w & 0x0200_0000 == 0 && w & 0xff0 == 0x60 { u |= MC }           // rrx
        if w & 0x100000 != 0 {
            s = if matches!(op, 0 | 1 | 8 | 9 | 12..=15) { MN | MZ | MC } else { 15 };
            if s != 15 { u |= MC }                                         // carry may pass through unchanged
        }
    } else if w & 0x0fc0_00f0 == 0x90 || w & 0x0f80_00f0 == 0x80_0090 { if w & 0x100000 != 0 { s = MN | MZ } }
    else if w & 0x0fbf_0fff == 0x010f_0000 { u = 15 }                       // mrs
    else if w & 0x0db0_f000 == 0x0120_f000 { s = 15 }                       // msr
    (s, u, c == 14)
}

impl Jit {
    fn arm_block(&mut self, at: u32) {
        let mut ops: Vec<(u32, u32, u8)> = Vec::new();
        let mut pc = at;
        loop {
            let w = mem::r32(pc);
            ops.push((pc, w, 0));
            pc += 4;
            if (w >> 28 != 15 && arm_writes_pc(w)) || w >> 25 == 0b1111101 || ops.len() >= 80 { break; }
        }
        let mut live = 15;                                    // hand-written ARM code may return a result in the flags
        for o in ops.iter_mut().rev() {
            let (s, u, always) = arm_flags(o.1);
            o.2 = live & s;
            if always { live &= !s }
            live |= u;
        }
        for (pc, w, need) in ops {
            let cond = w >> 28;
            if cond == 15 {
                if w >> 25 == 0b1111101 {                    // blx label
                    self.st_imm(14, pc + 4);
                    let to = (pc + 8).wrapping_add(((w << 8) as i32 >> 6) as u32) + (w >> 23 & 2);
                    self.jump(to | 1);
                    return self.align();
                }
                if w & 0x0d70_f000 == 0x0550_f000 || w & 0xffff_ff00 == 0xf57f_f000 { continue }   // pld, barriers
                self.unknown(pc, w);
                return self.align();
            }
            if cond == 14 {
                self.host = Host::None;
                if self.arm(pc, w, need) { return self.align(); }
            } else {
                let cc = self.test(cond);
                let skip = self.skip(cc ^ 1);
                self.host = Host::None;
                self.arm(pc, w, need);
                self.land(skip);
                self.host = Host::None;
            }
        }
        self.jump(pc);
        self.align();
    }

    fn arm_ld(&mut self, h: u8, g: u32, pc: u32) { if g == 15 { self.mov_imm(h, pc + 8) } else { self.ld(h, g) } }

    /// ecx = shifter operand. With carry, the guest carry is updated.
    fn operand2(&mut self, w: u32, pc: u32, carry: bool) {
        if w & 0x0200_0000 != 0 {
            let rot = (w >> 8 & 15) * 2;
            let v = (w & 255).rotate_right(rot);
            if carry && rot != 0 { self.b(&[0xc6, 0x43, F_C, (v >> 31) as u8]) }
            self.mov_imm(1, v);
            return;
        }
        let (rm, ty) = (w & 15, w >> 5 & 3);
        if w & 0x10 != 0 {
            if rm == 15 { self.mov_imm(0, pc + 12) } else { self.ld(0, rm) }
            self.ld(1, w >> 8 & 15);
            self.shift_reg(ty, carry);
            self.rr(0x89, 1, 0);
            return;
        }
        let n = w >> 7 & 31;
        self.arm_ld(0, rm, pc);
        if ty == 3 {
            if n == 0 { self.carry_in(); self.b(&[0xd1, 0xd8]) } else { self.sh(1, 0, n) }   // rrx / ror
            if carry { self.b(&[0x0f, 0x92, 0x43, F_C]) }
        } else {
            self.shift_imm(ty, n, carry);
            if carry && self.host == Host::Shift { self.b(&[0x0f, 0x92, 0x43, F_C]) }
        }
        self.host = Host::None;
        self.rr(0x89, 1, 0);
    }

    /// True when the instruction always leaves the block. Also used under a condition, where the result is ignored.
    fn arm(&mut self, pc: u32, w: u32, need: u8) -> bool {
        let (rn, rd, rs, rm) = (w >> 16 & 15, w >> 12 & 15, w >> 8 & 15, w & 15);
        let s = w & 0x100000 != 0;
        match w >> 25 & 7 {
            0 | 1 if arm_is_dp(w) => {
                let op = w >> 21 & 15;
                let logic = matches!(op, 0 | 1 | 8 | 9 | 12..=15);
                self.operand2(w, pc, s && logic && need & MC != 0);
                let kind = match op { 2 | 3 | 6 | 7 | 10 => Host::Sub, 4 | 5 | 11 => Host::Add, _ => Host::Logic };
                match op {
                    13 => self.rr(0x89, 0, 1),
                    15 => { self.rr(0x89, 0, 1); self.b(&[0xf7, 0xd0]) }
                    3 | 7 => {                               // rsb, rsc: operand - rn
                        self.arm_ld(2, rn, pc); self.rr(0x89, 0, 1);
                        if op == 7 { self.carry_in(); self.b(&[0xf5]); self.rr(0x19, 0, 2) } else { self.rr(0x29, 0, 2) }
                    }
                    14 => { self.b(&[0xf7, 0xd1]); self.arm_ld(0, rn, pc); self.rr(0x21, 0, 1) }
                    _ => {
                        self.arm_ld(0, rn, pc);
                        if op == 5 { self.carry_in() }
                        if op == 6 { self.carry_in(); self.b(&[0xf5]) }
                        self.rr(match op { 0 => 0x21, 1 | 9 => 0x31, 2 => 0x29, 4 | 11 => 0x01, 5 => 0x11, 6 => 0x19, 8 => 0x85, 10 => 0x39, _ => 0x09 }, 0, 1)
                    }
                }
                let writes = op >> 2 != 2;
                if rd == 15 && writes {
                    if op == 13 || op == 4 || true { self.jump_reg() }
                    return true;
                }
                if writes { self.st(rd, 0) }
                if s {
                    if matches!(op, 13 | 15) { self.rr(0x85, 0, 0) }
                    self.save_flags(need, kind);
                }
                return false;
            }
            0 => return self.arm_misc(pc, w, need),
            1 => {
                if w & 0x0fb0_0000 == 0x0300_0000 {          // movw, movt
                    let v = w >> 4 & 0xf000 | w & 0xfff;
                    if w & 0x40_0000 != 0 { self.ld(0, rd); self.b(&[0x0f, 0xb7, 0xc0]); self.imm(1, 0, v << 16); self.st(rd, 0) } else { self.st_imm(rd, v) }
                } else if w & 0x0db0_f000 == 0x0120_f000 { if rn & 8 != 0 { let v = (w & 255).rotate_right(rs * 2); self.mov_imm(0, v); self.set_flags() } }
                else { self.unknown(pc, w) }
            }
            2 | 3 => {
                if w & 0x0200_0010 == 0x0200_0010 { return self.arm_media(pc, w) }
                let (pre, up, byte, wb) = (w & 1 << 24 != 0, w & 1 << 23 != 0, w & 1 << 22 != 0, w & 1 << 21 != 0);
                let size = if byte { 1 } else { 4 };
                let mut disp = 0;
                if w & 0x0200_0000 != 0 {
                    self.operand2(w & !0x0200_0010, pc, false);
                    self.arm_ld(0, rn, pc);
                    self.b(&[0x89, 0xc2]);                   // edx = base
                    self.rr(if up { 0x01 } else { 0x29 }, 2, 1);
                    if pre { self.rr(0x89, 0, 2) }
                } else {
                    let off = (w & 0xfff) as i32;
                    let off = if up { off } else { -off };
                    if rn == 15 { self.mov_imm(0, (pc + 8).wrapping_add(off as u32)) } else {
                        self.ld(0, rn);
                        if wb || !pre { self.b(&[0x89, 0xc2]); self.imm(0, 2, off as u32); if pre { self.rr(0x89, 0, 2) } } else { self.imm(0, 0, off as u32) }
                    }
                }
                let _ = &mut disp;
                let write_base = !pre || wb;
                if s {
                    self.load(1, size, false, disp);
                    if write_base { self.st(rn, 2) }
                    if rd == 15 { self.rr(0x89, 0, 1); self.jump_reg(); return true }
                    self.st(rd, 1);
                } else {
                    self.arm_ld(1, rd, pc);
                    self.store(1, size, disp);
                    if write_base { self.st(rn, 2) }
                }
            }
            4 => {
                let list = w & 0xffff;
                let n = list.count_ones() as i32;
                let (pre, up, wb) = (w & 1 << 24 != 0, w & 1 << 23 != 0, w & 1 << 21 != 0);
                self.ld(0, rn);
                let mut off = match (up, pre) { (true, false) => 0, (true, true) => 4, (false, false) => 4 - n * 4, (false, true) => -n * 4 };
                self.rr(0x89, 8, 0);                          // r8d = old base
                for g in 0..16 {
                    if list >> g & 1 == 0 { continue }
                    // The address is computed as a 32-bit value so that a negative offset wraps correctly.
                    self.b(&[0x41, 0x8d, 0x80]); self.d(off as u32);   // lea eax,[r8+off]
                    if s { if g == 15 { self.load(2, 4, false, 0) } else { self.load(1, 4, false, 0); if g == rn && wb { continue_store(self, rn) } else { self.st(g, 1) } } }
                    else { self.arm_ld(1, g, pc); self.store(1, 4, 0) }
                    off += 4;
                }
                if wb && !(s && list >> rn & 1 != 0) { self.rr(0x89, 0, 8); self.imm(0, 0, if up { n * 4 } else { -n * 4 } as u32); self.st(rn, 0) }
                if s && list >> 15 != 0 { self.rr(0x89, 0, 2); self.jump_reg(); return true }
            }
            5 => {
                let to = (pc + 8).wrapping_add(((w << 8) as i32 >> 6) as u32);
                if w & 1 << 24 != 0 { self.st_imm(14, pc + 4) }
                self.jump(to);
                return true;
            }
            _ => {
                if w & 0x0f10_0fff == 0x0e10_0f70 && w >> 16 & 15 == 13 { self.b(&[0x8b, 0x43, 72]); self.st(rd, 0) }   // mrc: thread pointer
                else if w & 0x0ff0_0fff == 0x0c50_0f1e { self.b(&[0x0f, 0x31]); self.st(rd, 0); self.st(rn, 2) }                       // mrrc: tick counter
                else if w & 0x0f10_0f10 == 0x0e00_0f10 { self.b(&[0x0f, 0xae, 0xf0]) }                                // mcr: barrier
                else { self.unknown(pc, w); }
            }
        }
        let _ = rm;
        false
    }

    /// Guest flags from the top four bits of eax.
    fn set_flags(&mut self) {
        for (bit, f) in [(31, F_N), (30, F_Z), (29, F_C), (28, F_V)] { self.b(&[0x0f, 0xba, 0xe0, bit, 0x0f, 0x92, 0x43, f]) }
    }

    /// Multiplies, halfword transfers, bx, clz and other encodings in the data-processing space.
    fn arm_misc(&mut self, pc: u32, w: u32, need: u8) -> bool {
        let (rn, rd, rs, rm) = (w >> 16 & 15, w >> 12 & 15, w >> 8 & 15, w & 15);
        let s = w & 0x100000 != 0;
        if w & 0x0fc0_00f0 == 0x90 {                          // mul, mla: rn is the destination
            self.ld(0, rm); self.b(&[0x0f, 0xaf, 0x43, (rs * 4) as u8]);
            if w & 1 << 21 != 0 { self.rm(0x03, 0, rd) }
            self.st(rn, 0);
            if s { self.rr(0x85, 0, 0); self.save_flags(need, Host::Logic) }
        } else if w & 0x0f80_00f0 == 0x0080_0090 {            // umull, umlal, smull, smlal
            self.ld(0, rm); self.ld(1, rs);
            if w & 1 << 22 != 0 { self.b(&[0x48, 0x63, 0xc0, 0x48, 0x63, 0xc9]) }
            self.b(&[0x48, 0x0f, 0xaf, 0xc1]);
            if w & 1 << 21 != 0 {
                self.ld(2, rn); self.ld(1, rd);
                self.b(&[0x48, 0xc1, 0xe2, 32, 0x48, 0x09, 0xca, 0x48, 0x01, 0xd0]);
            }
            self.st(rd, 0);
            self.b(&[0x48, 0x89, 0xc2, 0x48, 0xc1, 0xea, 32]); self.st(rn, 2);
            if s { self.b(&[0x48, 0x85, 0xc0]); self.save_flags(need, Host::Logic) }
        } else if w & 0x0ff0_00f0 == 0x0060_0090 {            // mls: rn = rd - rm * rs
            self.ld(1, rm); self.b(&[0x0f, 0xaf, 0x4b, (rs * 4) as u8]);
            self.ld(0, rd); self.rr(0x29, 0, 1); self.st(rn, 0);
        } else if w & 0x0ff0_00f0 == 0x0040_0090 {            // umaal
            self.ld(0, rm); self.ld(1, rs); self.b(&[0x48, 0x0f, 0xaf, 0xc1]);
            self.ld(1, rd); self.b(&[0x48, 0x01, 0xc8]); self.ld(1, rn); self.b(&[0x48, 0x01, 0xc8]);
            self.st(rd, 0); self.b(&[0x48, 0xc1, 0xe8, 32]); self.st(rn, 0);
        } else if w & 0x0fb0_0ff0 == 0x0100_0090 {            // swp
            self.ld(0, rn); self.ld(1, rm);
            if w & 1 << 22 != 0 { self.b(&[0x41, 0x86, 0x0c, 0x06, 0x0f, 0xb6, 0xc9]) } else { self.b(&[0x41, 0x87, 0x0c, 0x06]) }
            self.st(rd, 1);
        } else if w & 0x0f80_0ff0 == 0x0180_0f90 {            // ldrex and strex families
            let ty = w >> 21 & 3;
            self.ld(0, rn);
            if s {
                match ty {
                    1 => { self.b(&[0x49, 0x8b, 0x0c, 0x06, 0x48, 0x89, 0x4b, 84]); self.st(rd, 1); self.b(&[0x48, 0xc1, 0xe9, 32]); self.st(rd + 1, 1) }
                    _ => { self.load(1, [4, 0, 1, 2][ty as usize], false, 0); self.b(&[0x89, 0x4b, 84]); self.st(rd, 1) }
                }
            } else {                                          // compare with the value seen by ldrex
                self.b(&[0x89, 0xc2]);                        // edx = address
                match ty {
                    0 => { self.b(&[0x8b, 0x43, 84]); self.ld(1, rm); self.b(&[0xf0, 0x41, 0x0f, 0xb1, 0x0c, 0x16]) }
                    1 => {
                        self.ld(8, rm); self.ld(1, rm + 1);
                        self.b(&[0x48, 0xc1, 0xe1, 32, 0x4c, 0x09, 0xc1, 0x48, 0x8b, 0x43, 84, 0xf0, 0x49, 0x0f, 0xb1, 0x0c, 0x16]);
                    }
                    2 => { self.b(&[0x8b, 0x43, 84]); self.ld(1, rm); self.b(&[0xf0, 0x41, 0x0f, 0xb0, 0x0c, 0x16]) }
                    _ => { self.b(&[0x8b, 0x43, 84]); self.ld(1, rm); self.b(&[0x66, 0xf0, 0x41, 0x0f, 0xb1, 0x0c, 0x16]) }
                }
                self.b(&[0x0f, 0x95, 0xc0, 0x0f, 0xb6, 0xc0]); self.st(rd, 0);
            }
        } else if w & 0x90 == 0x90 && w & 0x60 != 0 {         // halfword, signed byte and doubleword transfers
            let (pre, up, wb) = (w & 1 << 24 != 0, w & 1 << 23 != 0, w & 1 << 21 != 0);
            if w & 1 << 22 != 0 { self.mov_imm(1, rs << 4 | rm) } else { self.ld(1, rm) }
            self.arm_ld(0, rn, pc);
            self.b(&[0x89, 0xc2]); self.rr(if up { 0x01 } else { 0x29 }, 2, 1);
            if pre { self.rr(0x89, 0, 2) }
            let op = w >> 5 & 3;
            if !s && op >= 2 {
                if op == 2 { self.load(1, 4, false, 0); self.load(8, 4, false, 4); if !pre || wb { self.st(rn, 2) } self.st(rd, 1); self.st(rd + 1, 8) }
                else { self.ld(1, rd); self.store(1, 4, 0); self.ld(1, rd + 1); self.store(1, 4, 4); if !pre || wb { self.st(rn, 2) } }
            } else if s {
                self.load(1, if op == 2 { 1 } else { 2 }, op != 1, 0);
                if !pre || wb { self.st(rn, 2) }
                self.st(rd, 1);
            } else { self.ld(1, rd); self.store(1, 2, 0); if !pre || wb { self.st(rn, 2) } }
        } else if w & 0x0fff_ffd0 == 0x012f_ff10 {            // bx, blx
            self.arm_ld(0, rm, pc);
            if w & 0x20 != 0 { self.st_imm(14, pc + 4) }
            self.jump_reg();
            return true;
        } else if w & 0x0fff_0ff0 == 0x016f_0f10 {            // clz
            self.ld(1, rm); self.b(&[0x0f, 0xbd, 0xc1]);      // bsr
            let s = self.skip(5); self.mov_imm(0, 63); self.land(s);
            self.imm(6, 0, 31); self.st(rd, 0);
        } else if w & 0x0fbf_0fff == 0x010f_0000 {            // mrs
            self.b(&[0x0f, 0xb6, 0x43, F_N]);
            for f in [F_Z, F_C, F_V] { self.b(&[0x01, 0xc0, 0x0a, 0x43, f]) }
            self.sh(4, 0, 28); self.imm(1, 0, 0x10); self.st(rd, 0);
        } else if w & 0x0db0_fff0 == 0x0120_f000 {            // msr from register
            if rn & 8 != 0 { self.ld(0, rm); self.set_flags() }
        } else if w & 0x0f90_0090 == 0x0100_0080 {            // 16-bit multiplies
            let half = |j: &mut Jit, h: u8, g: u32, top: bool| { j.ld(h, g); if top { j.sh(7, h, 16) } else { j.b(&[0x0f, 0xbf, 0xc0 | h << 3 | h]) } };
            match w >> 21 & 3 {
                0 | 3 => {
                    half(self, 0, rm, w & 0x20 != 0); half(self, 1, rs, w & 0x40 != 0);
                    self.b(&[0x0f, 0xaf, 0xc1]);
                    if w >> 21 & 3 == 0 { self.rm(0x03, 0, rd) }
                    self.st(rn, 0);
                }
                1 => {
                    self.ld(0, rm); half(self, 1, rs, w & 0x40 != 0);
                    self.b(&[0x48, 0x63, 0xc0, 0x48, 0x63, 0xc9, 0x48, 0x0f, 0xaf, 0xc1, 0x48, 0xc1, 0xf8, 16]);
                    if w & 0x20 == 0 { self.rm(0x03, 0, rd) }
                    self.st(rn, 0);
                }
                _ => {
                    half(self, 0, rm, w & 0x20 != 0); half(self, 1, rs, w & 0x40 != 0);
                    self.b(&[0x0f, 0xaf, 0xc1, 0x48, 0x63, 0xc0]);
                    self.ld(2, rn); self.ld(1, rd);
                    self.b(&[0x48, 0xc1, 0xe2, 32, 0x48, 0x09, 0xca, 0x48, 0x01, 0xd0]);
                    self.st(rd, 0); self.b(&[0x48, 0xc1, 0xe8, 32]); self.st(rn, 0);
                }
            }
        } else { self.unknown(pc, w); }
        false
    }

    /// The few ARMv6 media instructions compilers emit.
    fn arm_media(&mut self, pc: u32, w: u32) -> bool {
        let (rn, rd, rm) = (w >> 16 & 15, w >> 12 & 15, w & 15);
        if w & 0x0f80_03f0 == 0x0680_0070 {                   // sign and zero extension, with optional add
            self.ld(1, rm);
            let rot = (w >> 10 & 3) * 8;
            if rot != 0 { self.sh(1, 1, rot) }
            let op = match w >> 20 & 7 { 2 => 0xbe, 3 => 0xbf, 6 => 0xb6, 7 => 0xb7, _ => { self.unknown(pc, w); return false } };
            self.b(&[0x0f, op, 0xc1]);
            if rn != 15 { self.rm(0x03, 0, rn) }
            self.st(rd, 0);
        } else if w & 0x0fff_0ff0 == 0x06bf_0f30 { self.ld(0, rm); self.b(&[0x0f, 0xc8]); self.st(rd, 0) }
        else if w & 0x0fff_0ff0 == 0x06bf_0fb0 { self.ld(0, rm); self.b(&[0x0f, 0xc8]); self.sh(1, 0, 16); self.st(rd, 0) }
        else if w & 0x0fa0_0070 == 0x07a0_0050 {              // sbfx, ubfx
            let (lsb, width) = (w >> 7 & 31, (w >> 16 & 31) + 1);
            self.ld(0, rm); self.sh(4, 0, 32 - width - lsb.min(32 - width));
            self.sh(if w & 1 << 22 != 0 { 5 } else { 7 }, 0, 32 - width); self.st(rd, 0);
        } else { self.unknown(pc, w) }
        false
    }
}
/// ldm that reloads its own base with writeback: the loaded value wins.
fn continue_store(j: &mut Jit, rn: u32) { j.st(rn, 1) }
