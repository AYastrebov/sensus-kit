// SPDX-License-Identifier: MIT
//! There is no `std` here, and so no Mutex.
use crate::sleep;
use core::{cell::UnsafeCell, sync::atomic::{AtomicBool, Ordering::{Acquire, Release}}};

/// For what two threads share and hold for a few instructions only: who waits sleeps a millisecond at a time. Not twice in one thread, which would wait for ever.
pub struct Lock<T> { taken: AtomicBool, it: UnsafeCell<T> }
unsafe impl<T: Send> Sync for Lock<T> {}
impl<T> Lock<T> {
    pub const fn new(it: T) -> Self { Lock { taken: AtomicBool::new(false), it: UnsafeCell::new(it) } }
    pub fn with<R>(&self, f: impl FnOnce(&mut T) -> R) -> R {
        while self.taken.swap(true, Acquire) { sleep(1) } // a thread of lower rank may hold it: give way
        let r = f(unsafe { &mut *self.it.get() });
        self.taken.store(false, Release);
        r
    }
}
