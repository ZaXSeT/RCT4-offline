//! ARMv5TE and Thumb-1 to x64 translator. The game library uses soft float, so there is no FPU state.
//! Fixed host registers: rbx = guest context, r14 = guest memory base, r13 = table of translated addresses, r12 = code.
use crate::mem;
use std::collections::HashMap;
use std::sync::Mutex;

/// Guest CPU state of one thread. Translated code uses these offsets directly.
#[repr(C, align(64))]
pub struct Ctx {
    pub r: [u32; 16],
    pub n: u8, pub z: u8, pub c: u8, pub v: u8,
    pub pc: u32,
    pub tls: u32,
    pub id: u32,
    pub errno: u32,      // guest address of this thread's errno
    pub excl: u32, pub excl_hi: u32,
    pub stack: (u32, u32),
}
pub type Hle = extern "win64" fn(*mut Ctx);

const F_N: u8 = 64;
const F_Z: u8 = 65;
const F_C: u8 = 66;
const F_V: u8 = 67;
const MN: u8 = 8;
const MZ: u8 = 4;
const MC: u8 = 2;
const MV: u8 = 1;
const HALF: u8 = 0x80;       // marks the second half of a 32-bit Thumb instruction

/// The library is loaded at TABLE_BASE. Import stubs follow it in the same table.
pub const TABLE_BASE: u32 = 0x1000_0000;
const TABLE_SPAN: u32 = 0x0100_0000;
pub const STUB_BASE: u32 = TABLE_BASE + 0x00f0_0000;
pub const EXIT_PC: u32 = STUB_BASE;
const CODE_SIZE: usize = 96 << 20;

#[derive(Clone, Copy, PartialEq)]
enum Host { None, Add, Sub, Logic, Shift }

pub struct Jit {
    code: *mut u8, start: *mut u8, committed: *mut u8,
    table: *mut u32,                  // code offset of every translated guest address; 0 leads to the translator
    miss: *mut u8, dispatch: *mut u8,
    host: Host,
    next_stub: u32,
    pub blocks: u32,
    starts: Vec<(u32, u32)>,          // code offset and guest address of every block, for crash reports
    pub names: HashMap<u32, String>,
    replace: HashMap<u32, fn(&mut Jit)>,
    hosts: HashMap<u32, u64>,
    pub trace: std::collections::HashSet<u32>,
    before: HashMap<u32, u64>,
    kernel: [u64; 3],
}
unsafe impl Send for Jit {}
pub static JIT: Mutex<Option<Jit>> = Mutex::new(None);
static mut ENTER: Option<extern "win64" fn(*mut Ctx, u32)> = None;

pub fn with<T>(f: impl FnOnce(&mut Jit) -> T) -> T { f(JIT.lock().unwrap_or_else(|e| e.into_inner()).as_mut().unwrap()) }

extern "win64" fn compile(pc: u32, c: *mut Ctx) -> *const u8 {
    with(|j| {
        if pc >= 0xffff_0f00 { return j.kernel_helper(pc); }
        let at = pc.wrapping_sub(TABLE_BASE) & !1;
        if at >= TABLE_SPAN || pc >= STUB_BASE || pc & 3 == 2 {
            crate::fatal(&format!("jump to {pc:08x}"), c);
        }
        let entry = unsafe { *j.table.add(at as usize >> 1) };
        if entry != 0 { return unsafe { j.start.add(entry as usize) }; }
        j.grow();
        let start = j.code;
        j.host = Host::None;
        if let Some(f) = j.before.get(&(pc & !1)).copied() { j.b(&[0x48, 0x89, 0xd9]); j.call_host(f) }
        if j.trace.contains(&(pc & !1)) { j.b(&[0x48, 0x89, 0xd9]); j.mov_imm(2, pc); j.call_host(traced as *const () as u64) }
        if let Some(f) = j.replace.get(&(pc & !1)).copied() { f(j); j.ret(); }
        else if pc & 1 != 0 { j.thumb_block(pc & !1) } else { j.arm_block(pc) }
        j.set_entry(pc & !1, start);
        j.blocks += 1;
        let at = start as usize - j.start as usize;
        j.starts.push((at as u32, pc));
        start as *const u8
    })
}

/// Diagnosis: log every call of a selected guest function.
extern "win64" fn traced(c: *mut Ctx, pc: u32) { let c = unsafe { &*c }; crate::log!("[{}] {}({:x}, {:x}, {:x}, {:x}) from {}", c.id, crate::elf::name(pc), c.r[0], c.r[1], c.r[2], c.r[3], crate::elf::name(c.r[14])) }

