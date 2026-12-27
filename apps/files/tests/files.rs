// SPDX-License-Identifier: MIT
//! src/files.rs on a PC, in a folder of its own that plays the unit: \UH10, \UH20, \HDD3\Qt\app\data\files, \SD.
extern crate alloc;
#[path = "../src/files.rs"] #[allow(dead_code)] mod files;
use files::*;
use std::{cell::{Cell, RefCell}, fs, io::{Read, Write}, path::PathBuf};

struct Pc { root: PathBuf, free: Cell<u64>, /** error of the n-th write from now */ bad_write: Cell<Option<(u32, u32)>>, unreadable: RefCell<String>, renames: Cell<u32>, changes: Cell<u32>, /** a file that grows when the next one is made */ grows: Cell<Option<&'static str>>, /** this cannot be deleted */ stuck: Cell<&'static str> }
impl Pc {
    fn new(name: &str) -> Pc {
        let root = std::env::temp_dir().join(format!("ihu-files-{}-{name}", std::process::id()));
        let _ = fs::remove_dir_all(&root);
        for d in ["UH10", "UH20", "HDD3/Qt/app/data/files", "SD/Qt"] { fs::create_dir_all(root.join(d)).unwrap() }
        Pc { root, free: Cell::new(1 << 40), bad_write: Cell::new(None), unreadable: RefCell::new("-".into()), renames: Cell::new(0), changes: Cell::new(0), grows: Cell::new(None), stuck: Cell::new("-") }
    }
    fn at(&self, p: &[u16]) -> PathBuf { let s = String::from_utf16(p).unwrap(); self.root.join(s.trim_start_matches('\\').replace('\\', "/")) }
    fn put(&self, p: &str, b: impl AsRef<[u8]>) { let p = self.at(&wide(p)); fs::create_dir_all(p.parent().unwrap()).unwrap(); fs::write(p, b).unwrap() }
    fn get(&self, p: &str) -> Option<Vec<u8>> { fs::read(self.at(&wide(p))).ok() }
    /// every file and folder below
    fn tree(&self, p: &str) -> Vec<String> {
        fn walk(d: &std::path::Path, from: &std::path::Path, out: &mut Vec<String>) { for e in fs::read_dir(d).unwrap() { let p = e.unwrap().path(); out.push(p.strip_prefix(from).unwrap().display().to_string()); if p.is_dir() { walk(&p, from, out) } } }
        let (mut v, d) = (vec![], self.at(&wide(p))); walk(&d, &d, &mut v); v.sort(); v
    }
    fn entry(p: &std::path::Path) -> Option<Entry> { let m = fs::metadata(p).ok()?; Some(Entry { name: wide(p.file_name()?.to_str()?), dir: m.is_dir(), hidden: false, size: if m.is_dir() { 0 } else { m.len() }, time: 1 }) }
}
impl Drop for Pc { fn drop(&mut self) { let _ = fs::remove_dir_all(&self.root); } }
fn code<T>(r: std::io::Result<T>) -> Result<T, u32> { r.map_err(|e| match e.kind() { std::io::ErrorKind::NotFound => 2, std::io::ErrorKind::AlreadyExists => EXISTS, _ => 5 }) }
impl Disk for Pc {
    type File = fs::File;
    fn list(&self, dir: &[u16], each: &mut dyn FnMut(Entry) -> bool) -> Result<(), u32> {
        for e in code(fs::read_dir(self.at(dir)))? { if !each(Pc::entry(&e.unwrap().path()).unwrap()) { break } }
        Ok(())
    }
    fn stat(&self, p: &[u16]) -> Option<Entry> { Pc::entry(&self.at(p)) }
    fn open(&self, p: &[u16]) -> Result<fs::File, u32> { if self.at(p).ends_with(&*self.unreadable.borrow()) { return Err(5) } code(fs::File::open(self.at(p))) }
    fn read(&self, f: &mut fs::File, to: &mut [u8]) -> Result<usize, u32> { code(f.read(to)) }
    fn create(&self, p: &[u16]) -> Result<fs::File, u32> { self.changes.set(self.changes.get() + 1); if let Some(g) = self.grows.take() { self.put(g, "longer than before") } code(fs::File::create_new(self.at(p))) }
    fn write(&self, f: &mut fs::File, b: &[u8]) -> Result<(), u32> {
        if let Some((n, e)) = self.bad_write.get() { if n == 0 { return Err(e) } self.bad_write.set(Some((n - 1, e))) }
        code(f.write_all(b))
    }
    fn finish(&self, _: fs::File, _: u64) -> Result<(), u32> { Ok(()) }
    fn mkdir(&self, p: &[u16]) -> Result<(), u32> { self.changes.set(self.changes.get() + 1); code(fs::create_dir(self.at(p))) }
    fn unlink(&self, p: &[u16]) -> Result<(), u32> { self.changes.set(self.changes.get() + 1); if self.at(p).ends_with(self.stuck.get()) { return Err(19) } code(fs::remove_file(self.at(p))) }
    fn rmdir(&self, p: &[u16]) -> Result<(), u32> { self.changes.set(self.changes.get() + 1); code(fs::remove_dir(self.at(p))) }
    fn rename(&self, a: &[u16], b: &[u16]) -> Result<(), u32> { self.changes.set(self.changes.get() + 1); self.renames.set(self.renames.get() + 1); if self.at(b).exists() { return Err(EXISTS) } code(fs::rename(self.at(a), self.at(b))) }
    fn space(&self, _: &[u16]) -> Option<(u64, u64)> { Some((self.free.get(), 1 << 41)) }
}
#[derive(Default)] struct Eye { stop_after: Option<u32>, asked: Cell<u32>, seen: RefCell<Vec<(u32, u32, u32)>> }
impl Watch for Eye {
    fn stopped(&self) -> bool { self.asked.set(self.asked.get() + 1); self.stop_after.is_some_and(|n| self.asked.get() > n) }
    fn progress(&self, a: u32, b: u32, c: u32) { self.seen.borrow_mut().push((a, b, c)) }
}
fn rules() -> Rules { Rules { own: wide("\\HDD3\\Qt\\app\\data\\files") } }
fn run(d: &Pc, what: What, items: &[&str], to: &str) -> Report { work(d, &Eye::default(), &rules(), what, &items.iter().map(|s| wide(s)).collect::<Vec<_>>(), &wide(to)) }
fn text(w: &[u16]) -> String { String::from_utf16_lossy(w) }

