//! Argument passing between ARM code and host functions.
use crate::{jit::{Ctx, Hle}, mem};
use std::collections::HashMap;

/// Reads arguments in the order the ARM calling convention passes them.
pub struct Args { pub c: *mut Ctx, i: u32 }
impl Args {
    pub fn new(c: *mut Ctx) -> Self { Args { c, i: 0 } }
    /// Hand the remaining arguments to a formatter.
    pub fn take(&mut self) -> Args { Args { c: self.c, i: self.i } }
    pub fn ctx(&self) -> &'static mut Ctx { unsafe { &mut *self.c } }
    pub fn u(&mut self) -> u32 {
        let c = self.ctx();
        let v = if self.i < 4 { c.r[self.i as usize] } else { mem::r32(c.r[13] + (self.i - 4) * 4) };
        self.i += 1;
        v
    }
    pub fn i(&mut self) -> i32 { self.u() as i32 }
    pub fn f(&mut self) -> f32 { f32::from_bits(self.u()) }
    pub fn l(&mut self) -> u64 { self.i = (self.i + 1) & !1; let lo = self.u() as u64; lo | (self.u() as u64) << 32 }
    pub fn d(&mut self) -> f64 { f64::from_bits(self.l()) }
    pub fn s(&mut self) -> String { let a = self.u(); mem::text(a) }
    pub fn b(&mut self) -> &'static [u8] { let a = self.u(); mem::slice(a, mem::len(a)) }
}
/// Variadic arguments: either the rest of a call, or a va_list in memory.
pub enum Va { Call(Args), List(u32) }
impl Va {
    pub fn u(&mut self) -> u32 { match self { Va::Call(a) => a.u(), Va::List(p) => { let v = mem::r32(*p); *p += 4; v } } }
    pub fn l(&mut self) -> u64 { match self { Va::Call(a) => a.l(), Va::List(p) => { *p = (*p + 7) & !7; let v = mem::r64(*p); *p += 8; v } } }
}
pub trait Ret { fn put(self, c: &mut Ctx); }
impl Ret for () { fn put(self, _: &mut Ctx) {} }
impl Ret for u32 { fn put(self, c: &mut Ctx) { c.r[0] = self } }
impl Ret for i32 { fn put(self, c: &mut Ctx) { c.r[0] = self as u32 } }
impl Ret for bool { fn put(self, c: &mut Ctx) { c.r[0] = self as u32 } }
impl Ret for f32 { fn put(self, c: &mut Ctx) { c.r[0] = self.to_bits() } }
impl Ret for u64 { fn put(self, c: &mut Ctx) { c.r[0] = self as u32; c.r[1] = (self >> 32) as u32 } }
impl Ret for i64 { fn put(self, c: &mut Ctx) { (self as u64).put(c) } }
impl Ret for f64 { fn put(self, c: &mut Ctx) { self.to_bits().put(c) } }
pub type Table = HashMap<&'static str, Hle>;

/// Define host functions: `name => |a| expression;`
#[macro_export]
macro_rules! host { ($map:expr; $($name:ident => |$a:ident| $body:expr;)*) => { $( {
    extern "win64" fn f(c: *mut $crate::jit::Ctx) {
        #[allow(unused_mut)] let mut args = $crate::abi::Args::new(c);
        #[allow(unused_variables)] let $a = &mut args;
        let r = $body;
        $crate::abi::Ret::put(r, unsafe { &mut *c });
    }
    $map.insert(stringify!($name), f as $crate::jit::Hle);
} )* } }
