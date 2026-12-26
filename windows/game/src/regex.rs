//! A small backtracking matcher for the patterns the local server uses.
#[derive(Debug, Clone)]
enum Node { Char(char), Any, Set(Vec<(char, char)>, bool), Group(Vec<Vec<Node>>, Option<usize>), Repeat(Box<Node>, u32, u32, bool), Start, End }
#[derive(Debug)]
pub struct Regex { alts: Vec<Vec<Node>>, pub groups: usize, dot_all: bool }
pub type Caps = Vec<Option<(usize, usize)>>;

struct Parser { p: Vec<char>, i: usize, groups: usize, dot_all: bool }
impl Parser {
    fn alts(&mut self) -> Vec<Vec<Node>> {
        let mut out = vec![Vec::new()];
        while self.i < self.p.len() && self.p[self.i] != ')' {
            if self.p[self.i] == '|' { self.i += 1; out.push(Vec::new()); continue }
            if self.p[self.i..].starts_with(&['\\', 'Q']) {
                self.i += 2;
                while self.i < self.p.len() && !self.p[self.i..].starts_with(&['\\', 'E']) { out.last_mut().unwrap().push(Node::Char(self.p[self.i])); self.i += 1 }
                self.i += 2;
                continue;
            }
            if let Some(n) = self.atom() { let n = self.repeat(n); out.last_mut().unwrap().push(n) }
        }
        out
    }
    fn escape(&mut self) -> Vec<(char, char)> {
        let c = self.p[self.i]; self.i += 1;
        match c {
            'd' => vec![('0', '9')], 'w' => vec![('a', 'z'), ('A', 'Z'), ('0', '9'), ('_', '_')],
            's' => vec![(' ', ' '), ('\t', '\r')], 'n' => vec![('\n', '\n')], 't' => vec![('\t', '\t')], 'r' => vec![('\r', '\r')], _ => vec![(c, c)],
        }
    }
    fn atom(&mut self) -> Option<Node> {
        let c = self.p[self.i]; self.i += 1;
        Some(match c {
            '.' => Node::Any, '^' => Node::Start, '$' => Node::End,
            '\\' => { let s = self.escape(); if s.len() == 1 && s[0].0 == s[0].1 { Node::Char(s[0].0) } else { Node::Set(s, false) } }
            '[' => {
                let not = self.p[self.i] == '^';
                if not { self.i += 1 }
                let mut set = Vec::new();
                while self.p[self.i] != ']' {
                    let mut c = self.p[self.i]; self.i += 1;
                    if c == '\\' { let s = self.escape(); if s.len() > 1 || s[0].0 != s[0].1 { set.extend(s); continue } c = s[0].0 }
                    if self.p[self.i] == '-' && self.p[self.i + 1] != ']' { set.push((c, self.p[self.i + 1])); self.i += 2 } else { set.push((c, c)) }
                }
                self.i += 1;
                Node::Set(set, not)
            }
            '(' => {
                let mut id = None;
                if self.p[self.i..].starts_with(&['?', 's', ')']) { self.i += 3; self.dot_all = true; return None; }
                if self.p[self.i..].starts_with(&['?', ':']) { self.i += 2 } else { self.groups += 1; id = Some(self.groups) }
                let a = self.alts();
                self.i += 1;
                Node::Group(a, id)
            }
            _ => Node::Char(c),
        })
    }
    fn repeat(&mut self, n: Node) -> Node {
        let Some(&c) = self.p.get(self.i) else { return n };
        let (lo, hi) = match c {
            '*' => (0, u32::MAX), '+' => (1, u32::MAX), '?' => (0, 1),
            '{' => {
                let end = self.i + self.p[self.i..].iter().position(|c| *c == '}').unwrap();
                let s: String = self.p[self.i + 1..end].iter().collect();
                self.i = end;
                match s.split_once(',') { Some((a, "")) => (a.parse().unwrap(), u32::MAX), Some((a, b)) => (a.parse().unwrap(), b.parse().unwrap()), None => { let a = s.parse().unwrap(); (a, a) } }
            }
            _ => return n,
        };
        self.i += 1;
        let lazy = self.p.get(self.i) == Some(&'?');
        if lazy { self.i += 1 }
        Node::Repeat(Box::new(n), lo, hi, lazy)
    }
}
type Next<'a> = &'a mut dyn FnMut(usize, &mut Caps) -> bool;
impl Regex {
    pub fn new(p: &str) -> Regex {
        let mut s = Parser { p: p.chars().collect(), i: 0, groups: 0, dot_all: false };
        let alts = s.alts();
        Regex { alts, groups: s.groups, dot_all: s.dot_all }
    }
    fn one(&self, n: &Node, t: &[char], i: usize) -> bool {
        let Some(&c) = t.get(i) else { return false };
        match n { Node::Char(x) => *x == c, Node::Any => self.dot_all || c != '\n', Node::Set(s, not) => s.iter().any(|r| r.0 <= c && c <= r.1) != *not, _ => false }
    }
    fn seq(&self, n: &[Node], t: &[char], i: usize, caps: &mut Caps, next: Next) -> bool {
        let Some(first) = n.first() else { return next(i, caps) };
        let rest = &n[1..];
        match first {
            Node::Start => i == 0 && self.seq(rest, t, i, caps, next),
            Node::End => i == t.len() && self.seq(rest, t, i, caps, next),
            Node::Group(alts, id) => alts.iter().any(|a| {
                let old = caps.clone();
                if self.seq(a, t, i, caps, &mut |e, caps| { let keep = id.map(|g| std::mem::replace(&mut caps[g], Some((i, e)))); if self.seq(rest, t, e, caps, next) { return true; } if let (Some(g), Some(k)) = (id, keep) { caps[*g] = k } false }) { return true; }
                *caps = old;
                false
            }),
            Node::Repeat(x, lo, hi, lazy) => match **x {
                Node::Char(_) | Node::Any | Node::Set(..) => {
                    let mut k = 0;
                    if *lazy { loop { if k >= *lo && self.seq(rest, t, i + k as usize, caps, next) { return true; } if k >= *hi || !self.one(x, t, i + k as usize) { return false; } k += 1 } }
                    while k < *hi && self.one(x, t, i + k as usize) { k += 1 }
                    loop { if k < *lo { return false; } if self.seq(rest, t, i + k as usize, caps, next) { return true; } if k == 0 { return false; } k -= 1 }
                }
                _ => self.many(x, *lo, *hi, rest, t, i, caps, next),
            },
            x => self.one(x, t, i) && self.seq(rest, t, i + 1, caps, next),
        }
    }
    #[allow(clippy::too_many_arguments)]
    fn many(&self, x: &Node, lo: u32, hi: u32, rest: &[Node], t: &[char], i: usize, caps: &mut Caps, next: Next) -> bool {
        if hi > 0 && self.seq(std::slice::from_ref(x), t, i, caps, &mut |e, caps| (e > i || lo > 0) && self.many(x, lo.saturating_sub(1), if hi == u32::MAX { hi } else { hi - 1 }, rest, t, e, caps, next)) { return true; }
        lo == 0 && self.seq(rest, t, i, caps, next)
    }
    /// Match at one position. With `whole`, the match must reach the end.
    pub fn at(&self, t: &[char], i: usize, whole: bool) -> Option<Caps> {
        let mut caps: Caps = vec![None; self.groups + 1];
        let mut end = 0;
        let ok = self.alts.iter().any(|a| self.seq(a, t, i, &mut caps, &mut |e, _| { end = e; !whole || e == t.len() }));
        caps[0] = Some((i, end));
        ok.then_some(caps)
    }
    pub fn find(&self, t: &[char], from: usize) -> Option<Caps> { (from..=t.len()).find_map(|i| self.at(t, i, false)) }
    pub fn matches(&self, s: &str) -> bool { let t: Vec<char> = s.chars().collect(); self.at(&t, 0, true).is_some() }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn patterns() {
        let m = |p: &str, s: &str| Regex::new(p).matches(s);
        assert!(m("[0-9]{1,10}", "0123456789") && !m("[0-9]{1,10}", "01234567890") && !m("[0-9]{1,10}", ""));
        assert!(m("road_[0-9]+(_[0-9]+)?", "road_1_0") && m("road_[0-9]+(_[0-9]+)?", "road_12") && !m("road_[0-9]+(_[0-9]+)?", "road_1_"));
        assert!(m("queue_line_(?:center|[1-3]_(?:[0-6]|8|9|10|12))|(?:entrance|exit)_booth_[1-3]", "queue_line_2_12") && m("queue_line_(?:center|[1-3]_(?:[0-6]|8|9|10|12))|(?:entrance|exit)_booth_[1-3]", "exit_booth_3"));
        assert!(m("(?s).*\"image\"\\s*:\\s*\"Bundle/.*", "{\n \"image\" : \"Bundle/x\"\n}") && m("/[a-zA-Z0-9_/.-]+", "/a-b/c.zip"));
        let r = Regex::new("road_(\\d+)(?:_(\\d+))?");
        let t: Vec<char> = "xroad_12_7".chars().collect();
        let c = r.find(&t, 0).unwrap();
        assert_eq!((c[1], c[2]), (Some((6, 8)), Some((9, 10))));
    }
}
