// SPDX-License-Identifier: MIT
//! Between main.qml and the files. The page asks with one text, its fields on lines of their own; the answers are JSON, in the property `reply`.
//!
//!   places                       -> {"is":"places","rows":[{"path","name","note","kind","free","size"}]}, also when a stick comes or goes
//!   list PATH                    -> {"is":"list","path","rows":[[name, folder, size, date, hidden]],"more","into","free"} or "error"
//!   open PATH                    -> {"is":"open","path","kind":"picture|text|other", ...} or "error"
//!   folder PATH                  -> a list with "made", the new folder's name
//!   copy|move TO ITEM...         -> {"is":"job","what","files","of","permille"} now and then, with "end":true the last
//!   delete ITEM...               -> the same
//!   stop
//!
//! Disk work is never done on the GUI thread, for a sick stick can take seconds. The host calls every function here on that thread.
#![no_std]
extern crate alloc;
mod ce;
#[allow(dead_code)] mod files;
#[path = "../../slint-showcase/src/unit.rs"] #[allow(dead_code)] mod unit;

use alloc::{format, vec::Vec};
use core::{alloc::{GlobalAlloc, Layout}, cell::RefCell, mem::take, sync::atomic::{AtomicBool, AtomicU32, Ordering::{Acquire, Relaxed, Release}}};
use ce::Ce;
use files::{wide, Disk, Json, Rules, View, Watch, What, Wide};
use unit::{Line, News, Task};

extern "C" {
    fn ihu_alloc(n: usize) -> *mut u8;
    fn ihu_free(p: *mut u8);
    #[link_name = "ihu_x_GetTickCount"] fn GetTickCount() -> u32;
    #[link_name = "ihu_x_Sleep"] fn Sleep(ms: u32);
    fn host_log(utf16: *const u16);
    fn host_reply(utf16: *const u16, n: i32);
    fn host_fail() -> !;
}

struct Heap;
unsafe impl GlobalAlloc for Heap {
    unsafe fn alloc(&self, l: Layout) -> *mut u8 {
        let a = l.align().max(8);
        let raw = ihu_alloc(l.size() + a);
        if raw.is_null() { return raw }
        let p = raw.add(a - raw as usize % a);
        *(p as *mut usize).sub(1) = raw as usize;
        p
    }
    unsafe fn dealloc(&self, p: *mut u8, _: Layout) { ihu_free(*(p as *mut usize).sub(1) as *mut u8) }
}
#[global_allocator] static HEAP: Heap = Heap;

/// Other apps can read the log and may send it on: numbers only, never the name of a file.
pub fn log(s: &str) { let w: Vec<u16> = s.encode_utf16().chain([0]).collect(); unsafe { host_log(w.as_ptr()) } }
static FAILED: AtomicBool = AtomicBool::new(false);
#[panic_handler] fn panic(i: &core::panic::PanicInfo) -> ! {
    if FAILED.swap(true, Relaxed) { // writing it down takes memory, and that may be what is missing
        const TEXT: &[u8] = b"[files] out of memory, or failed twice\0";
        const WIDE: [u16; TEXT.len()] = { let (mut w, mut i) = ([0; TEXT.len()], 0); while i < w.len() { w[i] = TEXT[i] as u16; i += 1 } w };
        unsafe { host_log(WIDE.as_ptr()); host_fail() }
    }
    log(&format!("[files] {i}"));
    unsafe { host_fail() }
}

struct App {
    own: Wide,
    disk: Option<Ce>,
    /// From the page, and to it. Both wait for the next beat, so that neither side is called in the middle of its own work.
    asked: Vec<Wide>,
    replies: Vec<Wide>,
    /// Looks at the disk, one after the other. The page waits for the last folder only, so an older wish is dropped.
    looks: Vec<Vec<Wide>>,
    looking: bool,
    job: Option<Task>,
    told: u32,
    sticks: u32,
    beat: u32,
    number: u32,
}
struct Slot(RefCell<App>);
unsafe impl Sync for Slot {} // the GUI thread only
static APP: Slot = Slot(RefCell::new(App { own: Vec::new(), disk: None, asked: Vec::new(), replies: Vec::new(), looks: Vec::new(), looking: false, job: None, told: 0, sticks: 0, beat: 0, number: 0 }));
fn app<T>(f: impl FnOnce(&mut App) -> T) -> T { f(&mut APP.0.borrow_mut()) }

