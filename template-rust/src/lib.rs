// SPDX-License-Identifier: MIT
//! The program's side of the app: it keeps the number, because the unit may end an app at any moment and without a word.
//! The kit's crate `sensus` (kit/rust) calls `start` and the other moments of its trait `App`, and `counted` when main.qml says so (host/page.def).
#![no_std]
extern crate alloc;
use alloc::format;
use sensus::{log, page, unit};

struct Program { kept: i32 }
sensus::app! { Program, "count", count_keep(n) => counted }

impl sensus::App for Program {
    /// Once: the page is loaded.
    fn start() -> Self {
        let kept = unit::load("count").and_then(|b| Some(i32::from_le_bytes(b.try_into().ok()?))).filter(|n| *n > 0).unwrap_or(0);
        if kept > 0 { log(&format!("given back: {kept}")); page::set("back", kept) }
        Program { kept }
    }
}

impl Program {
    /// On the disk 0.7 s after the last tap, or as soon as the app leaves the screen
    fn counted(&mut self, n: i32) {
        if n == self.kept { return }
        self.kept = n;
        unit::later("count", n.to_le_bytes().into())
    }
}