/// Run guest code at pc until it returns, and give back r0.
pub fn call(c: &mut Ctx, pc: u32, args: &[u32]) -> u32 {
    let (lr, sp) = (c.r[14], c.r[13]);
    if args.len() > 4 {
        c.r[13] -= ((args.len() as u32 - 4) * 4 + 7) & !7;
        for (i, &a) in args[4..].iter().enumerate() { mem::w32(c.r[13] + i as u32 * 4, a); }
    }
    for (i, &a) in args.iter().take(4).enumerate() { c.r[i] = a; }
    c.r[14] = EXIT_PC;
    unsafe { ENTER.unwrap()(c, pc) }
    c.r[14] = lr;
    c.r[13] = sp;
    c.r[0]
}
/// Address of a guest-callable stub for a host function.
pub fn stub(name: &str, f: Hle) -> u32 { with(|j| j.stub(name, f)) }
/// Run a host function each time the guest function at pc is entered. It may change the arguments.
pub fn before(pc: u32, f: Hle) { with(|j| { j.before.insert(pc & !1, f as usize as u64); }) }
pub fn replace(pc: u32, f: fn(&mut Jit)) { with(|j| { j.replace.insert(pc & !1, f); }) }
/// Guest block that contains a host code address.
pub fn block_at(host: usize) -> Option<u32> {
    let g = JIT.try_lock().ok()?; let j = g.as_ref()?;
    let o = host.checked_sub(j.start as usize)? as u32;
    if o as usize >= j.code_size() { return None; }
    let i = j.starts.partition_point(|s| s.0 <= o);
    (i > 0).then(|| j.starts[i - 1].1)
}
/// A callable copy of an emitted sequence. Used by the self check.
pub fn snippet(f: fn(&mut Jit)) -> u32 { with(|j| { j.grow(); let at = j.next_stub; j.next_stub += 4; let here = j.code; j.set_entry(at, here); f(j); j.ret(); at }) }
pub fn stub_name(pc: u32) -> Option<String> { JIT.try_lock().ok()?.as_ref()?.names.get(&(pc & !3)).cloned() }

pub fn init() {
    let start = mem::reserve(CODE_SIZE, mem::RWX);
    let table = mem::reserve(TABLE_SPAN as usize / 2 * 4, mem::RW) as *mut u32;
    mem::commit(table as *mut u8, TABLE_SPAN as usize / 2 * 4, mem::RW);
    let mut j = Jit { code: start, start, committed: start, table, miss: start, dispatch: start, host: Host::None,
        next_stub: STUB_BASE + 16, blocks: 0, starts: Vec::new(), names: HashMap::new(), replace: HashMap::new(), hosts: HashMap::new(), trace: Default::default(), before: HashMap::new(), kernel: [0; 3] };
    j.grow();
    // Translate on demand. Input: eax = guest pc.
    j.miss = j.code;
    j.b(&[0x89, 0xc1, 0x48, 0x89, 0xda]);                     // mov ecx,eax; mov rdx,rbx
    j.call_host(compile as *const () as u64);
    j.b(&[0xff, 0xe0]);                                       // jmp rax
    j.align();
    // Jump to the guest address in eax.
    j.dispatch = j.code;
    j.b(&[0x89, 0xc1, 0x81, 0xe9]); j.d(TABLE_BASE);          // mov ecx,eax; sub ecx,base
    j.b(&[0x83, 0xe1, 0xfe, 0x81, 0xf9]); j.d(TABLE_SPAN);    // and ecx,~1; cmp ecx,span
    j.b(&[0x73, 0x0a]);                                       // jae miss
    j.b(&[0x41, 0x8b, 0x54, 0x4d, 0x00]);                     // mov edx,[r13+rcx*2]
    j.b(&[0x4c, 0x01, 0xe2, 0xff, 0xe2]);                     // add rdx,r12; jmp rdx
    let m = j.miss; j.jmp(m);
    j.align();
    let enter = j.code;
    j.b(&[0x53, 0x55, 0x56, 0x57, 0x41, 0x54, 0x41, 0x55, 0x41, 0x56, 0x41, 0x57]);
    j.b(&[0x48, 0x81, 0xec]); j.d(0x88);                      // 8 pushes, return address, 0x88: rsp stays aligned
    j.b(&[0x48, 0x89, 0xcb, 0x89, 0xd0]);                     // mov rbx,rcx; mov eax,edx
    j.b(&[0x49, 0xbe]); j.q(unsafe { mem::BASE } as u64);
    j.b(&[0x49, 0xbd]); j.q(table as u64);
    j.b(&[0x49, 0xbc]); j.q(start as u64);                    // r12 = start of the translated code
    let d = j.dispatch; j.jmp(d);
    j.align();
    let exit = j.code;
    j.set_entry(EXIT_PC, exit);
    j.b(&[0x48, 0x81, 0xc4]); j.d(0x88);
    j.b(&[0x41, 0x5f, 0x41, 0x5e, 0x41, 0x5d, 0x41, 0x5c, 0x5f, 0x5e, 0x5d, 0x5b, 0xc3]);
    j.align();
    unsafe { ENTER = Some(std::mem::transmute::<*mut u8, extern "win64" fn(*mut Ctx, u32)>(enter)); }
    *JIT.lock().unwrap() = Some(j);
}

impl Jit {
    pub fn code_size(&self) -> usize { self.code as usize - self.start as usize }
    pub fn stub(&mut self, name: &str, f: Hle) -> u32 {
        self.grow();
        let at = self.next_stub;
        self.next_stub += 4;
        self.names.insert(at, name.to_string());
        if !name.ends_with("longjmp") { self.hosts.insert(at, f as usize as u64); }
        let here = self.code;
        self.set_entry(at, here);
        self.b(&[0x48, 0x89, 0xd9]);                          // mov rcx,rbx
        self.call_host(f as usize as u64);
        self.ret();
        at
    }
    /// Guest return: jump to lr.
    fn ret(&mut self) { self.ld(0, 14); self.jump_reg(); self.align(); }

