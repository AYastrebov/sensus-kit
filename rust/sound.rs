// SPDX-License-Identifier: MIT
//! The car's music output and, for the app that has it, four lines and a picture on the driver display. host/car/ does the calls and says in the log what came of them.
//! The car gives the output to one app at a time. Ours is asked for when it opens, which stops the radio, and left alone as soon as the car gives it to another.
use alloc::{ffi::CString, vec::Vec};
use core::{ffi::c_char, sync::atomic::{AtomicBool, Ordering::Relaxed}};

extern "C" {
    fn sound_open(rate: i32) -> i32;
    fn sound_put(stereo: *const i16, number: i32) -> i32;
    fn sound_waiting(playing: *mut i32) -> i32;
    fn sound_close();
    fn sound_idle();
    fn sound_whose() -> i32;
    fn sound_ask();
    fn dim_say(lines: *const *const c_char, picture: *const c_char) -> i32;
}
/// What `put` takes at a time, each frame a left and a right number
pub const FRAMES: usize = 2048;
#[derive(Clone, Copy, PartialEq, Debug)] pub enum Open { Good, /** this unit cannot, or not at this rate */ No, /** the car has given it to another */ Taken }
#[derive(Clone, Copy, PartialEq, Debug)] pub enum Whose { Ours, Another, /** the car was not asked: before the first `open`, or on a unit that has no such calls */ Nobody }

/// There is one. It belongs on a thread of its own, since `open` and `put` wait.
pub struct Output(());
static GIVEN: AtomicBool = AtomicBool::new(false);
impl Output {
    /// The one there is, the first time.
    pub fn take() -> Option<Output> { (!GIVEN.swap(true, Relaxed)).then_some(Output(())) }
    /// Waits up to two seconds for the car's answer.
    pub fn open(&mut self, rate: i32) -> Open { match unsafe { sound_open(rate) } { 1 => Open::Good, 0 => Open::No, _ => Open::Taken } }
    /// Waits for room. number: any, for `waiting`. false: it cannot go on, see `whose`
    pub fn put(&mut self, stereo: &[i16], number: i32) -> bool { assert!(stereo.len() >= FRAMES * 2); unsafe { sound_put(stereo.as_ptr(), number) != 0 } }
    /// How many are not played yet, and the number of the one that sounds
    pub fn waiting(&mut self) -> (i32, i32) { let mut n = 0; (unsafe { sound_waiting(&mut n) }, n) }
    /// Silence at once
    pub fn close(&mut self) { unsafe { sound_close() } }
    /// Nothing is to play any more: the car gets its output back.
    pub fn idle(&mut self) { unsafe { sound_idle() } }
    pub fn whose(&self) -> Whose { match unsafe { sound_whose() } { 1 => Whose::Ours, 0 => Whose::Another, _ => Whose::Nobody } }
    /// While it is another's, again and again: the car may give it back without a word.
    pub fn ask(&mut self) { unsafe { sound_ask() } }
    /// On the driver display, while the output is ours. picture: the path of a BMP of 100 x 100, or "". Some(false): refused for now; None: not on this unit
    pub fn show(&mut self, lines: [&str; 4], picture: &str) -> Option<bool> {
        let c = |s: &str| CString::new(s.bytes().take_while(|b| *b != 0).collect::<Vec<u8>>()).unwrap_or_default();
        let (lines, picture) = (lines.map(c), c(picture));
        match unsafe { dim_say(lines.each_ref().map(|l| l.as_ptr()).as_ptr(), picture.as_ptr()) } { -1 => None, n => Some(n != 0) }
    }
}