/// Files in all that the job has to do
static OF: AtomicU32 = AtomicU32::new(0);
static FILES: AtomicU32 = AtomicU32::new(0);
static WORKING: AtomicBool = AtomicBool::new(false);
struct Eye<'a>(&'a Line);
impl Watch for Eye<'_> {
    fn stopped(&self) -> bool { self.0.stopped() }
    fn progress(&self, files: u32, of: u32, permille: u32) { FILES.store(files, Relaxed); OF.store(of, Relaxed); self.0.progress(permille + 1) }
}

/// own: the folder for the user's files on the unit
#[no_mangle] pub unsafe extern "C" fn app_start(own: *const u16, n: i32) {
    let own = core::slice::from_raw_parts(own, n.max(0) as usize).to_vec();
    let disk = Ce::new();
    if disk.stat(&own).is_none() { if let Err(e) = disk.mkdir(&own) { log(&format!("[files] no folder of its own: error {e}")) } }
    app(|a| { a.own = own; a.disk = Some(disk); a.sticks = ce::sticks(); a.looks.push([wide("places")].into()) });
}

#[no_mangle] pub unsafe extern "C" fn app_ask(utf16: *const u16, n: i32) {
    let what = core::slice::from_raw_parts(utf16, n.max(0) as usize).to_vec();
    app(|a| a.asked.push(what))
}

/// About fifty times a second, also while the app is hidden
#[no_mangle] pub extern "C" fn app_poll() {
    unit::poll();
    for what in app(|a| take(&mut a.asked)) { ask(what.split(|c| *c == 10).map(|f| f.to_vec()).collect()) }
    let news = app(|a| { a.beat += 1; a.beat % 50 == 0 && { let s = ce::sticks(); core::mem::replace(&mut a.sticks, s) != s } });
    if news { log("[files] the USB sticks have changed"); look([wide("places")].into()) }
    next_look();
    for r in app(|a| take(&mut a.replies)) { unsafe { host_reply(r.as_ptr(), r.len() as i32) } }
}

/// The unit closes the app: a copy that is not whole must not stay.
#[no_mangle] pub extern "C" fn app_end() {
    let Some(job) = app(|a| a.job.take()) else { return };
    job.stop();
    unit::poll();
    for _ in 0..100 { if !WORKING.load(Acquire) { return log("[files] closed: the work is stopped") } unsafe { Sleep(20) } }
    log("[files] closed in the middle of the work");
}

/// Each has a number of its own: Qt tells the page of a property only when its value has changed.
fn reply(j: Json) {
    app(|a| {
        a.number = a.number.wrapping_add(1);
        let mut r = wide(&format!("{{\"n\":{},", a.number));
        r.extend_from_slice(&j.0[1..]);
        a.replies.push(r)
    })
}

fn ask(f: Vec<Wide>) {
    let is = |s: &str| f[0] == wide(s);
    let what = if is("copy") { What::Copy } else if is("move") { What::Move } else if is("delete") { What::Delete } else if is("stop") {
        return app(|a| if let Some(j) = &a.job { j.stop() });
    } else { return look(f) };
    let skip = if what == What::Delete { 1 } else { 2 };
    if f.len() <= skip { return ended(what, &files::Report::default()) } // the page waits for an end
    start(what, f[skip..].to_vec(), if skip == 2 { f[1].clone() } else { Vec::new() })
}

/* ---- looking ---- */