    // ---- code buffer ----
    fn grow(&mut self) {
        if self.committed as usize - (self.code as usize) > 65536 { return; }
        assert!((self.committed as usize) + 262144 <= self.start as usize + CODE_SIZE, "translated code is full");
        mem::commit(self.committed, 262144, mem::RWX);
        self.committed = unsafe { self.committed.add(262144) };
    }
    pub fn b(&mut self, v: &[u8]) { unsafe { std::ptr::copy_nonoverlapping(v.as_ptr(), self.code, v.len()); self.code = self.code.add(v.len()); } }
    pub fn d(&mut self, v: u32) { self.b(&v.to_le_bytes()) }
    fn q(&mut self, v: u64) { self.b(&v.to_le_bytes()) }
    fn align(&mut self) { while self.code as usize & 15 != 0 { self.b(&[0xcc]); } }
    fn rel(&mut self, to: *mut u8) { let r = to as i64 - (self.code as i64 + 4); self.d(r as i32 as u32) }
    fn jmp(&mut self, to: *mut u8) { self.b(&[0xe9]); self.rel(to) }
    pub fn call_host(&mut self, f: u64) { self.b(&[0x48, 0xb8]); self.q(f); self.b(&[0xff, 0xd0]); }
    fn set_entry(&mut self, pc: u32, at: *mut u8) { unsafe { *self.table.add((pc - TABLE_BASE) as usize >> 1) = (at as usize - self.start as usize) as u32 } }
    /// jcc over code that is emitted next. Finish with land().
    pub fn skip(&mut self, cc: u8) -> *mut u8 { self.b(&[0x0f, 0x80 | cc]); self.d(0); self.code }
    pub fn land(&mut self, from: *mut u8) { unsafe { (from.sub(4) as *mut i32).write_unaligned((self.code as i64 - from as i64) as i32) } }

    // Host registers are numbered as in x64: 0 eax, 1 ecx, 2 edx, 8.. r8d. Guest register g is at [rbx+g*4].
    fn rm(&mut self, op: u8, h: u8, g: u32) { if h > 7 { self.b(&[0x44]) } self.b(&[op, 0x43 | (h & 7) << 3, (g * 4) as u8]) }
    fn ld(&mut self, h: u8, g: u32) { self.rm(0x8b, h, g) }
    fn st(&mut self, g: u32, h: u8) { self.rm(0x89, h, g) }
    fn mov_imm(&mut self, h: u8, v: u32) { if h > 7 { self.b(&[0x41]) } self.b(&[0xb8 | h & 7]); self.d(v) }
    fn st_imm(&mut self, g: u32, v: u32) { self.b(&[0xc7, 0x43, (g * 4) as u8]); self.d(v) }
    /// op dst,src on 32-bit host registers, for opcodes in the "store" direction such as 01 add, 89 mov.
    fn rr(&mut self, op: u8, dst: u8, src: u8) {
        let rex = (dst > 7) as u8 | ((src > 7) as u8) << 2;
        if rex != 0 { self.b(&[0x40 | rex]) }
        self.b(&[op, 0xc0 | (src & 7) << 3 | dst & 7])
    }
    /// Immediate group: 0 add, 1 or, 4 and, 5 sub, 6 xor, 7 cmp.
    fn imm(&mut self, n: u8, h: u8, v: u32) {
        if h > 7 { self.b(&[0x41]) }
        if (v as i32) >= -128 && (v as i32) <= 127 { self.b(&[0x83, 0xc0 | n << 3 | h & 7, v as u8]) }
        else { self.b(&[0x81, 0xc0 | n << 3 | h & 7]); self.d(v) }
    }
    /// Shift group by immediate: 1 ror, 4 shl, 5 shr, 7 sar.
    fn sh(&mut self, n: u8, h: u8, by: u32) { if h > 7 { self.b(&[0x41]) } self.b(&[0xc1, 0xc0 | n << 3 | h & 7, by as u8]) }
    fn sh_cl(&mut self, n: u8, h: u8) { if h > 7 { self.b(&[0x41]) } self.b(&[0xd3, 0xc0 | n << 3 | h & 7]) }
    // [r14+rax+disp] with value register h.
    fn operand(&mut self, h: u8, disp: i32) {
        let h = h & 7;
        if disp == 0 { self.b(&[0x04 | h << 3, 0x06]) }
        else if (-128..128).contains(&disp) { self.b(&[0x44 | h << 3, 0x06, disp as u8]) }
        else { self.b(&[0x84 | h << 3, 0x06]); self.d(disp as u32) }
    }
    fn load(&mut self, h: u8, size: u8, signed: bool, disp: i32) {
        let rex = 0x41 | ((h > 7) as u8) << 2;
        match (size, signed) {
            (4, _) => self.b(&[rex, 0x8b]),
            (2, false) => self.b(&[rex, 0x0f, 0xb7]), (2, true) => self.b(&[rex, 0x0f, 0xbf]),
            (_, false) => self.b(&[rex, 0x0f, 0xb6]), (_, true) => self.b(&[rex, 0x0f, 0xbe]),
        }
        self.operand(h, disp)
    }
    fn store(&mut self, h: u8, size: u8, disp: i32) {
        if size == 2 { self.b(&[0x66]) }
        self.b(&[0x41 | ((h > 7) as u8) << 2, if size == 1 { 0x88 } else { 0x89 }]);
        self.operand(h, disp)
    }

