// SPDX-License-Identifier: MIT
//! What the app does with files, and what it must never do. Nothing here knows the unit: `Disk` is the way to it (ce.rs), and a folder of
//! the PC in the tests (tests/files.rs).
//!
//! Names stay UTF-16 as the disk has them, also when they are no valid text: a name that was changed on the way would be another file.
//! Nothing is ever overwritten: a name that is taken gets a number. A copy has the ending PART until it is whole.
use alloc::{format, vec, vec::Vec};
use core::cmp::Ordering;

pub type Wide = Vec<u16>;
pub fn wide(s: &str) -> Wide { s.encode_utf16().collect() }

pub struct Entry { pub name: Wide, pub dir: bool, pub hidden: bool, pub size: u64, /** 100 ns since 1601, UTC; 0: not known */ pub time: u64 }

/// Errors are the system's numbers, or one of those below.
pub trait Disk {
    type File;
    /// `each` returns false to end it.
    fn list(&self, dir: &[u16], each: &mut dyn FnMut(Entry) -> bool) -> Result<(), u32>;
    fn stat(&self, path: &[u16]) -> Option<Entry>;
    fn open(&self, path: &[u16]) -> Result<Self::File, u32>;
    /// 0 at the end
    fn read(&self, f: &mut Self::File, to: &mut [u8]) -> Result<usize, u32>;
    /// Fails with EXISTS if there is one.
    fn create(&self, path: &[u16]) -> Result<Self::File, u32>;
    fn write(&self, f: &mut Self::File, bytes: &[u8]) -> Result<(), u32>;
    /// On the disk for good, with the time of the original
    fn finish(&self, f: Self::File, time: u64) -> Result<(), u32>;
    fn mkdir(&self, path: &[u16]) -> Result<(), u32>;
    /// Also one that is marked read-only
    fn unlink(&self, path: &[u16]) -> Result<(), u32>;
    fn rmdir(&self, path: &[u16]) -> Result<(), u32>;
    /// On one volume. Fails if `to` is there.
    fn rename(&self, from: &[u16], to: &[u16]) -> Result<(), u32>;
    /// free, size
    fn space(&self, dir: &[u16]) -> Option<(u64, u64)>;
}

pub const EXISTS: u32 = 80;
pub const FULL: u32 = 112;
pub const TOO_LONG: u32 = 206;
pub const PROTECTED: u32 = 100_001;
pub const INSIDE: u32 = 100_002;
pub const SAME_PLACE: u32 = 100_003;
pub const GONE: u32 = 2;

/* ---- paths ---- */

const SLASH: u16 = b'\\' as u16;
const LONGEST: usize = 259;
const DEEPEST: u32 = 64;
pub const PART: &str = ".ihupart";
/// Left free on the hard disk, which the unit needs too
pub const RESERVE: u64 = 200 << 20;

fn fold(c: u16) -> u16 { char::from_u32(c as u32).and_then(|c| { let mut l = c.to_lowercase(); let a = l.next()?; if l.next().is_some() { None } else { Some(a) } }).map_or(c, |l| if (l as u32) < 0x10000 { l as u32 as u16 } else { c }) }
/// As the disk compares names
pub fn same(a: &[u16], b: &[u16]) -> bool { a.len() == b.len() && a.iter().zip(b).all(|(a, b)| a == b || fold(*a) == fold(*b)) }

