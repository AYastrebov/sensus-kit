// SPDX-License-Identifier: MIT
//! A call into the unit's own libraries that nobody has tried on this unit may end the app. `once` remembers that on the disk, so that it does not happen at every start.
use crate::wide;

extern "C" {
    fn may_ask(name: *const u16) -> i32;
    fn asked_well(name: *const u16);
}
/// None: the app ended in this call the last time, in this version. name: a file of data\\ of its own, such as "asking-font"
pub fn once<T>(name: &str, call: impl FnOnce() -> T) -> Option<T> {
    let name = wide(name);
    if unsafe { may_ask(name.as_ptr()) } == 0 { return None }
    let t = call();
    unsafe { asked_well(name.as_ptr()) }
    Some(t)
}