    // ---- flags ----
    fn save_flags(&mut self, mask: u8, kind: Host) {
        if mask & MN != 0 { self.b(&[0x0f, 0x98, 0x43, F_N]) }
        if mask & MZ != 0 { self.b(&[0x0f, 0x94, 0x43, F_Z]) }
        if mask & MC != 0 && kind != Host::Logic { self.b(&[0x0f, if kind == Host::Sub { 0x93 } else { 0x92 }, 0x43, F_C]) }
        if mask & MV != 0 && matches!(kind, Host::Add | Host::Sub) { self.b(&[0x0f, 0x90, 0x43, F_V]) }
        self.host = kind;
    }
    /// CF = guest carry.
    fn carry_in(&mut self) { self.b(&[0x0f, 0xba, 0x63, 64, 16]) }     // bt dword [rbx+64],16
    /// Prepare host flags so the returned x64 condition is true exactly when the ARM condition holds.
    fn test(&mut self, cond: u32) -> u8 {
        const SUB: [u8; 14] = [4, 5, 3, 2, 8, 9, 0, 1, 7, 6, 13, 12, 15, 14];
        let c = cond as usize;
        match self.host {
            Host::Sub => return SUB[c],
            Host::Add if c == 2 => return 2,
            Host::Add if c == 3 => return 3,
            Host::Add if c != 8 && c != 9 => return SUB[c],
            Host::Logic | Host::Shift if matches!(c, 0 | 1 | 4 | 5) => return SUB[c],
            _ => {}
        }
        self.host = Host::None;
        let bit = |j: &mut Jit, f: u8| { j.b(&[0x80, 0x7b, f, 0]); 5 - (c as u8 & 1) };
        match c {
            0 | 1 => bit(self, F_Z), 2 | 3 => bit(self, F_C), 4 | 5 => bit(self, F_N), 6 | 7 => bit(self, F_V),
            8 | 9 => { self.b(&[0x8a, 0x43, F_C, 0x3a, 0x43, F_Z]); if c == 8 { 7 } else { 6 } }
            10 | 11 => { self.b(&[0x8a, 0x43, F_N, 0x3a, 0x43, F_V]); if c == 10 { 4 } else { 5 } }
            _ => { self.b(&[0x8a, 0x43, F_N, 0x32, 0x43, F_V, 0x0a, 0x43, F_Z]); if c == 12 { 4 } else { 5 } }
        }
    }

    /// Follow a linkage table entry to the function it always ends up in.
    fn through(&self, to: u32) -> u32 {
        if to & 1 != 0 || to.wrapping_sub(TABLE_BASE) >= STUB_BASE - TABLE_BASE { return to; }
        let (a, b, c) = (mem::r32(to), mem::r32(to + 4), mem::r32(to + 8));
        if a >> 12 != 0xe28fc || b >> 12 != 0xe28cc || c >> 12 != 0xe5bcf { return to; }
        let part = |w: u32| (w & 255).rotate_right((w >> 8 & 15) * 2);
        mem::r32((to + 8).wrapping_add(part(a)).wrapping_add(part(b)).wrapping_add(c & 0xfff))
    }
    /// Short helpers and host functions are called without leaving the block.
    fn inlined(&self, to: u32) -> Option<Inline> {
        let to = self.through(to);
        if let Some(f) = self.replace.get(&(to & !1)) { return Some(Inline::Code(*f)); }
        self.hosts.get(&to).map(|f| Inline::Host(*f))
    }
    // ---- block ends ----
    /// Jump to a known guest address. Bit 0 selects Thumb.
    fn jump(&mut self, pc: u32) {
        let at = pc.wrapping_sub(TABLE_BASE) & !1;
        self.mov_imm(0, pc);
        if at >= TABLE_SPAN { let d = self.dispatch; self.jmp(d); return; }
        let known = unsafe { *self.table.add(at as usize >> 1) };
        if known != 0 { let to = unsafe { self.start.add(known as usize) }; self.jmp(to); return; }
        self.b(&[0x41, 0x8b, 0x95]); self.d(at * 2);          // mov edx,[r13+at*2]; add rdx,r12; jmp rdx
        self.b(&[0x4c, 0x01, 0xe2, 0xff, 0xe2]);
    }
    fn jump_reg(&mut self) { let d = self.dispatch; self.jmp(d) }
    /// Stop with a clear message when the game reaches an instruction this translator does not know.
    fn unknown(&mut self, pc: u32, what: u32) {
        extern "win64" fn bad(c: *mut Ctx, pc: u32, what: u32) { crate::fatal(&format!("unknown instruction {what:08x} at {pc:08x}"), c) }
        self.b(&[0x48, 0x89, 0xd9]);
        self.mov_imm(2, pc);
        self.mov_imm(8, what);
        self.call_host(bad as *const () as u64);
    }
    /// Linux helper functions that old ARM code calls at the top of memory.
    fn kernel_helper(&mut self, pc: u32) -> *const u8 {
        let i = match pc & !1 { 0xffff_0fc0 => 0, 0xffff_0fa0 => 1, 0xffff_0fe0 => 2, _ => panic!("kernel helper {pc:08x}") };
        if self.kernel[i] != 0 { return self.kernel[i] as *const u8; }
        self.grow();
        let start = self.code;
        match i {
            0 => {                                            // cmpxchg(old r0, new r1, pointer r2)
                self.ld(0, 0); self.ld(1, 1); self.ld(2, 2);
                self.b(&[0xf0, 0x41, 0x0f, 0xb1, 0x0c, 0x16]); // lock cmpxchg [r14+rdx],ecx
                self.b(&[0x0f, 0x94, 0x43, F_Z, 0x0f, 0x94, 0x43, F_C, 0x0f, 0x95, 0xc0, 0x0f, 0xb6, 0xc0]);
                self.st(0, 0);
            }
            1 => self.b(&[0x0f, 0xae, 0xf0]),
            _ => { self.b(&[0x8b, 0x43, 72]); self.st(0, 0) }
        }
        self.ret();
        self.kernel[i] = start as u64;
        start
    }

