// SPDX-License-Identifier: MIT
//! Memory. Each piece is the unit's own. With the feature `pool` the small ones come out of 64 KB blocks, by size, and go back to a list of their size;
//! the blocks are kept until the app ends.
use core::{alloc::{GlobalAlloc, Layout}, ptr::null_mut};

extern "C" {
    fn ihu_alloc(n: usize) -> *mut u8;
    fn ihu_free(p: *mut u8);
}
#[cfg(not(feature = "pool"))] #[global_allocator] static HEAP: Plain = Plain;
#[cfg(feature = "pool")] #[global_allocator] static HEAP: pool::Pool = pool::Pool::new();

struct Plain;
unsafe impl GlobalAlloc for Plain {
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

#[cfg(feature = "pool")] mod pool {
    use super::*;
    use crate::Lock;
    const SIZES: [usize; 10] = [16, 32, 48, 64, 96, 128, 192, 256, 384, 512];
    const BLOCK: usize = 65536;
    struct Lists { free: [*mut u8; 10], at: *mut u8, left: usize }
    unsafe impl Send for Lists {}
    pub struct Pool(Lock<Lists>);
    fn class(l: &Layout) -> Option<usize> { if l.align() > 8 { None } else { SIZES.iter().position(|s| *s >= l.size()) } }
    impl Pool { pub const fn new() -> Pool { Pool(Lock::new(Lists { free: [null_mut(); 10], at: null_mut(), left: 0 })) } }
    unsafe impl GlobalAlloc for Pool {
        unsafe fn alloc(&self, l: Layout) -> *mut u8 {
            let Some(c) = class(&l) else { return Plain.alloc(l) };
            self.0.with(|s| {
                let p = s.free[c];
                if !p.is_null() { s.free[c] = *(p as *mut *mut u8); return p }
                if s.left < SIZES[c] {
                    let raw = ihu_alloc(BLOCK + 8);
                    if raw.is_null() { return raw }
                    s.at = raw.add(8 - raw as usize % 8);
                    s.left = BLOCK;
                }
                let p = s.at;
                s.at = p.add(SIZES[c]);
                s.left -= SIZES[c];
                p
            })
        }
        unsafe fn dealloc(&self, p: *mut u8, l: Layout) {
            match class(&l) {
                Some(c) => self.0.with(|s| { *(p as *mut *mut u8) = s.free[c]; s.free[c] = p }),
                None => Plain.dealloc(p, l),
            }
        }
    }
}