fn look(f: Vec<Wide>) {
    let places = f[0] == wide("places");
    app(|a| { if f[0] != wide("folder") { a.looks.retain(|l| l[0] == wide("folder") || (l[0] == wide("places")) != places) } a.looks.push(f) })
}

fn next_look() {
    let Some((f, own, disk)) = app(|a| { if a.looking || a.looks.is_empty() { return None } let d = a.disk?; a.looking = true; Some((a.looks.remove(0), a.own.clone(), d)) }) else { return };
    let begun = unit::background(move |_| see(&disk, &Rules { own }, &f), |n| if let News::Done(j) = n { app(|a| a.looking = false); reply(j) });
    if begun.is_none() { app(|a| a.looking = false); reply(trouble("list", &[], 8)) }
}

fn trouble(is: &str, path: &[u16], error: u32) -> Json { let mut j = Json::default(); j.raw(&format!("{{\"is\":\"{is}\",\"path\":")).text(path).raw(&format!(",\"error\":{error}}}")); j }
/// JavaScript numbers hold it exactly up to 2^53
fn free(j: &mut Json, d: &Ce, dir: &[u16]) { if let Some((free, size)) = d.space(dir) { j.raw(&format!(",\"free\":{free},\"size\":{size}")); } }

fn see(d: &Ce, rules: &Rules, f: &[Wide]) -> Json {
    let path = f.get(1).map_or(&[][..], |p| &p[..]);
    if f[0] == wide("places") { return places(d, rules) }
    if f[0] == wide("open") { return open(d, path) }
    let mut made = None;
    if f[0] == wide("folder") {
        match files::new_folder(d, rules, path) { Ok(p) => made = Some(p), Err(e) => return trouble("folder", path, e) }
    }
    let (rows, more) = match files::folder(d, path) { Ok(r) => r, Err(e) => { log(&format!("[files] a folder cannot be listed: error {e}")); return trouble("list", path, e) } };
    let mut j = Json::default();
    j.raw("{\"is\":\"list\",\"path\":").text(path).raw(&format!(",\"more\":{more},\"into\":{}", rules.accepts(path)));
    if path.len() > 1 { free(&mut j, d, path) }
    if let Some((_, name)) = made.as_deref().and_then(files::split) { j.raw(",\"made\":").text(name); }
    j.raw(",\"rows\":[");
    for (i, e) in rows.iter().enumerate() {
        if i > 0 { j.raw(","); }
        j.raw("[").text(&e.name).raw(&format!(",{},{},\"{}\",{}]", e.dir as u8, e.size, files::date(d.local(e.time)), e.hidden as u8));
    }
    j.raw("]}");
    j
}

fn open(d: &Ce, path: &[u16]) -> Json {
    let Some(e) = d.stat(path) else { return trouble("open", path, files::GONE) };
    let v = match files::view(d, path) { Ok(v) => v, Err(e) => return trouble("open", path, e) };
    let mut j = Json::default();
    j.raw("{\"is\":\"open\",\"path\":").text(path).raw(&format!(",\"bytes\":{},\"date\":\"{}\",\"kind\":", e.size, files::date(d.local(e.time))));
    match v {
        View::Picture { w, h, fits } => { j.raw(&format!("\"picture\",\"w\":{w},\"h\":{h},\"fits\":{fits}}}")); }
        View::Text { text, cut } => { j.raw(&format!("\"text\",\"cut\":{cut},\"text\":")).text(&text).raw("}"); }
        View::Other => { j.raw("\"other\"}"); }
    }
    j
}

/// What the volumes hold: docs of this project, from the paths that the unit's programs name
const DISKS: [(&str, &str, &str); 12] = [
    ("\\HDD", "Speech", "Hard disk"), ("\\HDD2", "Maps", "Hard disk 2"), ("\\HDD3", "Apps", "Hard disk 3"), ("\\HDD4", "Music database", "Hard disk 4"),
    ("\\HDD5", "Address book, navigation", "Hard disk 5"), ("\\HDD6", "Browser, logs", "Hard disk 6"), ("\\HDD7", "Installations", "Hard disk 7"), ("\\HDD8", "Hard disk 8", ""), ("\\HDD9", "Hard disk 9", ""),
    ("\\SD", "Settings of the unit", "Flash memory"), ("\\SD2", "Programs of the unit", "Flash memory 2"), ("\\SD3", "Flash memory 3", ""),
];

