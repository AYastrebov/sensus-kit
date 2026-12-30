// SPDX-License-Identifier: MIT
//! For tools/trial.py: uses each part of the crate `sensus` once, and says in the log what came of it.
#![no_std]
extern crate alloc;
use alloc::{format, string::String};
use sensus::{ask, disk::{self, File}, log, page, sound::{self, Output, Whose}, unit::{self, News}, Lock};

struct Trial { beats: u32, shown: u32 }
sensus::app! { Trial, "trial", count_keep(n) => counted, name_keep(text) => named, two(a, b) => two, play(n) => play }
static PLAYED: Lock<i32> = Lock::new(0);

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
    /// n pieces of silence, the song on the driver display, and the output is the car's again
    fn play(&mut self, n: i32) {
        unit::background(move |_| {
            let Some(mut o) = Output::take() else { return log("the output is given away") };
            log(&format!("opens {:?}", o.open(44100)));
            log(&format!("display {:?}", o.show(["Trial", "", "", "Jo\u{e9}"], "")));
            let silence = [0; sound::FRAMES * 2];
            for i in 1..=n { if o.put(&silence, i) { PLAYED.with(|p| *p += 1) } }
            while o.waiting().0 > 0 { sensus::sleep(5) }
            log(&format!("played {}, the last is {}, ours {}", PLAYED.with(|p| *p), o.waiting().1, o.whose() == Whose::Ours));
            o.idle();
            log(&format!("given back {}", o.whose() == Whose::Another));
        }, |_| {});
    }
    fn named(&mut self, name: String) {
        if name == "ask" { return log(&format!("asked {:?}", ask::once("asking-trial", || 5))) }
        if name == "ask-and-end" { ask::once("asking-trial", || None::<u8>.expect("it ends the app")); }
        if name == "fail" { None::<u8>.expect("the-users-secret"); }
        page::set_text("said", &format!("Hello {name}"));
        // files, on a second thread
        let begun = unit::background(move |line| -> Result<usize, u32> {
            let mut path = disk::own();
            path.extend("folder".encode_utf16());
            disk::mkdir(&path)?;
            let (mut file, mut moved) = (path.clone(), path.clone());
            file.extend("\\a".encode_utf16());
            moved.extend("\\b".encode_utf16());
            let mut f = File::create(&file)?;
            f.write(name.as_bytes())?;
            f.finish(0)?;
            if File::create(&file).is_ok() { return Err(1) }
            disk::rename(&file, &moved)?;
            let (mut f, mut b) = (File::open(&moved)?, [0; 100]);
            let n = f.read(&mut b)?;
            if &b[..n] != name.as_bytes() || f.size() as usize != n || f.read_at(1, &mut b)? != n - 1 || b[..n - 1] != name.as_bytes()[1..] { return Err(2) }
            drop(f);
            let mut seen = 0;
            disk::list(&path, &mut |e| { seen += (e.name == [b'b' as u16] && e.size as usize == n && !e.dir) as usize; true })?;
            if seen != 1 || disk::stat(&file).is_some() { return Err(3) }
            let mut f = File::replace(&moved)?;
            f.write(b"x")?;
            f.finish(0)?;
            if disk::stat(&moved).map(|e| e.size) != Some(1) { return Err(4) }
            disk::unlink(&moved)?;
            disk::rmdir(&path)?;
            line.progress(1);
            Ok(n)
        }, |n| if let News::Done(r) = n { Trial::with(|t| log(&format!("disk {r:?}, beats go on: {}", t.beats > 0))) });
        if begun.is_none() { log("no thread") }
    }
}
