// SPDX-License-Identifier: MIT
//! What a Rust app on this kit is made with, so that it needs no C and hardly any `unsafe` of its own:
//!
//!   app!, App     the app and its moments, and what the page tells it (app.rs)
//!   page          what the app tells the page
//!   unit          second threads, the date, records that survive a power cut (unit.rs)
//!   disk          files and USB sticks (disk.rs)
//!   sound         the car's music output, and the song on the driver display (sound.rs)
//!   ask           care with a call that nobody has tried on this unit
//!   Lock          for what two threads share
//!   log, now, sleep
//!
//! It also brings what each Rust program needs once: the memory (heap.rs; the feature `pool` is for an app with very many small pieces), the end after a panic, and the two functions that unit.rs saves with.
//! A program with another host than tile.cpp (the Slint apps) can use all but `app!`, `page`, and `sound` and `ask`, which need host/car: the host gives `host_log`, `host_fail`, `host_thread` and `tile_base`.
//! host/tile.h has the rest of what an app may ask for. Everything here is for Qt's thread, but for `log`, `now`, `sleep`, `disk`, `sound`, `ask`, `Lock`, and `unit::save` and `load`.
#![no_std]
extern crate alloc;
mod app;
pub mod ask;
pub mod disk;
mod heap;
mod lock;
pub mod page;
pub mod sound;
pub mod unit;
pub use {app::{wait, App}, lock::Lock};
#[doc(hidden)] pub use {alloc::boxed::Box, app::{from_page, FromPage, Slot}};

use alloc::vec::Vec;
use core::{panic::PanicInfo, ptr::null_mut, sync::atomic::{AtomicBool, AtomicPtr, Ordering::Relaxed}};

extern "C" {
    #[link_name = "ihu_x_GetTickCount"] fn GetTickCount() -> u32;
    #[link_name = "ihu_x_Sleep"] fn Sleep(ms: u32);
    fn host_log(utf16: *const u16);
    fn host_fail() -> !;
}

/// Milliseconds since the unit started; compare with `wrapping_sub`.
pub fn now() -> u32 { unsafe { GetTickCount() } }
/// Not on Qt's thread, but for the last moments of the app.
pub fn sleep(ms: u32) { unsafe { Sleep(ms) } }
/// With the 0 at the end that the unit's functions want
pub fn wide(s: &str) -> Vec<u16> { s.encode_utf16().chain([0]).collect() }

/* ---- the log, and the end after a panic ---- */

static TAG: AtomicPtr<&'static str> = AtomicPtr::new(null_mut());
/// `app!` does it. A program with a host of its own calls it first of all.
pub fn set_tag(tag: &'static &'static str) { TAG.store(tag as *const _ as *mut _, Relaxed) }
fn tag() -> &'static str { unsafe { TAG.load(Relaxed).as_ref() }.copied().unwrap_or("app") }

/// A line in the log, with the app's tag before it. Other apps can read the log and testers send theirs on: nothing private, so never the name of a file.
pub fn log(s: &str) { log_line(&alloc::format!("[{}] {s}", tag())) }
/// The same for a program whose parts have tags of their own: "[net] connected"
pub fn log_line(s: &str) { unsafe { host_log(wide(s).as_ptr()) } }

static FAILED: AtomicBool = AtomicBool::new(false);
/// Where it was is written down, but not the message: `unwrap` and `expect` put into it what the app had in hand, and that may be the user's.
#[panic_handler] fn panic(i: &PanicInfo) -> ! {
    if FAILED.swap(true, Relaxed) { // writing it down took memory, and that may be what is missing
        let mut line = [0u16; 80];
        let text = ["[", tag(), "] out of memory, or failed twice"];
        for (to, c) in line[..79].iter_mut().zip(text.iter().flat_map(|t| t.bytes())) { *to = c as u16 }
        unsafe { host_log(line.as_ptr()); host_fail() }
    }
    match i.location() { Some(l) => log(&alloc::format!("panicked at {}:{}", l.file(), l.line())), None => log("panicked") }
    unsafe { host_fail() }
}

/// LLVM makes a call of it out of a loop that looks for the end of a text. Volatile, or it would do so here too.
#[no_mangle] unsafe extern "C" fn wcslen(s: *const u16) -> usize { let mut n = 0; while s.add(n).read_volatile() != 0 { n += 1 } n }