    // ---- Thumb ----
    fn thumb_block(&mut self, at: u32) {
        let mut ops: Vec<(u32, u16, u8)> = Vec::new();       // address, instruction, flags needed after it
        let mut pc = at;
        loop {
            let h = mem::r16(pc);
            ops.push((pc, h, 0));
            pc += 2;
            if h >> 7 == 0b1_1111_0001 { ops.push((pc, mem::r16(pc), HALF)); pc += 2; continue }   // 32-bit load or store
            if h >> 11 == 0b11110 {
                let l = mem::r16(pc);
                ops.push((pc, l, 0));
                pc += 2;
                if l >> 14 != 3 || self.inlined(bl_target(pc - 4, h, l)).is_none() { break; }
                if ops.len() >= 96 { break; }
                continue;
            }
            if thumb_ends(h) || ops.len() >= 96 { break; }
        }
        let (lpc, lh, _) = *ops.last().unwrap();
        let mut live = if lh >> 12 == 0xd { thumb_live(cond_target(lpc, lh), 0) | thumb_live(lpc + 2, 0) }
            else if lh >> 11 == 0b11100 { thumb_live(branch_target(lpc, lh), 0) }
            else if ops.len() > 1 && ops[ops.len() - 2].1 >> 11 == 0b11110 || thumb_ends(lh) || lh >> 11 >= 0b11101 { 0 } else { thumb_live(lpc + 2, 0) };
        for o in ops.iter_mut().rev() {
            if o.2 == HALF { continue }
            if o.1 >> 7 == 0b1_1111_0001 { continue }
            if o.1 >> 11 >= 0b11101 { live = 0; continue }          // calls do not pass flags
            let (s, u) = thumb_flags(o.1);
            o.2 = live & s;
            live = live & !s | u;
        }
        let n = ops.len();
        let mut second = false;
        for i in 0..n {
            let (pc, h, need) = ops[i];
            if std::mem::take(&mut second) { continue }
            if h >> 11 == 0b11110 && i + 1 < n {
                // bl and blx. Bits J1 and J2 extend the range to 16 MB in either direction.
                let l = ops[i + 1].1;
                if l >> 14 != 3 { self.unknown(pc, (h as u32) << 16 | l as u32); return self.align(); }
                self.st_imm(14, (pc + 4) | 1);
                self.host = Host::None;
                let to = bl_target(pc, h, l);
                match self.inlined(to) {
                    Some(Inline::Code(f)) => { f(self); self.host = Host::None; second = true; continue }
                    Some(Inline::Host(f)) => { self.b(&[0x48, 0x89, 0xd9]); self.call_host(f); self.host = Host::None; second = true; continue }
                    None => { let to = self.through(to); self.jump(to) }
                }
                return self.align();
            }
            if h >> 7 == 0b1_1111_0001 && i + 1 < n {
                // ldr, str and their byte and halfword forms with a 12-bit offset. The community patches use strb.
                let (l, size) = (ops[i + 1].1 as u32, 1u8 << (h >> 5 & 3));
                self.ld(0, h as u32 & 15);
                if h & 0x10 != 0 { self.load(1, size, false, (l & 0xfff) as i32); self.st(l >> 12, 1) } else { self.ld(1, l >> 12); self.store(1, size, (l & 0xfff) as i32) }
                self.host = Host::None;
                second = true;
                continue;
            }
            if self.thumb(pc, h, need) { return self.align(); }
        }
        self.jump(pc | 1);
        self.align();
    }

