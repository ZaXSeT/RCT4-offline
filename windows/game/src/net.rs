//! Sockets. The game talks to a park server on 127.0.0.1:8192. That server is a function in this program,
//! so no real network connection is ever opened. Every other address is refused.
use crate::{abi::Table, files, host, jit::Ctx, mem, server};
use std::collections::HashMap;
use std::sync::Mutex;

#[derive(Default)]
struct Sock { open: bool, sent: Vec<u8>, reply: Vec<u8>, pos: usize, last: bool }
static SOCKS: Mutex<Option<HashMap<i32, Sock>>> = Mutex::new(None);
fn with<T>(fd: i32, f: impl FnOnce(&mut Sock) -> T) -> Option<T> { SOCKS.lock().unwrap().get_or_insert_with(HashMap::new).get_mut(&fd).map(f) }
fn fail(c: &Ctx, e: u32) -> i32 { files::errno(c, e); -1 }

fn send(c: &Ctx, fd: i32, d: &[u8]) -> i32 {
    let ready = with(fd, |s| {
        if !s.open { return None; }
        s.sent.extend(d);
        server::complete(&s.sent).map(|n| s.sent.drain(..n).collect::<Vec<u8>>())
    });
    match ready {
        None => files::fd_write(fd, d),
        Some(None) => match with(fd, |s| s.open) { Some(true) => d.len() as i32, _ => fail(c, 32) },
        Some(Some(req)) => {
            let (reply, last) = server::handle(&req);
            with(fd, |s| { s.reply.extend(reply); s.last = last });
            d.len() as i32
        }
    }
}
fn recv(c: &Ctx, fd: i32, d: &mut [u8], peek: bool) -> i32 {
    match with(fd, |s| {
        let n = (s.reply.len() - s.pos).min(d.len());
        d[..n].copy_from_slice(&s.reply[s.pos..s.pos + n]);
        if !peek { s.pos += n; if s.pos == s.reply.len() { s.reply = Vec::new(); s.pos = 0 } }
        if n == 0 && !s.last && s.open { -1 } else { n as i32 }
    }) {
        None => files::fd_read(fd, d),
        Some(-1) => { std::thread::sleep(std::time::Duration::from_millis(5)); fail(c, 11) }
        Some(n) => n,
    }
}
fn readable(fd: i32) -> bool { with(fd, |s| s.pos < s.reply.len() || s.last).unwrap_or(true) }