fn places(d: &Ce, rules: &Rules) -> Json {
    let mut j = Json::default();
    j.raw("{\"is\":\"places\",\"rows\":[");
    let mut first = true;
    let mut add = |path: &[u16], name: &str, note: &str, kind: &str| {
        if !core::mem::take(&mut first) { j.raw(","); }
        j.raw("{\"path\":").text(path).raw(&format!(",\"name\":\"{name}\",\"note\":\"{note}\",\"kind\":\"{kind}\""));
        if path.len() > 1 { free(&mut j, d, path) }
        j.raw("}");
    };
    let all = files::folder(d, &wide("\\")).map_or(Vec::new(), |r| r.0);
    let sticks: Vec<Wide> = all.iter().filter(|e| e.dir).map(|e| files::join(&wide("\\"), &e.name)).filter(|p| rules.accepts(p)).collect();
    for (i, p) in sticks.iter().enumerate() { add(p, &if sticks.len() > 1 { format!("USB stick {}", i + 1) } else { "USB stick".into() }, "", "usb") }
    if d.stat(&rules.own).is_some() { add(&rules.own, "My files", "On the unit's hard disk", "own") }
    for (path, name, note) in DISKS { if all.iter().any(|e| e.dir && files::same(&e.name, &wide(&path[1..]))) { add(&wide(path), name, note, "unit") } }
    add(&wide("\\"), "All folders", "The whole unit", "unit");
    j.raw("]}");
    j
}

/* ---- working ---- */

fn name(what: What) -> &'static str { match what { What::Copy => "copy", What::Move => "move", What::Delete => "delete" } }

fn ended(what: What, r: &files::Report) {
    let mut j = Json::default();
    j.raw(&format!("{{\"is\":\"job\",\"end\":true,\"what\":\"{}\",\"files\":{},\"items\":{},\"skipped\":{},\"error\":{},\"stopped\":{},\"first\":", name(what), r.files, r.items, r.skipped, r.error, r.stopped))
        .text(&r.first).raw("}");
    reply(j)
}

fn start(what: What, items: Vec<Wide>, to: Wide) {
    let Some((own, disk)) = app(|a| if a.job.is_some() { None } else { a.disk.map(|d| (a.own.clone(), d)) }) else { return };
    log(&format!("[files] {} of {} begins", name(what), items.len()));
    OF.store(0, Relaxed);
    FILES.store(0, Relaxed);
    WORKING.store(true, Relaxed);
    let task = unit::background(move |line| { let r = files::work(&disk, &Eye(line), &Rules { own }, what, &items, &to); WORKING.store(false, Release); r }, move |n| match n {
        News::Progress(p) => {
            let t = unsafe { GetTickCount() };
            if app(|a| t.wrapping_sub(a.told) < 200 || { a.told = t; false }) { return }
            let mut j = Json::default();
            j.raw(&format!("{{\"is\":\"job\",\"what\":\"{}\",\"files\":{},\"of\":{},\"permille\":{}}}", name(what), FILES.load(Relaxed), OF.load(Relaxed), p.saturating_sub(1)));
            reply(j)
        }
        News::Done(r) => {
            log(&format!("[files] {} ends: {} files, {} left out, error {}{}", name(what), r.files, r.skipped, r.error, if r.stopped { ", stopped" } else { "" }));
            app(|a| a.job = None);
            ended(what, &r);
            look([wide("places")].into())
        }
    });
    if task.is_none() {
        WORKING.store(false, Relaxed);
        return ended(what, &files::Report { error: 8, ..Default::default() });
    }
    app(|a| a.job = task)
}