pub fn join(dir: &[u16], name: &[u16]) -> Wide {
    let mut p = dir.to_vec();
    if p.last() != Some(&SLASH) { p.push(SLASH) }
    p.extend_from_slice(name);
    p
}
/// The parts of a whole path. None if it is not one, or could mean another place than it says.
fn parts(path: &[u16]) -> Option<Vec<&[u16]>> {
    if path.first() != Some(&SLASH) || path.len() > LONGEST { return None }
    if path.len() == 1 { return Some(Vec::new()) }
    let p: Vec<&[u16]> = path[1..].split(|c| *c == SLASH).collect();
    p.iter().all(|n| good_name(n)).then_some(p)
}
fn good_name(n: &[u16]) -> bool {
    !n.is_empty() && !n.iter().all(|c| *c == b'.' as u16 || *c == b' ' as u16) && !n.iter().any(|c| *c < 32 || (*c < 128 && b"\\/:*?\"<>|".contains(&(*c as u8))))
}
pub fn split(path: &[u16]) -> Option<(&[u16], &[u16])> {
    parts(path).filter(|p| !p.is_empty())?;
    let at = path.iter().rposition(|c| *c == SLASH)?;
    Some((&path[..at.max(1)], &path[at + 1..]))
}
fn is_stick(name: &[u16]) -> bool { name.len() > 2 && same(&name[..2], &wide("UH")) && name[2..].iter().all(|c| (48..58).contains(c)) }

/// Where the app may change something: USB sticks, and its own folder. Everything else of the unit is only looked at.
pub struct Rules { pub own: Wide }
impl Rules {
    /// How many parts of the path stand for the place itself, which nobody may delete
    fn root(&self, path: &[u16]) -> Option<usize> {
        let (p, own) = (parts(path)?, parts(&self.own)?);
        if is_stick(p.first()?) { return Some(1) }
        (p.len() >= own.len() && !own.is_empty() && p.iter().zip(&own).all(|(a, b)| same(a, b))).then_some(own.len())
    }
    /// May something be put into this folder?
    pub fn accepts(&self, dir: &[u16]) -> bool { self.root(dir).is_some() }
    /// May this be moved away or deleted?
    pub fn gives(&self, path: &[u16]) -> bool { matches!((self.root(path), parts(path)), (Some(n), Some(p)) if p.len() > n) }
}

fn volume(path: &[u16]) -> &[u16] { path.get(1..).and_then(|p| p.split(|c| *c == SLASH).next()).unwrap_or(&[]) }
fn within(path: &[u16], dir: &[u16]) -> bool { path.len() >= dir.len() && same(&path[..dir.len()], dir) && (path.len() == dir.len() || path[dir.len()] == SLASH) }

/// `name`, or with a number if there is one already: "Trip (2).txt"
fn free_name<D: Disk>(d: &D, dir: &[u16], name: &[u16], folder: bool) -> Result<Wide, u32> {
    let dot = if folder { None } else { name.iter().rposition(|c| *c == b'.' as u16).filter(|i| *i > 0) }.unwrap_or(name.len());
    for n in 1..1000 {
        let mut p = join(dir, &name[..dot]);
        if n > 1 { p.extend(wide(&format!(" ({n})"))) }
        p.extend_from_slice(&name[dot..]);
        if p.len() > LONGEST { return Err(TOO_LONG) }
        if d.stat(&p).is_none() { return Ok(p) }
    }
    Err(EXISTS)
}

/* ---- a folder ---- */

/// Names as people order them: 2 before 10, large and small letters together
fn order(a: &[u16], b: &[u16]) -> Ordering {
    let digit = |c: &u16| (48..58).contains(c);
    let (mut i, mut j) = (0, 0);
    while i < a.len() && j < b.len() {
        if digit(&a[i]) && digit(&b[j]) {
            let run = |s: &[u16], mut k: usize| { while k < s.len() && s[k] == 48 { k += 1 } let from = k; while k < s.len() && digit(&s[k]) { k += 1 } (from, k) };
            let ((ai, ae), (bj, be)) = (run(a, i), run(b, j));
            let o = (ae - ai).cmp(&(be - bj)).then_with(|| a[ai..ae].cmp(&b[bj..be]));
            if o != Ordering::Equal { return o }
            (i, j) = (ae, be);
        } else {
            let o = fold(a[i]).cmp(&fold(b[j]));
            if o != Ordering::Equal { return o }
            i += 1; j += 1;
        }
    }
    (a.len() - i).cmp(&(b.len() - j)).then_with(|| a.cmp(b))
}