#[test] fn where_things_may_change() {
    let r = rules();
    for p in ["\\UH10", "\\UH1", "\\uh20\\a b\\c", "\\HDD3\\Qt\\app\\data\\files", "\\hdd3\\qt\\APP\\data\\files\\x"] { assert!(r.accepts(&wide(p)), "{p}") }
    for p in ["", "\\", "UH10", "\\UH", "\\UHX", "\\UH1x", "\\SD", "\\SD2\\APL", "\\HDD3", "\\HDD3\\Qt\\app\\data", "\\HDD3\\Qt\\app\\data\\files2", "\\Windows", "\\UH10\\..\\SD", "\\UH10\\.", "\\UH10\\\\a", "\\UH10\\", "\\UH10/../SD", "\\UH10\\a/b", "\\UH10\\.. ", "\\UH10\\*", "\\UH10\\a:b"] {
        assert!(!r.accepts(&wide(p)) && !r.gives(&wide(p)), "{p}")
    }
    assert!(!r.gives(&wide("\\UH10")) && !r.gives(&wide("\\HDD3\\Qt\\app\\data\\files")));
    assert!(r.gives(&wide("\\UH10\\a")) && r.gives(&wide("\\HDD3\\Qt\\app\\data\\files\\a")));
    assert!(!Rules { own: vec![] }.accepts(&wide("\\SD")) && !Rules { own: wide("\\") }.accepts(&wide("\\SD")));
}
#[test] fn nothing_of_the_unit_is_touched() {
    let d = Pc::new("unit");
    d.put("\\SD\\set.ini", "x"); d.put("\\UH10\\a", "a");
    let before = d.tree("\\");
    for (w, item, to) in [(What::Delete, "\\SD\\set.ini", ""), (What::Move, "\\SD\\set.ini", "\\UH10"), (What::Copy, "\\UH10\\a", "\\SD"), (What::Move, "\\UH10\\a", "\\HDD3"), (What::Delete, "\\UH10", ""), (What::Delete, "\\UH10\\..\\SD\\set.ini", ""), (What::Copy, "\\UH10\\a", "\\"), (What::Move, "\\HDD3\\Qt\\app\\data\\files", "\\UH10")] {
        assert_eq!(run(&d, w, &[item], to).error, PROTECTED, "{w:?} {item} {to}")
    }
    // one bad item among good ones: nothing happens at all
    assert_eq!(run(&d, What::Delete, &["\\UH10\\a", "\\SD\\set.ini"], "").error, PROTECTED);
    assert_eq!(new_folder(&d, &rules(), &wide("\\SD")), Err(PROTECTED));
    assert_eq!((d.tree("\\"), d.changes.get()), (before, 0));
}
#[test] fn a_folder_is_copied_whole() {
    let d = Pc::new("copy");
    let big: Vec<u8> = (0..300_000u32).map(|i| (i * 7 >> 3) as u8).collect();
    d.put("\\SD\\Qt\\a.bin", &big); d.put("\\SD\\Qt\\in\\b.txt", ""); d.put("\\SD\\Qt\\in\\Ünï😀.txt", "c");
    let eye = Eye::default();
    let r = work(&d, &eye, &rules(), What::Copy, &[wide("\\SD\\Qt")], &wide("\\UH10"));
    assert_eq!((r.files, r.skipped, r.error, r.stopped), (3, 0, 0, false));
    assert_eq!(d.tree("\\UH10\\Qt"), d.tree("\\SD\\Qt"));
    assert_eq!(d.get("\\UH10\\Qt\\a.bin").unwrap(), big);
    let seen = eye.seen.borrow();
    assert_eq!((seen[0], *seen.last().unwrap()), ((0, 3, 0), (3, 3, 1000)));
    assert!(seen.windows(2).all(|w| w[0].2 <= w[1].2));
}
#[test] fn a_name_that_is_taken_gets_a_number() {
    let d = Pc::new("names");
    d.put("\\UH10\\a.tar.gz", "1"); d.put("\\UH10\\.x", "1"); d.put("\\UH10\\f.d\\y", "1");
    for _ in 0..2 { assert_eq!(run(&d, What::Copy, &["\\UH10\\a.tar.gz", "\\UH10\\.x", "\\UH10\\f.d"], "\\UH10").error, 0) }
    assert_eq!(d.tree("\\UH10"), [".x", ".x (2)", ".x (3)", "a.tar (2).gz", "a.tar (3).gz", "a.tar.gz", "f.d", "f.d (2)", "f.d (2)/y", "f.d (3)", "f.d (3)/y", "f.d/y"]);
    assert_eq!(text(&new_folder(&d, &rules(), &wide("\\UH10")).unwrap()), "\\UH10\\New folder");
    assert_eq!(text(&new_folder(&d, &rules(), &wide("\\UH10")).unwrap()), "\\UH10\\New folder (2)");
}
#[test] fn moving() {
    let d = Pc::new("move");
    d.put("\\UH10\\d\\a", "a"); d.put("\\UH10\\d\\b", "bb"); d.put("\\UH10\\to\\x", "");
    assert_eq!(run(&d, What::Move, &["\\UH10\\d"], "\\UH10\\to").error, 0);
    assert_eq!((d.renames.get(), d.tree("\\UH10")), (1, vec!["to".into(), "to/d".into(), "to/d/a".into(), "to/d/b".into(), "to/x".into()]));
    // to another volume, with one file that cannot be read: that one stays
    *d.unreadable.borrow_mut() = "d/b".into();
    let r = run(&d, What::Move, &["\\UH10\\to\\d"], "\\UH20");
    assert_eq!((r.files, r.skipped, text(&r.first), r.error), (1, 1, "\\UH10\\to\\d\\b".into(), 0));
    assert_eq!((d.tree("\\UH20"), d.tree("\\UH10\\to")), (vec!["d".to_string(), "d/a".into()], vec!["d".to_string(), "d/b".into(), "x".into()]));
    for (item, to, e) in [("\\UH10\\to", "\\UH10\\to\\d", INSIDE), ("\\UH10\\to", "\\uh10\\TO", INSIDE), ("\\UH10\\to", "\\UH10", SAME_PLACE), ("\\UH10\\no", "\\UH20", GONE)] { assert_eq!(run(&d, What::Move, &[item], to).error, e, "{item} {to}") }
    assert_eq!(run(&d, What::Copy, &["\\UH10\\to"], "\\UH10\\to\\d").error, INSIDE);
}
#[test] fn what_is_not_whole_does_not_stay() {
    let d = Pc::new("part");
    d.put("\\UH10\\a", vec![1; 1_000_000]); d.put("\\UH10\\b", "b");
    d.bad_write.set(Some((3, FULL)));
    let r = run(&d, What::Move, &["\\UH10\\a", "\\UH10\\b"], "\\UH20");
    assert_eq!((r.error, d.tree("\\UH20").len(), d.tree("\\UH10")), (FULL, 0, vec!["a".to_string(), "b".into()]));
    d.bad_write.set(None);
    // stopped at any moment
    for n in 0..25 {
        let r = work(&d, &Eye { stop_after: Some(n), ..Eye::default() }, &rules(), What::Move, &[wide("\\UH10\\a"), wide("\\UH10\\b")], &wide("\\UH20"));
        let (from, to) = (d.tree("\\UH10"), d.tree("\\UH20"));
        assert!(to.iter().all(|f| !f.ends_with(PART)), "{n}: {to:?}");
        for f in ["a", "b"] { assert!(from.contains(&f.to_string()) || to.contains(&f.to_string()), "{n}: {f} is lost") }
        assert!(r.stopped || from.is_empty(), "{n}");
        for f in to { d.put(&format!("\\UH10\\{f}"), d.get(&format!("\\UH20\\{f}")).unwrap()); fs::remove_file(d.at(&wide(&format!("\\UH20\\{f}")))).unwrap() }
    }
    // left by a power cut
    d.put(&format!("\\UH20\\b{PART}"), "old and longer");
    assert_eq!((run(&d, What::Copy, &["\\UH10\\b"], "\\UH20").error, d.tree("\\UH20"), d.get("\\UH20\\b")), (0, vec!["b".into()], Some(b"b".to_vec())));
}
#[test] fn a_folder_that_is_stopped_leaves_no_half() {
    let d = Pc::new("half");
    for i in 0..5 { d.put(&format!("\\UH10\\d\\{i}"), vec![1; 200_000]) }
    d.put("\\UH10\\first", "1");
    let mut some = false;
    for what in [What::Copy, What::Move] { for n in 0..40 {
        let r = work(&d, &Eye { stop_after: Some(n), ..Eye::default() }, &rules(), what, &[wide("\\UH10\\first"), wide("\\UH10\\d")], &wide("\\UH20"));
        if !r.stopped { assert_eq!((r.files, r.items, d.tree("\\UH20").len()), (6, 2, 7)); for f in ["first", "d"] { let _ = fs::remove_file(d.root.join("UH20").join(f)); let _ = fs::remove_dir_all(d.root.join("UH20").join(f)); } break }
        let arrived = d.tree("\\UH20").len();
        assert_eq!((r.files, r.items as usize), (r.items, arrived), "{n}"); // `first`, or nothing: never a part of `d`
        assert_eq!(d.tree("\\UH10\\d").len(), 5);
        some |= arrived == 1;
        if arrived == 1 { d.put("\\UH10\\first", "1"); fs::remove_file(d.root.join("UH20/first")).unwrap() }
    } }
    assert!(some);
}
#[test] fn what_stays_after_a_move_is_told() {
    let d = Pc::new("stays");
    d.put("\\UH10\\d\\a", "a"); d.put("\\UH10\\d\\log", "short"); d.put("\\UH10\\z", "z");
    // it grows while its copy is made
    d.grows.set(Some("\\UH10\\z"));
    let r = run(&d, What::Move, &["\\UH10\\z"], "\\UH20");
    assert_eq!((r.files, r.skipped, r.error, r.items), (1, 0, 0, 1), "grown before it was read: whole");
    d.put("\\UH20\\old", ""); d.stuck.set("d/log");
    let r = run(&d, What::Move, &["\\UH10\\d"], "\\UH20");
    assert_eq!((r.files, r.skipped, text(&r.first), r.error, r.items), (1, 1, "\\UH10\\d\\log".into(), 19, 1));
    assert_eq!((d.tree("\\UH10"), d.get("\\UH20\\d\\log")), (vec!["d".to_string(), "d/log".into()], Some(b"short".to_vec())));
    // grown after it was copied, while the next one is made
    d.stuck.set("-"); d.put("\\UH10\\e\\1", "1"); d.put("\\UH10\\e\\2\\3", "3");
    struct Late<'a>(&'a Pc, Cell<bool>);
    impl Watch for Late<'_> { fn stopped(&self) -> bool { false } fn progress(&self, files: u32, _: u32, _: u32) { if files == 1 && !self.1.replace(true) { for f in ["1", "2\\3"] { let f = format!("\\UH10\\e\\{f}"); if self.0.get(&f.replace("UH10", "UH20")).is_some() { self.0.put(&f, "longer") } } } } }
    let r = work(&d, &Late(&d, Cell::new(false)), &rules(), What::Move, &[wide("\\UH10\\e")], &wide("\\UH20"));
    assert_eq!((r.files, r.skipped, r.error, r.items), (1, 1, 0, 1));
}
#[test] fn space() {
    let d = Pc::new("space");
    d.put("\\UH10\\a", vec![1; 100_000]);
    d.free.set(120_000);
    assert_eq!(run(&d, What::Copy, &["\\UH10\\a"], "\\UH20").error, FULL);
    d.free.set(140_000);
    assert_eq!(run(&d, What::Copy, &["\\UH10\\a"], "\\UH20").error, 0);
    assert_eq!(run(&d, What::Copy, &["\\UH10\\a"], "\\HDD3\\Qt\\app\\data\\files").error, FULL, "the unit needs its own share");
    d.free.set(RESERVE + 140_000);
    assert_eq!(run(&d, What::Copy, &["\\UH10\\a"], "\\HDD3\\Qt\\app\\data\\files").error, 0);
}
#[test] fn deleting() {
    let d = Pc::new("delete");
    d.put("\\UH10\\d\\e\\a", "a"); d.put("\\UH10\\d\\b", "b"); d.put("\\UH10\\c", "c");
    let r = run(&d, What::Delete, &["\\UH10\\d"], "");
    assert_eq!((r.files, r.error, d.tree("\\UH10")), (2, 0, vec!["c".to_string()]));
    let r = work(&d, &Eye { stop_after: Some(0), ..Eye::default() }, &rules(), What::Delete, &[wide("\\UH10\\c")], &[]);
    assert_eq!((r.stopped, d.tree("\\UH10")), (true, vec!["c".to_string()]));
}
#[test] fn too_long() {
    let d = Pc::new("long");
    let name = "n".repeat(120);
    d.put(&format!("\\UH10\\{name}\\{name}"), "x");
    fs::create_dir_all(d.at(&wide("\\UH20\\longer"))).unwrap();
    let r = run(&d, What::Move, &[&format!("\\UH10\\{name}")], "\\UH20\\longer");
    assert_eq!((r.error, d.tree("\\UH10").len()), (TOO_LONG, 2));
    assert!(!rules().accepts(&wide(&format!("\\UH10\\{}", "a".repeat(260)))));
}
#[test] fn the_order_of_a_folder() {
    let d = Pc::new("order");
    for f in ["b.txt", "A10", "a2", "a02", "É", "é2", "Ж", "z/x", "B dir/x"] { d.put(&format!("\\UH10\\{f}"), "") }
    let (rows, more) = folder(&d, &wide("\\UH10")).unwrap();
    assert_eq!((rows.iter().map(|e| text(&e.name)).collect::<Vec<_>>(), more), (["B dir", "z", "a02", "a2", "A10", "b.txt", "É", "é2", "Ж"].map(String::from).to_vec(), false));
    for i in 0..=MOST { fs::write(d.root.join(format!("UH20/{i}")), "").unwrap() }
    let (rows, more) = folder(&d, &wide("\\UH20")).unwrap();
    assert_eq!((rows.len(), more), (MOST, true));
    assert!(folder(&d, &wide("\\UH90")).is_err());
}
#[test] fn dates() {
    let at = |unix: u64| date((unix + 11_644_473_600) * 10_000_000);
    for (unix, s) in [(0, "1970-01-01 00:00"), (951_782_399, "2000-02-28 23:59"), (951_782_400, "2000-02-29 00:00"), (951_868_800, "2000-03-01 00:00"), (1_798_762_800, "2027-01-01 00:20"), (4_107_542_399, "2100-02-28 23:59"), (4_107_542_400, "2100-03-01 00:00")] { assert_eq!(at(unix), s) }
    assert_eq!((date(0).as_str(), date(1).as_str(), date(u64::MAX).as_str()), ("", "1601-01-01 00:00", ""));
}
#[test] fn what_a_file_is() {
    let d = Pc::new("view");
    let see = |b: &[u8]| { d.put("\\UH10\\f", b); view(&d, &wide("\\UH10\\f")).unwrap() };
    let t = |s: &str, cut| View::Text { text: wide(s), cut };
    assert_eq!(see(b""), t("", false));
    assert_eq!(see("a\r\nb\rc\tÄЖ".as_bytes()), t("a\nb\nc ÄЖ", false));
    assert_eq!(see(b"\xef\xbb\xbfx"), t("x", false));
    assert_eq!(see(b"\xff\xfea\0\x16\x04"), t("aЖ", false));
    assert_eq!(see(b"\xfe\xff\0a"), t("a", false));
    assert_eq!(see(b"gr\xfcn"), t("grün", false));
    assert_eq!(see(b"a\0b"), View::Other);
    assert_eq!(see(&[b'x'; 401]), t(&format!("{}\nx", "x".repeat(400)), false));
    let long = format!("x{}", "Ж\n".repeat(40_000)); // the cut goes through a letter
    let View::Text { text: got, cut: true } = see(long.as_bytes()) else { panic!() };
    assert!(long.starts_with(&text(&got)) && got.len() > 40_000);
    let mut png = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR\0\0\x02\0\0\0\x01\0".to_vec();
    assert_eq!(see(&png), View::Picture { w: 512, h: 256, fits: true });
    png[17] = 1; png[21] = 1;
    assert!(matches!(see(&png), View::Picture { fits: false, .. }));
    let jpeg = |kind: u8, before: usize| { let mut b = vec![0xff, 0xd8]; for _ in 0..before { b.extend([0xff, 0xe1, 0xff, 0xff]); b.resize(b.len() + 0xfffd, 0) } b.extend([0xff, kind, 0, 17, 8, 0x0f, 0xa0, 0x17, 0x70, 3]); b.resize(b.len() + 50, 0); b };
    assert_eq!(see(&jpeg(0xc0, 1)), View::Picture { w: 6000, h: 4000, fits: true });
    assert_eq!(see(&jpeg(0xc0, 3)), View::Picture { w: 6000, h: 4000, fits: true });
    assert_eq!(see(&jpeg(0xc2, 0)), View::Picture { w: 6000, h: 4000, fits: false });
    // a GIF or a BMP is never a picture, whatever its name: the unit's Qt would read it with code that has known faults
    let mut gif = b"GIF89a\x08\0\x04\0".to_vec(); gif.resize(200, 0);
    assert_eq!(see(&gif), View::Other);
    for head in [40u8, 64, 108, 124] { let mut b = b"BM".to_vec(); b.resize(14, 0); b.extend([head, 0, 0, 0, 8, 0, 0, 0, 0xfc, 0xff, 0xff, 0xff]); b.resize(200, 0); assert_eq!(see(&b), View::Other) }
    // cut off or damaged anywhere: no panic
    for b in [jpeg(0xc0, 0), png, b"GIF89a\x01\0\x02\0".to_vec(), b"BM".to_vec()] { for n in 0..b.len().min(80) { let _ = see(&b[..n]); let mut c = b.clone(); c[n] = 0xff; let _ = see(&c); } }
}
#[test] fn json() {
    let mut j = Json::default();
    j.text(&[34, 92, 10, 0xd83d, 0xde00, 0xd800, 97, 0xdc00]);
    assert_eq!(String::from_utf16(&j.0).unwrap(), "\"\\\"\\\\\\u000a😀\\ud800a\\udc00\"");
}
