// SPDX-License-Identifier: MIT
//! The app and its moments. An app is one value that lives from `start` to the end, and `app!` once in its lib.rs:
//!
//!   struct Counter { n: i32 }
//!   impl sensus::App for Counter { fn start() -> Self { Counter { n: 0 } } }
//!   impl Counter { fn counted(&mut self, n: i32) { self.n = n } }
//!   sensus::app! { Counter, "count",               // the tag of its lines in the log
//!       count_keep(n) => counted,                  // counted(int)  count_keep   in host/page.def
//!       count_name(text) => named,                 // renamed(QString)  count_name: the method takes a String, or a Vec<u16> for names of files
//!   }
//!
//! `Counter::with(|a| ...)` reaches it from the news of `unit::background`. Not from its own methods: it is in use there already, and the program ends.
//! An app that needs another moment of host/tile.h (`on_draw`, `on_fast`, ...) writes that function itself, with `Counter::try_with`.
use crate::{sleep, unit};
use alloc::{boxed::Box, string::String, vec::Vec};
use core::{cell::RefCell, mem::take};

/// All of it runs on Qt's thread, about which the page waits: what may take long belongs in `unit::background`.
pub trait App: Sized + 'static {
    /// The page is loaded and has its place.
    fn start() -> Self;
    /// Every 20 ms, on the screen or not.
    fn beat(&mut self) {}
    /// It comes to the screen or has left it. The unit may end an app that has left without another word: save now. What `unit::later` holds is saved right after this.
    fn shown(&mut self, _shown: bool) {}
    /// The unit closes the app in good order, which it need not do. What `unit::later` holds is saved right after this.
    fn end(&mut self) {}
}

type Call<A> = Box<dyn FnOnce(&mut A)>;
/// The app, and what waits for it: what the page says waits for the next beat, so that neither side is called in the middle of its own work.
#[doc(hidden)] pub struct Slot<A> { app: RefCell<Option<A>>, waiting: RefCell<Vec<Call<A>>> }
unsafe impl<A> Sync for Slot<A> {} // Qt's thread only
impl<A: App> Slot<A> {
    pub const fn new() -> Self { Slot { app: RefCell::new(None), waiting: RefCell::new(Vec::new()) } }
    pub fn with<R>(&self, f: impl FnOnce(&mut A) -> R) -> R { f(self.app.borrow_mut().as_mut().expect("the app has not started")) }
    pub fn try_with<R>(&self, f: impl FnOnce(&mut A) -> R) -> Option<R> { self.app.try_borrow_mut().ok()?.as_mut().map(f) }
    pub fn later(&self, c: Call<A>) { self.waiting.borrow_mut().push(c) }
    /// What waits, in its order. Nothing, before the start or while the app is at work: then the next beat does it.
    fn turn(&self) {
        let Ok(mut app) = self.app.try_borrow_mut() else { return };
        let Some(a) = app.as_mut() else { return };
        loop {
            let calls = take(&mut *self.waiting.borrow_mut());
            if calls.is_empty() { return }
            for c in calls { c(a) }
        }
    }
    pub fn start(&self) { let a = A::start(); *self.app.borrow_mut() = Some(a); self.turn() }
    pub fn beat(&self) { unit::poll(); self.turn(); self.with(A::beat) }
    /// The first time comes before the start: the window is shown as soon as it has a place.
    pub fn shown(&self, shown: bool) {
        self.later(Box::new(move |a| a.shown(shown)));
        self.turn();
        if !shown { unit::flush() }
    }
    pub fn end(&self) {
        self.turn();
        self.try_with(A::end);
        unit::flush()
    }
}

/// What a QString of the page can become
#[doc(hidden)] pub trait FromPage { fn from_page(text: &[u16]) -> Self; }
impl FromPage for Vec<u16> { fn from_page(t: &[u16]) -> Self { t.to_vec() } }
impl FromPage for String { fn from_page(t: &[u16]) -> Self { String::from_utf16_lossy(t) } }
/// # Safety
/// `text` has `n` letters.
#[doc(hidden)] pub unsafe fn from_page<T: FromPage>(text: *const u16, n: i32) -> T { T::from_page(if n > 0 { core::slice::from_raw_parts(text, n as usize) } else { &[] }) }

/// While the app ends: waits until `done`, two seconds at the most, for a second thread that has been told to stop. false: it did not come to an end.
pub fn wait(done: impl Fn() -> bool) -> bool {
    for _ in 0..100 { if done() { return true } sleep(20) }
    done()
}

// tools/ihu-slots.py finds the names of the moments below, and tile.cpp then calls them.
#[macro_export] macro_rules! app {
    ($app:ty, $tag:literal $(, $name:ident ($($arg:tt)*) => $method:ident)* $(,)?) => {
        static SENSUS_APP: $crate::Slot<$app> = $crate::Slot::new();
        impl $app {
            /// For the news of a second thread; not from the app's own methods.
            #[allow(dead_code)] pub fn with<R>(f: impl FnOnce(&mut $app) -> R) -> R { SENSUS_APP.with(f) }
            /// The same for a function that Qt may call at any moment. None: the app has not started, or is at work.
            #[allow(dead_code)] pub fn try_with<R>(f: impl FnOnce(&mut $app) -> R) -> Option<R> { SENSUS_APP.try_with(f) }
        }
        #[no_mangle] pub extern "C" fn on_start() { $crate::set_tag(&$tag); SENSUS_APP.start() }
        #[no_mangle] pub extern "C" fn on_beat() { SENSUS_APP.beat() }
        #[no_mangle] pub extern "C" fn on_shown(shown: i32) { SENSUS_APP.shown(shown != 0) }
        #[no_mangle] pub extern "C" fn on_end() { SENSUS_APP.end() }
        $($crate::page_call! { $app, $name ($($arg)*) => $method })*
    };
}
/// One function that host/page.def names
#[doc(hidden)] #[macro_export] macro_rules! page_call {
    ($app:ty, $name:ident (text) => $method:ident) => {
        #[no_mangle] pub unsafe extern "C" fn $name(text: *const u16, n: i32) {
            let text = $crate::from_page(text, n);
            SENSUS_APP.later($crate::Box::new(move |a: &mut $app| a.$method(text)))
        }
    };
    ($app:ty, $name:ident ($($n:ident),*) => $method:ident) => {
        #[no_mangle] pub extern "C" fn $name($($n: i32),*) { SENSUS_APP.later($crate::Box::new(move |a: &mut $app| a.$method($($n),*))) }
    };
}