    /// Emit one instruction. True when it ended the block.
    fn thumb(&mut self, pc: u32, h: u16, need: u8) -> bool {
        let before = std::mem::replace(&mut self.host, Host::None);
        let h32 = h as u32;
        let (lo, mid) = (h32 & 7, h32 >> 3 & 7);
        match h >> 12 {
            0 | 1 => {
                let (op, n) = (h32 >> 11 & 3, h32 >> 6 & 31);
                if op == 3 {                                  // add/sub register or 3-bit immediate
                    self.ld(0, mid);
                    let sub = h & 0x200 != 0;
                    if h & 0x400 != 0 { self.imm(if sub { 5 } else { 0 }, 0, n & 7) } else { self.rm(if sub { 0x2b } else { 0x03 }, 0, n & 7) }
                    self.st(lo, 0);
                    self.save_flags(need, if sub { Host::Sub } else { Host::Add });
                } else { self.ld(0, mid); self.shift_imm(op, n, need & MC != 0); let k = self.host; self.st(lo, 0); self.shift_flags(need, k) }
            }
            2 | 3 => {
                let (rd, v) = (h32 >> 8 & 7, h32 & 255);
                match h32 >> 11 & 3 {
                    0 => {
                        self.st_imm(rd, v);
                        if need & MN != 0 { self.b(&[0xc6, 0x43, F_N, 0]) }
                        if need & MZ != 0 { self.b(&[0xc6, 0x43, F_Z, (v == 0) as u8]) }
                    }
                    1 => { self.ld(0, rd); self.imm(7, 0, v); self.save_flags(need, Host::Sub) }
                    2 => { self.ld(0, rd); self.imm(0, 0, v); self.st(rd, 0); self.save_flags(need, Host::Add) }
                    _ => { self.ld(0, rd); self.imm(5, 0, v); self.st(rd, 0); self.save_flags(need, Host::Sub) }
                }
            }
            4 if h >> 10 == 0b010000 => self.thumb_alu(h32 >> 6 & 15, lo, mid, need),
            4 if h >> 10 == 0b010001 => {
                let (d, s) = (lo | h32 >> 4 & 8, h32 >> 3 & 15);
                let read = |j: &mut Jit, r: u8, g: u32| if g == 15 { j.mov_imm(r, pc + 4) } else { j.ld(r, g) };
                match h32 >> 8 & 3 {
                    0 => { read(self, 0, d); read(self, 1, s); self.rr(0x01, 0, 1); if d == 15 { self.imm(1, 0, 1); self.jump_reg(); return true } self.st(d, 0) }
                    1 => { read(self, 0, d); read(self, 1, s); self.rr(0x39, 0, 1); self.save_flags(need, Host::Sub) }
                    2 => { read(self, 0, s); if d == 15 { self.imm(1, 0, 1); self.jump_reg(); return true } self.st(d, 0) }
                    _ => {
                        read(self, 0, s);
                        if h & 0x80 != 0 { self.st_imm(14, pc + 3) }
                        self.jump_reg();
                        return true;
                    }
                }
            }
            4 => {                                            // literal load: the library's code is read-only
                let at = ((pc + 4) & !3) + (h32 & 255) * 4;
                self.st_imm(h32 >> 8 & 7, mem::r32(at));
            }
            5 => {
                self.ld(0, mid); self.rm(0x03, 0, h32 >> 6 & 7);
                match h32 >> 9 & 7 {
                    0 => { self.ld(1, lo); self.store(1, 4, 0) }
                    1 => { self.ld(1, lo); self.store(1, 2, 0) }
                    2 => { self.ld(1, lo); self.store(1, 1, 0) }
                    3 => { self.load(1, 1, true, 0); self.st(lo, 1) }
                    4 => { self.load(1, 4, false, 0); self.st(lo, 1) }
                    5 => { self.load(1, 2, false, 0); self.st(lo, 1) }
                    6 => { self.load(1, 1, false, 0); self.st(lo, 1) }
                    _ => { self.load(1, 2, true, 0); self.st(lo, 1) }
                }
            }
            6 | 7 | 8 => {
                let n = h32 >> 6 & 31;
                let (size, off) = match h >> 12 { 6 => (4, n * 4), 7 => (1, n), _ => (2, n * 2) };
                self.ld(0, mid);
                if h & 0x800 != 0 { self.load(1, size, false, off as i32); self.st(lo, 1) } else { self.ld(1, lo); self.store(1, size, off as i32) }
            }
            9 => {
                let (rd, off) = (h32 >> 8 & 7, (h32 & 255) as i32 * 4);
                self.ld(0, 13);
                if h & 0x800 != 0 { self.load(1, 4, false, off); self.st(rd, 1) } else { self.ld(1, rd); self.store(1, 4, off) }
            }
            10 => {
                let (rd, off) = (h32 >> 8 & 7, (h32 & 255) * 4);
                if h & 0x800 != 0 { self.ld(0, 13); if off != 0 { self.imm(0, 0, off) } self.st(rd, 0) } else { self.st_imm(rd, ((pc + 4) & !3) + off) }
            }
            11 => match h32 >> 8 & 15 {
                0 => { self.ld(0, 13); self.imm(if h & 0x80 != 0 { 5 } else { 0 }, 0, (h32 & 127) * 4); self.st(13, 0) }
                4 | 5 => {
                    let list = h32 & 255 | (h32 & 0x100) << 6;
                    let n = list.count_ones();
                    self.ld(0, 13); self.imm(5, 0, n * 4);
                    let mut off = 0;
                    for g in 0..15 { if list >> g & 1 != 0 { self.ld(1, g); self.store(1, 4, off); off += 4 } }
                    self.st(13, 0);
                }
                12 | 13 => {
                    self.ld(0, 13);
                    let mut off = 0;
                    for g in 0..8 { if h32 >> g & 1 != 0 { self.load(1, 4, false, off); self.st(g, 1); off += 4 } }
                    if h & 0x100 != 0 {
                        self.load(2, 4, false, off);
                        self.imm(0, 0, off as u32 + 4); self.st(13, 0);
                        self.rr(0x89, 0, 2);
                        self.jump_reg();
                        return true;
                    }
                    self.imm(0, 0, off as u32); self.st(13, 0);
                }
                2 => {                                        // sxth sxtb uxth uxtb
                    self.rm(0x8b, 1, mid);
                    let op = [0xbf, 0xbe, 0xb7, 0xb6][(h32 >> 6 & 3) as usize];
                    self.b(&[0x0f, op, 0xc1]); self.st(lo, 0);
                }
                10 => {
                    self.ld(0, mid); self.b(&[0x0f, 0xc8]);
                    if h32 >> 6 & 3 == 1 { self.sh(1, 0, 16) }
                    self.st(lo, 0);
                }
                15 => {}
                _ => { self.unknown(pc, h32); return true }
            },
            12 => {
                let rb = h32 >> 8 & 7;
                self.ld(0, rb);
                let mut off = 0;
                for g in 0..8 {
                    if h32 >> g & 1 == 0 { continue }
                    if h & 0x800 != 0 { self.load(1, 4, false, off); self.st(g, 1) } else { self.ld(1, g); self.store(1, 4, off) }
                    off += 4;
                }
                if h & 0x800 == 0 || h32 >> rb & 1 == 0 { self.imm(0, 0, off as u32); self.st(rb, 0) }
            }
            13 => {
                let cond = h32 >> 8 & 15;
                if cond >= 14 { self.unknown(pc, h32); return true }
                self.host = before;
                let cc = self.test(cond);
                let taken = self.skip(cc);
                self.jump((pc + 2) | 1);
                self.land(taken);
                self.jump(cond_target(pc, h) | 1);
                return true;
            }
            14 if h & 0x800 == 0 => { self.jump(branch_target(pc, h) | 1); return true }
            _ => { self.unknown(pc, h32); return true }
        }
        false
    }

