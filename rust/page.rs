// SPDX-License-Identifier: MIT
//! What the program tells the page: properties of the root of main.qml. Qt's thread only.
use alloc::{ffi::CString, vec::Vec};
use core::ffi::c_char;

extern "C" {
    fn tile_set(name: *const c_char, value: i32);
    fn tile_set_text(name: *const c_char, text: *const u16, length: i32);
    fn tile_full_screen();
}
fn property(name: &str) -> CString { CString::new(name).unwrap_or_default() }

/// Qt tells the page of a property only when its value has changed.
pub fn set(name: &str, value: i32) { unsafe { tile_set(property(name).as_ptr(), value) } }
pub fn set_text(name: &str, text: &str) { set_wide(name, &text.encode_utf16().collect::<Vec<u16>>()) }
/// For a text with the name of a file in it, which need not be good Unicode
pub fn set_wide(name: &str, text: &[u16]) { unsafe { tile_set_text(property(name).as_ptr(), text.as_ptr(), text.len() as i32) } }
pub fn full_screen() { unsafe { tile_full_screen() } }