pub fn register(t: &mut Table) {
    host! { t;
        socket => |a| { let mut g = SOCKS.lock().unwrap(); let g = g.get_or_insert_with(HashMap::new); let fd = (3..).find(|k| !g.contains_key(k)).unwrap(); g.insert(fd, Sock::default()); fd };
        connect => |a| {
            let (fd, p) = (a.i(), a.u());
            let port = u16::from_be_bytes([mem::r8(p + 2), mem::r8(p + 3)]);
            let ip = [mem::r8(p + 4), mem::r8(p + 5), mem::r8(p + 6), mem::r8(p + 7)];
            if mem::r16(p) == 2 && ip == [127, 0, 0, 1] && port == 8192 { with(fd, |s| s.open = true); 0 }
            else { if mem::r16(p) == 2 { crate::log::once(&format!("refused connection to {ip:?}:{port}")) } fail(a.ctx(), 111) }
        };
        send => |a| { let (fd, p, n) = (a.i(), a.u(), a.u()); send(a.ctx(), fd, mem::slice(p, n)) };
        sendto => |a| { let (fd, p, n) = (a.i(), a.u(), a.u()); send(a.ctx(), fd, mem::slice(p, n)) };
        write => |a| { let (fd, p, n) = (a.i(), a.u(), a.u()); send(a.ctx(), fd, mem::slice(p, n)) };
        writev => |a| { let (fd, v, n) = (a.i(), a.u(), a.u()); let mut t = 0; for i in 0..n { let r = send(a.ctx(), fd, mem::slice(mem::r32(v + i * 8), mem::r32(v + i * 8 + 4))); if r < 0 { break } t += r } t };
        recv => |a| { let (fd, p, n, f) = (a.i(), a.u(), a.u(), a.u()); recv(a.ctx(), fd, mem::slice(p, n), f & 2 != 0) };
        recvfrom => |a| { let (fd, p, n, f) = (a.i(), a.u(), a.u(), a.u()); recv(a.ctx(), fd, mem::slice(p, n), f & 2 != 0) };
        read => |a| { let (fd, p, n) = (a.i(), a.u(), a.u()); recv(a.ctx(), fd, mem::slice(p, n), false) };
        close => |a| { let fd = a.i(); if SOCKS.lock().unwrap().get_or_insert_with(HashMap::new).remove(&fd).is_some() || files::fd_close(fd) { 0 } else { -1 } };
        shutdown => |a| { let fd = a.i(); with(fd, |s| { s.open = false; s.last = true }); 0 };
        bind => |a| fail(a.ctx(), 13); listen => |a| fail(a.ctx(), 13); accept => |a| fail(a.ctx(), 11);
        setsockopt => |a| 0;
        getsockopt => |a| { a.u(); a.u(); a.u(); let (p, l) = (a.u(), a.u()); if p != 0 && mem::r32(l) >= 4 { mem::w32(p, 0) } 0 };
        getsockname => |a| { a.u(); let (p, l) = (a.u(), a.u()); address(p, 40000); mem::w32(l, 16); 0 };
        getpeername => |a| { a.u(); let (p, l) = (a.u(), a.u()); address(p, 8192); mem::w32(l, 16); 0 };
        ioctl => |a| { let (fd, k, p) = (a.i(), a.u(), a.u()); if k == 0x8912 { mem::w32(p, 0) }          // no network adapters
            if k == 0x541b { mem::w32(p, with(fd, |s| (s.reply.len() - s.pos) as u32).unwrap_or(0)) } 0 };
        fcntl => |a| 0;
        select => |a| {
            let (n, r, w, e, t) = (a.i(), a.u(), a.u(), a.u(), a.u());
            let limit = if t == 0 { 2000 } else { mem::r32(t) * 1000 + mem::r32(t + 4) / 1000 };
            let words = (n as u32).div_ceil(32);
            let get = |p: u32, fd: i32| p != 0 && mem::r32(p + fd as u32 / 32 * 4) >> (fd % 32) & 1 != 0;
            let begin = std::time::Instant::now();
            loop {
                let (mut rs, mut ws) = (vec![], vec![]);
                for fd in 0..n { if get(r, fd) && readable(fd) { rs.push(fd) } if get(w, fd) { ws.push(fd) } }
                if !rs.is_empty() || !ws.is_empty() || begin.elapsed().as_millis() as u32 >= limit {
                    for p in [r, w, e] { if p != 0 { for i in 0..words { mem::w32(p + i * 4, 0) } } }
                    for (p, v) in [(r, &rs), (w, &ws)] { for fd in v { let q = p + *fd as u32 / 32 * 4; mem::w32(q, mem::r32(q) | 1 << (fd % 32)) } }
                    break (rs.len() + ws.len()) as i32;
                }
                std::thread::sleep(std::time::Duration::from_millis(2));
            }
        };
        poll => |a| {
            let (p, n, t) = (a.u(), a.u(), a.i());
            let begin = std::time::Instant::now();
            loop {
                let mut k = 0;
                for i in 0..n { let q = p + i * 8; let ev = mem::r16(q + 4); let mut re = 0; if ev & 1 != 0 && readable(mem::r32(q) as i32) { re |= 1 } if ev & 4 != 0 { re |= 4 } mem::w16(q + 6, re); if re != 0 { k += 1 } }
                if k > 0 || t >= 0 && begin.elapsed().as_millis() as i32 >= t { break k; }
                std::thread::sleep(std::time::Duration::from_millis(2));
            }
        };
        inet_pton => |a| { let (f, s, p) = (a.u(), a.s(), a.u()); match s.parse::<std::net::Ipv4Addr>() { Ok(ip) if f == 2 => { mem::put(p, &ip.octets()); 1 } _ => 0 } };
        inet_aton => |a| { let (s, p) = (a.s(), a.u()); match s.parse::<std::net::Ipv4Addr>() { Ok(ip) => { mem::put(p, &ip.octets()); 1 } _ => 0 } };
        gethostname => |a| { let (p, n) = (a.u(), a.u()); if n > 9 { mem::put_text(p, b"localhost") } 0 };
        getaddrinfo => |a| {
            let (host, _, _, out) = (a.u(), a.u(), a.u(), a.u());
            let name = if host == 0 { "127.0.0.1".into() } else { mem::text(host) };
            let ip = if name == "localhost" { Some(std::net::Ipv4Addr::LOCALHOST) } else { name.parse().ok() };
            match ip {
                None => { crate::log::once(&format!("name lookup refused: {name}")); 8 }
                Some(ip) => {                         // flags family type protocol length canonname addr next
                    let p = mem::calloc(48);
                    for (i, v) in [0, 2, 1, 6, 16, 0, p + 32, 0].iter().enumerate() { mem::w32(p + i as u32 * 4, *v) }
                    mem::w16(p + 32, 2); mem::put(p + 36, &ip.octets()); mem::w32(out, p); 0
                }
            }
        };
        freeaddrinfo => |a| { let p = a.u(); mem::free(p) };
        getnameinfo => |a| 8; if_indextoname => |a| 0; if_nametoindex => |a| 0; getservbyname => |a| 0; __get_h_errno => |a| a.ctx().errno;
    }
}
fn address(p: u32, port: u16) { mem::slice(p, 16).fill(0); mem::w16(p, 2); mem::put(p + 2, &port.to_be_bytes()); mem::put(p + 4, &[127, 0, 0, 1]) }