    /// eax = eax shifted by an encoded immediate. Leaves self.host describing the flags.
    fn shift_imm(&mut self, op: u32, n: u32, carry: bool) {
        self.host = Host::Shift;
        match (op, n) {
            (0, 0) => { self.host = Host::Logic; }
            (0, _) => self.sh(4, 0, n),
            (1, 0) => {
                if carry { self.sh(4, 0, 1); self.b(&[0x0f, 0x92, 0x43, F_C]) }
                self.rr(0x31, 0, 0); self.host = Host::Logic;
            }
            (1, _) => self.sh(5, 0, n),
            (_, 0) => {
                self.sh(7, 0, 31);
                if carry { self.rr(0x85, 0, 0); self.b(&[0x0f, 0x98, 0x43, F_C]) }
                self.host = Host::Logic;
            }
            _ => self.sh(7, 0, n),
        }
    }
    fn shift_flags(&mut self, need: u8, kind: Host) {
        if kind == Host::Logic { self.rr(0x85, 0, 0) }
        self.save_flags(need, kind);
    }

    fn thumb_alu(&mut self, op: u32, rd: u32, rs: u32, need: u8) {
        match op {
            0 | 1 | 12 => {
                self.ld(0, rd); self.rm(match op { 0 => 0x23, 1 => 0x33, _ => 0x0b }, 0, rs); self.st(rd, 0);
                self.save_flags(need, Host::Logic)
            }
            2 | 3 | 4 | 7 => {
                self.ld(0, rd); self.ld(1, rs);
                self.shift_reg(match op { 7 => 3, _ => op - 2 }, need & MC != 0);
                self.st(rd, 0);
                self.rr(0x85, 0, 0);
                self.save_flags(need & (MN | MZ), Host::Logic);
            }
            5 => { self.ld(0, rd); self.carry_in(); self.rm(0x13, 0, rs); self.st(rd, 0); self.save_flags(need, Host::Add) }
            6 => { self.ld(0, rd); self.carry_in(); self.b(&[0xf5]); self.rm(0x1b, 0, rs); self.st(rd, 0); self.save_flags(need, Host::Sub) }
            8 => { self.ld(0, rd); self.rm(0x85, 0, rs); self.save_flags(need, Host::Logic) }
            9 => { self.ld(0, rs); self.b(&[0xf7, 0xd8]); self.st(rd, 0); self.save_flags(need, Host::Sub) }
            10 => { self.ld(0, rd); self.rm(0x3b, 0, rs); self.save_flags(need, Host::Sub) }
            11 => { self.ld(0, rd); self.rm(0x03, 0, rs); self.save_flags(need, Host::Add) }
            13 => { self.ld(0, rd); self.b(&[0x0f, 0xaf, 0x43, (rs * 4) as u8]); self.st(rd, 0); self.rr(0x85, 0, 0); self.save_flags(need, Host::Logic) }
            14 => { self.ld(0, rs); self.b(&[0xf7, 0xd0]); self.rm(0x23, 0, rd); self.st(rd, 0); self.save_flags(need, Host::Logic) }
            _ => { self.ld(0, rs); self.b(&[0xf7, 0xd0]); self.st(rd, 0); if need != 0 { self.rr(0x85, 0, 0) } self.save_flags(need, Host::Logic) }
        }
    }