pub const MOST: usize = 5000;
/// Folders first. true: there are more than MOST
pub fn folder<D: Disk>(d: &D, dir: &[u16]) -> Result<(Vec<Entry>, bool), u32> {
    let (mut all, mut more) = (Vec::new(), false);
    d.list(dir, &mut |e| { if all.len() < MOST { all.push(e) } else { more = true } !more })?;
    all.sort_by(|a, b| b.dir.cmp(&a.dir).then_with(|| order(&a.name, &b.name)));
    Ok((all, more))
}

/// "2026-12-26 18:20", nothing if it is not known
pub fn date(time: u64) -> alloc::string::String {
    let minutes = time / 600_000_000;
    let (days, m) = ((minutes / 1440) as u32, (minutes % 1440) as u32);
    if time == 0 || days > 400_000 { return Default::default() }
    // days since 1601-01-01, the first day of 400 years that repeat; counted from March on, the odd day is the last one
    let z = days + 306; // days since 1600-03-01
    let (era, doe) = (z / 146_097, z % 146_097);
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let (day, month) = (doy - (153 * mp + 2) / 5 + 1, if mp < 10 { mp + 3 } else { mp - 9 });
    format!("{:04}-{month:02}-{day:02} {:02}:{:02}", 1600 + era * 400 + yoe + (month <= 2) as u32, m / 60, m % 60)
}

/* ---- copy, move, delete ---- */

#[derive(Clone, Copy, PartialEq, Debug)] pub enum What { Copy, Move, Delete }
#[derive(Default, Debug)] pub struct Report {
    /// Files done
    pub files: u32,
    /// Files that could not be read or taken away, and were left where they are
    pub skipped: u32,
    /// Items that are finished, from the first on: whoever tries again leaves them out
    pub items: u32,
    pub first: Wide,
    pub error: u32,
    pub stopped: bool,
}
pub trait Watch {
    fn stopped(&self) -> bool;
    fn progress(&self, files: u32, of: u32, permille: u32);
}

struct Work<'a, D: Disk, W: Watch> { d: &'a D, w: &'a W, what: What, report: Report, files: u32, bytes: u64, done: u64, buffer: Vec<u8>, /** why the first original could not be taken away */ refused: u32 }
/// Why it ends: an error, or 0 when the user stopped it
type Step = Result<(), u32>;

