// SPDX-License-Identifier: MIT
//! What the program tells the page: properties of the root of main.qml. And where the page is. Qt's thread only, but for `folder`.
use alloc::{ffi::CString, vec::Vec};
use core::ffi::c_char;

extern "C" {
    fn tile_set(name: *const c_char, value: i32);
    fn tile_set_text(name: *const c_char, text: *const u16, length: i32);
    fn tile_full_screen();
    fn tile_redraw();
    fn tile_shown() -> i32;
    fn tile_place() -> *const Place;
    fn tile_dir() -> *const u16;
}
/// Where the page draws, in pixels. In a half tile it is below the banner, in which the unit takes the touches.
#[repr(C)] #[derive(Clone, Copy, PartialEq, Debug)] pub struct Place { pub x: i32, pub y: i32, pub w: i32, pub h: i32, pub banner: i32, /** 2 closed, 3 half, 4 the whole screen */ pub state: i32 }
fn property(name: &str) -> CString { CString::new(name).unwrap_or_default() }

/// Qt tells the page of a property only when its value has changed.
pub fn set(name: &str, value: i32) { unsafe { tile_set(property(name).as_ptr(), value) } }
pub fn set_text(name: &str, text: &str) { set_wide(name, &text.encode_utf16().collect::<Vec<u16>>()) }
/// For a text with the name of a file in it, which need not be good Unicode
pub fn set_wide(name: &str, text: &[u16]) { unsafe { tile_set_text(property(name).as_ptr(), text.as_ptr(), text.len() as i32) } }
pub fn full_screen() { unsafe { tile_full_screen() } }
/// A new frame, as soon as Qt likes: for an app that draws over the page
pub fn redraw() { unsafe { tile_redraw() } }
pub fn shown() -> bool { unsafe { tile_shown() != 0 } }
pub fn place() -> Place { unsafe { *tile_place() } }
/// "\\HDD3\\Qt\\0x000000B6\\app\\", the package. An update replaces it: what the app keeps belongs in `disk::own`.
pub fn folder() -> Vec<u16> { unsafe { crate::disk::text(tile_dir()) } }
