// SPDX-License-Identifier: MIT
//! What a Rust app on this kit is made with, so that it needs no C and hardly any `unsafe` of its own:
//!
//!   app!, App     the app and its moments, and what the page tells it (app.rs)
//!   page          what the app tells the page
//!   unit          second threads, the date, records that survive a power cut (unit.rs)
//!   disk          files and USB sticks (disk.rs)
//!   log, now, sleep
//!
//! It also brings what each Rust program needs once: the memory, the end after a panic, and the two functions that unit.rs saves with.
//! host/tile.h has the rest of what an app may ask for. Everything here is for Qt's thread, but for `log`, `now`, `sleep`, `disk`, and `unit::save` and `load`.
#![no_std]
extern crate alloc;
mod app;
pub mod disk;
pub mod page;
pub mod unit;
pub use app::{wait, App};
#[doc(hidden)] pub use {alloc::boxed::Box, app::{from_page, FromPage, Slot}};

use alloc::vec::Vec;
use core::{alloc::{GlobalAlloc, Layout}, panic::PanicInfo, ptr::null_mut, sync::atomic::{AtomicBool, AtomicPtr, Ordering::Relaxed}};

extern "C" {
    fn ihu_alloc(n: usize) -> *mut u8;
    fn ihu_free(p: *mut u8);
    #[link_name = "ihu_x_GetTickCount"] fn GetTickCount() -> u32;
    #[link_name = "ihu_x_Sleep"] fn Sleep(ms: u32);
    fn host_log(utf16: *const u16);
    fn host_fail() -> !;
}

struct Heap;
unsafe impl GlobalAlloc for Heap {
    unsafe fn alloc(&self, l: Layout) -> *mut u8 {
        let a = l.align().max(8);
        let Some(n) = l.size().checked_add(a) else { return null_mut() };
        let raw = ihu_alloc(n);
        if raw.is_null() { return raw }
        let p = raw.add(a - raw as usize % a);
        *(p as *mut usize).sub(1) = raw as usize;
        p
    }
    unsafe fn dealloc(&self, p: *mut u8, _: Layout) { ihu_free(*(p as *mut usize).sub(1) as *mut u8) }
}
#[global_allocator] static HEAP: Heap = Heap;

/// Milliseconds since the unit started; compare with `wrapping_sub`.
pub fn now() -> u32 { unsafe { GetTickCount() } }
/// Not on Qt's thread, but for the last moments of the app.
pub fn sleep(ms: u32) { unsafe { Sleep(ms) } }
/// With the 0 at the end that the unit's functions want
pub fn wide(s: &str) -> Vec<u16> { s.encode_utf16().chain([0]).collect() }

/* ---- the log, and the end after a panic ---- */

static TAG: AtomicPtr<&'static str> = AtomicPtr::new(null_mut());
#[doc(hidden)] pub fn set_tag(tag: &'static &'static str) { TAG.store(tag as *const _ as *mut _, Relaxed) }
fn tag() -> &'static str { unsafe { TAG.load(Relaxed).as_ref() }.copied().unwrap_or("app") }

/// A line in the log, with the app's tag before it. Other apps can read the log and testers send theirs on: nothing private, so never the name of a file.
pub fn log(s: &str) { unsafe { host_log(wide(&alloc::format!("[{}] {s}", tag())).as_ptr()) } }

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