impl<D: Disk, W: Watch> Work<'_, D, W> {
    fn go_on(&self) -> Step { if self.w.stopped() { Err(0) } else { Ok(()) } }
    fn tell(&self) {
        let permille = if self.bytes > 0 { self.done.min(self.bytes) * 1000 / self.bytes } else { self.report.files as u64 * 1000 / self.files.max(1) as u64 };
        self.w.progress(self.report.files, self.files, permille.min(1000) as u32)
    }
    fn skip(&mut self, path: &[u16]) { if self.report.skipped == 0 { self.report.first = path.to_vec() } self.report.skipped += 1 }
    fn children(&self, dir: &[u16]) -> Result<Vec<Entry>, u32> { let mut v = Vec::new(); self.d.list(dir, &mut |e| { v.push(e); true })?; Ok(v) }

    fn weigh(&mut self, path: &[u16], e: &Entry, deep: u32) -> Step {
        self.go_on()?;
        if deep > DEEPEST { return Err(TOO_LONG) }
        if !e.dir { self.files += 1; self.bytes += e.size; return Ok(()) }
        for c in self.children(path).unwrap_or_default() { self.weigh(&join(path, &c.name), &c, deep + 1)? }
        Ok(())
    }

    fn copy(&mut self, from: &[u16], e: &Entry, to: &[u16], deep: u32) -> Step {
        self.go_on()?;
        if deep > DEEPEST || to.len() > LONGEST { return Err(TOO_LONG) }
        if !e.dir { return self.copy_file(from, e, to) }
        let Ok(inside) = self.children(from) else { self.skip(from); return Ok(()) };
        self.d.mkdir(to)?;
        for c in inside { self.copy(&join(from, &c.name), &c, &join(to, &c.name), deep + 1)? }
        Ok(())
    }

    fn copy_file(&mut self, from: &[u16], e: &Entry, to: &[u16]) -> Step {
        let mut part = to.to_vec();
        part.extend(wide(PART));
        if part.len() > LONGEST { return Err(TOO_LONG) }
        let Ok(mut source) = self.d.open(from) else { self.skip(from); self.done += e.size; return Ok(()) };
        let mut target = match self.d.create(&part) {
            Err(EXISTS | 183) => { self.d.unlink(&part)?; self.d.create(&part)? } // left by a copy that lost its power
            t => t?,
        };
        let before = self.done;
        let end = loop {
            if self.w.stopped() { break Err(0) }
            let n = match self.d.read(&mut source, &mut self.buffer) { Ok(0) => break Ok(true), Ok(n) => n, Err(_) => break Ok(false) };
            if let Err(e) = self.d.write(&mut target, &self.buffer[..n]) { break Err(e) }
            self.done += n as u64;
            self.tell();
        };
        let end = match end {
            Ok(true) => self.d.finish(target, e.time).and_then(|_| self.d.rename(&part, to)).map(|_| true),
            other => { drop(target); other }
        };
        self.done = before + e.size;
        if end != Ok(true) { let _ = self.d.unlink(&part); }
        match end { Ok(true) => self.report.files += 1, Ok(false) => self.skip(from), Err(e) => return Err(e) }
        self.tell();
        Ok(())
    }

    /// After a copy to another volume: takes away what has arrived whole, and only that. What stays is counted as left out.
    fn take_away(&mut self, from: &[u16], to: &[u16]) {
        let Some(e) = self.d.stat(from) else { return }; // as it is now: it may have grown since it was copied
        if !e.dir {
            let gone = match self.d.stat(to) { None => return, /* not copied, and counted then */ Some(t) if !t.dir && t.size == e.size => self.d.unlink(from), Some(_) => Err(0) };
            if let Err(e) = gone { self.report.files -= 1; self.skip(from); if self.refused == 0 { self.refused = e } }
            return;
        }
        for c in self.children(from).unwrap_or_default() { self.take_away(&join(from, &c.name), &join(to, &c.name)) }
        if let Err(e) = self.d.rmdir(from) { if self.refused == 0 && self.children(from).is_ok_and(|c| c.is_empty()) { self.refused = e } } // else a file in it has stayed
    }

    /// Takes back a copy that did not get whole. It is ours: free_name found nobody there.
    fn undo(&mut self, path: &[u16], deep: u32) {
        let Some(e) = self.d.stat(path) else { return };
        if !e.dir { let _ = self.d.unlink(path); return }
        if deep > DEEPEST { return }
        for c in self.children(path).unwrap_or_default() { self.undo(&join(path, &c.name), deep + 1) }
        let _ = self.d.rmdir(path);
    }

    fn delete(&mut self, path: &[u16], e: &Entry, deep: u32) -> Step {
        self.go_on()?;
        if deep > DEEPEST { return Err(TOO_LONG) }
        if e.dir {
            for c in self.children(path)? { self.delete(&join(path, &c.name), &c, deep + 1)? }
            return self.d.rmdir(path);
        }
        self.d.unlink(path)?;
        self.report.files += 1;
        self.bytes = 0; // by the number of files: a large one goes as fast as a small one
        self.tell();
        Ok(())
    }
}

/// `items` are whole paths, `to` a folder; not used by Delete. All of it is checked before anything is changed.
pub fn work<D: Disk, W: Watch>(d: &D, w: &W, rules: &Rules, what: What, items: &[Wide], to: &[u16]) -> Report {
    let mut k = Work { d, w, what, report: Report::default(), files: 0, bytes: 0, done: 0, buffer: Vec::new(), refused: 0 };
    if let Err(e) = all(&mut k, rules, items, to) { if e == 0 { k.report.stopped = true } else { k.report.error = e } }
    k.report
}

