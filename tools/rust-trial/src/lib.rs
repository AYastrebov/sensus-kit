// SPDX-License-Identifier: MIT
//! For tools/trial.py: uses each part of the crate `sensus` once, and says in the log what came of it.
#![no_std]
extern crate alloc;
use alloc::{format, string::String};
use sensus::{disk::{self, Disk}, log, page, unit::{self, News}};

struct Trial { beats: u32, shown: u32 }
sensus::app! { Trial, "trial", count_keep(n) => counted, name_keep(text) => named, two(a, b) => two }

impl sensus::App for Trial {
    fn start() -> Self {
        log("start");
        if let Some(n) = unit::load("count").and_then(|b| Some(i32::from_le_bytes(b.try_into().ok()?))) { page::set("back", n) }
        Trial { beats: 0, shown: 0 }
    }
    fn beat(&mut self) { self.beats += 1; if self.beats == 10 { log("ten beats") } }
    fn shown(&mut self, shown: bool) { self.shown += shown as u32; log(&format!("shown {shown}, {} times", self.shown)) }
    fn end(&mut self) { log(&format!("end after shown {}", self.shown)) }
}
impl Trial {
    fn counted(&mut self, n: i32) { unit::later("count", n.to_le_bytes().into()) }
    fn two(&mut self, a: i32, b: i32) { log(&format!("two {a} {b}")) }
    fn named(&mut self, name: String) {
        if name == "fail" { None::<u8>.expect("the-users-secret"); }
        page::set_text("said", &format!("Hello {name}"));
        // files, on a second thread
        let begun = unit::background(move |line| -> Result<usize, u32> {
            let d = Disk::new();
            let mut path = disk::own();
            path.extend("folder".encode_utf16());
            d.mkdir(&path)?;
            let (mut file, mut moved) = (path.clone(), path.clone());
            file.extend("\\a".encode_utf16());
            moved.extend("\\b".encode_utf16());
            let mut f = d.create(&file)?;
            d.write(&mut f, name.as_bytes())?;
            d.finish(f, 0)?;
            if d.create(&file).is_ok() { return Err(1) }
            d.rename(&file, &moved)?;
            let (mut f, mut b) = (d.open(&moved)?, [0; 100]);
            let n = d.read(&mut f, &mut b)?;
            drop(f);
            let mut seen = 0;
            d.list(&path, &mut |e| { seen += (e.name == [b'b' as u16] && e.size as usize == n && !e.dir) as usize; true })?;
            if &b[..n] != name.as_bytes() || seen != 1 || d.stat(&file).is_some() { return Err(2) }
            d.unlink(&moved)?;
            d.rmdir(&path)?;
            line.progress(1);
            Ok(n)
        }, |n| if let News::Done(r) = n { Trial::with(|t| log(&format!("disk {r:?}, beats go on: {}", t.beats > 0))) });
        if begun.is_none() { log("no thread") }
    }
}