    /// eax = eax shifted by the low byte of ecx. op: 0 lsl, 1 lsr, 2 asr, 3 ror. Stores the guest carry when asked.
    fn shift_reg(&mut self, op: u32, carry: bool) {
        self.b(&[0x0f, 0xb6, 0xc9]);                          // movzx ecx,cl
        if op == 3 {
            self.sh_cl(1, 0);
            if carry {
                self.rr(0x85, 1, 1); let s = self.skip(4);    // amount 0 keeps the carry
                self.b(&[0x0f, 0xba, 0xe0, 31, 0x0f, 0x92, 0x43, F_C]);
                self.land(s);
            }
            return;
        }
        self.rr(0x89, 8, 1);                                  // r8d = amount
        self.b(&[0xba]); self.d(63);
        self.b(&[0x83, 0xf9, 63, 0x0f, 0x47, 0xca]);          // cmp ecx,63; cmova ecx,edx
        match op {
            0 => {
                self.b(&[0x48, 0xd3, 0xe0]);                  // shl rax,cl
                if carry {
                    self.b(&[0x45, 0x85, 0xc0]); let s = self.skip(4);
                    self.b(&[0x48, 0x0f, 0xba, 0xe0, 32, 0x0f, 0x92, 0x43, F_C]); // bt rax,32
                    self.land(s);
                }
            }
            _ => {
                if op == 2 { self.b(&[0x48, 0x63, 0xc0]) }    // movsxd rax,eax
                self.b(&[0x48, 0x01, 0xc0]);                  // rax = value * 2, so bit 0 receives the carry
                self.b(&[0x48, 0xd3, if op == 1 { 0xe8 } else { 0xf8 }]);
                if carry {
                    self.b(&[0x45, 0x85, 0xc0]); let s = self.skip(4);
                    self.b(&[0x0f, 0xba, 0xe0, 0, 0x0f, 0x92, 0x43, F_C]);
                    self.land(s);
                }
                self.b(&[0x48, 0xd1, if op == 1 { 0xe8 } else { 0xf8 }]);
            }
        }
    }
}

enum Inline { Code(fn(&mut Jit)), Host(u64) }
/// Target of a bl or blx pair, with the Thumb bit. Bits J1 and J2 extend the range to 16 MB in either direction.
fn bl_target(pc: u32, h: u16, l: u16) -> u32 {
    let (h, s) = (h as u32, l as u32);
    let sign = h >> 10 & 1;
    let bit = |k: u32| (s >> k & 1 ^ sign) ^ 1;
    let off = sign << 24 | bit(13) << 23 | bit(11) << 22 | (h & 0x3ff) << 12 | (s & 0x7ff) << 1;
    let to = (pc + 4).wrapping_add(((off << 7) as i32 >> 7) as u32);
    if s & 0x1000 != 0 { to | 1 } else { to & !3 }
}
fn cond_target(pc: u32, h: u16) -> u32 { (pc + 4).wrapping_add(((h as u8 as i8 as i32) * 2) as u32) }
fn branch_target(pc: u32, h: u16) -> u32 { (pc + 4).wrapping_add((((h as i32) << 21) >> 20) as u32) }
fn thumb_ends(h: u16) -> bool {
    h >> 12 == 0xd || h >> 12 >= 0xe || h >> 8 == 0xbd || h >> 8 == 0x47 || h >> 8 == 0xbe
        || (h >> 10 == 0b010001 && h & 0x300 != 0x100 && h & 0x87 == 0x87)
}
fn cond_uses(c: u32) -> u8 { match c >> 1 { 0 => MZ, 1 => MC, 2 => MN, 3 => MV, 4 => MC | MZ, 5 => MN | MV, 6 => MN | MV | MZ, _ => 0 } }
/// Flags an instruction writes and reads.
fn thumb_flags(h: u16) -> (u8, u8) {
    match h >> 13 {
        0 => match (h >> 11, h >> 6 & 31) { (3, _) => (15, 0), (0, 0) => (MN | MZ, 0), _ => (MN | MZ | MC, 0) },
        1 => if h >> 11 & 3 == 0 { (MN | MZ, 0) } else { (15, 0) },
        2 if h >> 10 == 0b010000 => match h >> 6 & 15 { 2 | 3 | 4 | 7 => (MN | MZ | MC, MC), 5 | 6 => (15, MC), 9 | 10 | 11 => (15, 0), _ => (MN | MZ, 0) },
        2 if h >> 8 == 0b01000101 => (15, 0),
        6 if h >> 12 == 0xd => (0, cond_uses(h as u32 >> 8 & 15)),
        _ => (0, 0),
    }
}
/// Flags that code at pc may still read before writing them.
fn thumb_live(mut pc: u32, depth: u32) -> u8 {
    let (mut live, mut known) = (0, 0);
    for _ in 0..10 {
        let h = mem::r16(pc);
        if h >> 7 == 0b1_1111_0001 { pc += 4; continue }
        let (s, u) = thumb_flags(h);
        live |= u & !known;
        known |= s;
        if known == 15 { return live; }
        if h >> 12 == 0xd { return if depth < 2 { live | (thumb_live(cond_target(pc, h), depth + 1) | thumb_live(pc + 2, depth + 1)) & !known } else { live | 15 & !known }; }
        if h >> 11 == 0b11100 { if depth >= 3 { break } return live | thumb_live(branch_target(pc, h), depth + 1) & !known; }
        if h >> 11 >= 0b11101 || thumb_ends(h) { return live; }   // calls and returns do not pass flags
        pc += 2;
    }
    live | 15 & !known
}
include!("arm.rs");