fn all<D: Disk, W: Watch>(k: &mut Work<D, W>, rules: &Rules, items: &[Wide], to: &[u16]) -> Step {
    let mut found = Vec::new();
    for path in items {
        let (dir, name) = split(path).ok_or(PROTECTED)?;
        if k.what != What::Copy && !rules.gives(path) { return Err(PROTECTED) }
        if k.what != What::Delete {
            if !rules.accepts(to) { return Err(PROTECTED) }
            if within(to, path) { return Err(INSIDE) }
            if k.what == What::Move && same(dir, to) { return Err(SAME_PLACE) }
        }
        found.push((path, name, k.d.stat(path).ok_or(GONE)?));
    }
    let near = |path: &[u16]| k.what == What::Move && same(volume(path), volume(to));
    let far: Vec<bool> = found.iter().map(|(p, ..)| k.what != What::Delete && !near(p)).collect();
    for ((path, _, e), far) in found.iter().zip(&far) { if *far || k.what == What::Delete { k.weigh(path, e, 0)? } }
    if k.what == What::Delete {
        for (path, _, e) in &found { k.delete(path, e, 0)?; k.report.items += 1 }
        return Ok(());
    }
    if far.contains(&true) {
        // each file takes whole clusters; a stick that does not say how much is free is simply tried
        let need = k.bytes + k.files as u64 * 32768 + if is_stick(volume(to)) { 0 } else { RESERVE };
        if k.d.space(to).is_some_and(|(free, _)| free < need) { return Err(FULL) }
        k.buffer = vec![0; 128 << 10];
    }
    k.tell();
    for ((path, name, e), far) in found.iter().zip(far) {
        k.go_on()?;
        let target = free_name(k.d, to, name, e.dir)?;
        if !far { k.d.rename(path, &target)?; k.report.files += 1; k.report.items += 1; continue }
        // an item arrives as a whole or not at all, but for files that cannot be read
        let before = (k.report.files, k.report.skipped);
        if let Err(e) = k.copy(path, e, &target, 0) {
            k.undo(&target, 0);
            (k.report.files, k.report.skipped) = before;
            return Err(e);
        }
        if k.what == What::Move { k.take_away(path, &target) }
        k.report.items += 1;
        if k.refused != 0 { return Err(k.refused) }
    }
    Ok(())
}

pub fn new_folder<D: Disk>(d: &D, rules: &Rules, dir: &[u16]) -> Result<Wide, u32> {
    if !rules.accepts(dir) { return Err(PROTECTED) }
    let p = free_name(d, dir, &wide("New folder"), true)?;
    d.mkdir(&p).map(|_| p)
}

/* ---- what is in a file ---- */

#[derive(Debug, PartialEq)] pub enum View { Picture { w: u32, h: u32, /** the unit has the memory for it */ fits: bool }, Text { text: Wide, cut: bool }, Other }
const HEAD: usize = 64 << 10;

pub fn view<D: Disk>(d: &D, path: &[u16]) -> Result<View, u32> {
    let mut f = d.open(path)?;
    let mut b = vec![0; HEAD];
    let mut fill = |b: &mut Vec<u8>, from: usize| -> Result<usize, u32> { let mut n = from; while n < b.len() { match d.read(&mut f, &mut b[n..])? { 0 => break, k => n += k } } Ok(n) };
    let mut n = fill(&mut b, 0)?;
    if n == HEAD && b.starts_with(&[0xff, 0xd8, 0xff]) { b.resize(1 << 20, 0); n = fill(&mut b, HEAD)? } // a camera puts much before the size
    b.truncate(n);
    if let Some((w, h, whole)) = picture(&b) { return Ok(View::Picture { w, h, fits: w > 0 && h > 0 && w as u64 * h as u64 <= if whole { 12_000_000 } else { 64_000_000 } }) }
    Ok(text(&b, n == HEAD).map_or(View::Other, |text| View::Text { text, cut: n == HEAD }))
}

/// Width, height, and whether Qt has to hold all of it in memory to show it small
fn picture(b: &[u8]) -> Option<(u32, u32, bool)> {
    let be = |i: usize, n: usize| b.get(i..i + n).map(|s| s.iter().fold(0u32, |v, x| v << 8 | *x as u32));
    let le = |i: usize, n: usize| b.get(i..i + n).map(|s| s.iter().rev().fold(0u32, |v, x| v << 8 | *x as u32));
    if b.starts_with(b"\x89PNG\r\n\x1a\n") { return Some((be(16, 4)?, be(20, 4)?, true)) }
    if b.starts_with(b"GIF8") { return Some((le(6, 2)?, le(8, 2)?, true)) }
    if b.starts_with(b"BM") && matches!(le(14, 4)?, 40 | 64 | 108 | 124) { return Some((le(18, 4)?, (le(22, 4)? as i32).unsigned_abs(), true)) }
    if !b.starts_with(&[0xff, 0xd8, 0xff]) { return None }
    let mut i = 2;
    loop {
        if *b.get(i)? != 0xff { return None }
        let kind = *b.get(i + 1)?;
        match kind {
            0xff => i += 1,
            0xc0..=0xcf if !matches!(kind, 0xc4 | 0xc8 | 0xcc) => return Some((be(i + 7, 2)?, be(i + 5, 2)?, kind == 0xc2)), // c2: progressive
            0x01 | 0xd0..=0xd8 => i += 2,
            _ => i += 2 + be(i + 2, 2)?.max(2) as usize,
        }
    }
}

/// None if it is no text. Lines end in \n and are no longer than 400 characters.
fn text(b: &[u8], cut: bool) -> Option<Wide> {
    let pairs = |b: &[u8], big: bool| b.chunks_exact(2).map(|c| if big { u16::from_be_bytes([c[0], c[1]]) } else { u16::from_le_bytes([c[0], c[1]]) }).collect::<Wide>();
    let raw = if b.starts_with(&[0xff, 0xfe]) { pairs(&b[2..], false) } else if b.starts_with(&[0xfe, 0xff]) { pairs(&b[2..], true) } else {
        let b = b.strip_prefix(b"\xef\xbb\xbf").unwrap_or(b);
        if b.iter().any(|c| *c < 32 && !matches!(c, 9 | 10 | 12 | 13 | 27)) { return None }
        match core::str::from_utf8(b) {
            Ok(s) => wide(s),
            Err(e) if cut && e.error_len().is_none() => wide(core::str::from_utf8(&b[..e.valid_up_to()]).unwrap_or("")),
            Err(_) => b.iter().map(|c| *c as u16).collect(), // Latin-1
        }
    };
    let (mut out, mut line) = (Vec::with_capacity(raw.len()), 0);
    for (i, c) in raw.iter().enumerate() {
        if *c == 13 && raw.get(i + 1) == Some(&10) { continue }
        let end = matches!(c, 10 | 13);
        if line >= 400 && !end && !(0xdc00..0xe000).contains(c) { out.push(10); line = 0 }
        out.push(if end { 10 } else if *c < 32 { 32 } else { *c });
        line = if end { 0 } else { line + 1 };
    }
    Some(out)
}

/* ---- JSON for main.qml ---- */

#[derive(Default)] pub struct Json(pub Wide);
impl Json {
    pub fn raw(&mut self, s: &str) -> &mut Self { self.0.extend(s.encode_utf16()); self }
    pub fn text(&mut self, s: &[u16]) -> &mut Self {
        self.0.push(34);
        for i in 0..s.len() {
            let c = s[i];
            let high = |c: Option<&u16>| c.is_some_and(|c| (0xd800..0xdc00).contains(c));
            let low = |c: Option<&u16>| c.is_some_and(|c| (0xdc00..0xe000).contains(c));
            let alone = high(Some(&c)) && !low(s.get(i + 1)) || low(Some(&c)) && !(i > 0 && high(s.get(i - 1)));
            if c < 32 || alone { self.raw(&format!("\\u{c:04x}")); } else { if c == 34 || c == SLASH { self.0.push(SLASH) } self.0.push(c) }
        }
        self.0.push(34);
        self
    }
}
