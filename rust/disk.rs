// SPDX-License-Identifier: MIT
//! The unit's disk and the USB sticks: any path, as the unit's own programs see it. Qt cannot open files on a stick, so what is there has to be read here.
//! Paths and names are the unit's 16-bit letters, for a name need not be good Unicode. Errors are the system's numbers. A sick stick can take seconds: not on Qt's thread.
//!
//! The names bound here are in OpenIHU's import list; the others are looked up while running, and all of them are in the export
//! list of a 3.2's coredll.dll. One that is missing makes its own function fail, nothing else.
use alloc::vec::Vec;
use core::{ffi::c_void, mem::transmute, ptr::{null, null_mut}};

type Handle = *mut c_void;
const BAD: usize = usize::MAX;
/// The unit does not have the function.
pub const MISSING: u32 = 120;
/// The disk is full.
pub const FULL: u32 = 112;
#[repr(C)] struct Found { marks: u32, made: [u32; 2], used: [u32; 2], written: [u32; 2], high: u32, low: u32, id: u32, name: [u16; 260] }

extern "C" {
    #[link_name = "ihu_x_LoadLibraryW"] fn LoadLibraryW(name: *const u16) -> Handle;
    #[link_name = "ihu_x_GetProcAddressW"] fn GetProcAddressW(dll: Handle, name: *const u16) -> *const c_void;
    #[link_name = "ihu_x_GetLastError"] fn GetLastError() -> u32;
    #[link_name = "ihu_x_FindFirstFileW"] fn FindFirstFileW(pattern: *const u16, to: *mut Found) -> Handle;
    #[link_name = "ihu_x_FindNextFileW"] fn FindNextFileW(h: Handle, to: *mut Found) -> i32;
    #[link_name = "ihu_x_FindClose"] fn FindClose(h: Handle) -> i32;
    #[link_name = "ihu_x_CreateFileW"] fn CreateFileW(name: *const u16, access: u32, share: u32, sa: Handle, how: u32, flags: u32, like: Handle) -> Handle;
    #[link_name = "ihu_x_ReadFile"] fn ReadFile(h: Handle, to: *mut u8, n: u32, got: *mut u32, o: Handle) -> i32;
    #[link_name = "ihu_x_GetFileSize"] fn GetFileSize(h: Handle, high: *mut u32) -> u32;
    #[link_name = "ihu_x_WriteFile"] fn WriteFile(h: Handle, from: *const u8, n: u32, put: *mut u32, o: Handle) -> i32;
    #[link_name = "ihu_x_FlushFileBuffers"] fn FlushFileBuffers(h: Handle) -> i32;
    #[link_name = "ihu_x_CloseHandle"] fn CloseHandle(h: Handle) -> i32;
    #[link_name = "ihu_x_DeleteFileW"] fn DeleteFileW(name: *const u16) -> i32;
    #[link_name = "ihu_x_CreateDirectoryW"] fn CreateDirectoryW(name: *const u16, sa: Handle) -> i32;
}

/// The times are UTC, in 100 ns since 1601; 0 is unknown.
pub struct Entry { pub name: Vec<u16>, pub dir: bool, pub size: u64, pub attributes: u32, pub id: u32, pub created: u64, pub accessed: u64, pub written: u64 }

/// Addresses in coredll.dll, 0 if there is none
#[derive(Clone, Copy)] pub struct Disk { rename: usize, rmdir: usize, marks: usize, space: usize, stamp: usize, local: usize }

/// With the zero at the end
fn z(s: &[u16]) -> Vec<u16> { let mut v = Vec::with_capacity(s.len() + 1); v.extend_from_slice(s); v.push(0); v }
fn done(ok: i32) -> Result<(), u32> { if ok != 0 { Ok(()) } else { Err(unsafe { GetLastError() }.max(1)) } }

/// Closed when it is dropped
pub struct File(Handle);
impl Drop for File { fn drop(&mut self) { unsafe { CloseHandle(self.0); } } }
struct Finding(Handle);
impl Drop for Finding { fn drop(&mut self) { unsafe { FindClose(self.0); } } }

const EMPTY: Found = Found { marks: 0, made: [0; 2], used: [0; 2], written: [0; 2], high: 0, low: 0, id: 0, name: [0; 260] };

/// A number that changes when a stick comes or goes. It takes no memory, for it is asked all the time.
pub fn sticks() -> u32 {
    const PATTERN: [u16; 5] = [b'\\' as u16, b'U' as u16, b'H' as u16, b'*' as u16, 0];
    let (mut f, mut sum) = (EMPTY, 1u32);
    let h = unsafe { FindFirstFileW(PATTERN.as_ptr(), &mut f) };
    if h as usize == BAD { return 0 }
    let h = Finding(h);
    loop {
        for c in f.name.iter().take_while(|c| **c != 0) { sum = sum.wrapping_mul(31).wrapping_add(*c as u32) }
        if unsafe { FindNextFileW(h.0, &mut f) } == 0 { return sum }
    }
}

impl Disk {
    pub fn new() -> Disk {
        let find = |name: &str| unsafe {
            let dll = LoadLibraryW(crate::wide("coredll.dll").as_ptr());
            let p = if dll.is_null() { null() } else { GetProcAddressW(dll, crate::wide(name).as_ptr()) };
            if p.is_null() { crate::log(&alloc::format!("coredll.dll has no {name}")) }
            p as usize
        };
        Disk { rename: find("MoveFileW"), rmdir: find("RemoveDirectoryW"), marks: find("SetFileAttributesW"), space: find("GetDiskFreeSpaceExW"), stamp: find("SetFileTime"), local: find("FileTimeToLocalFileTime") }
    }
    fn entry(f: &Found) -> Entry {
        let name = f.name.iter().copied().take_while(|c| *c != 0).collect();
        let ticks = |t: [u32; 2]| (t[1] as u64) << 32 | t[0] as u64;
        Entry {
            name, dir: f.marks & 0x10 != 0, size: (f.high as u64) << 32 | f.low as u64,
            attributes: f.marks, id: f.id, created: ticks(f.made), accessed: ticks(f.used), written: ticks(f.written),
        }
    }
    /// The unit's own time zone, for showing a time
    pub fn local(&self, time: u64) -> u64 {
        if self.local == 0 || time == 0 { return time }
        let (from, mut to) = ([time as u32, (time >> 32) as u32], [0u32; 2]);
        let f: extern "C" fn(*const u32, *mut u32) -> i32 = unsafe { transmute(self.local) };
        if f(from.as_ptr(), to.as_mut_ptr()) != 0 { (to[1] as u64) << 32 | to[0] as u64 } else { time }
    }
}

impl Disk {
    /// What is in a folder, in the order of the disk. `each` returns false to end it.
    pub fn list(&self, dir: &[u16], each: &mut dyn FnMut(Entry) -> bool) -> Result<(), u32> {
        let mut pattern = dir.to_vec();
        if pattern.last() != Some(&(b'\\' as u16)) { pattern.push(b'\\' as u16) }
        pattern.extend([b'*' as u16, 0]);
        let mut f = EMPTY;
        let h = unsafe { FindFirstFileW(pattern.as_ptr(), &mut f) };
        if h as usize == BAD { return match unsafe { GetLastError() } { 2 | 18 => Ok(()), e => Err(e.max(1)) } } // an empty folder
        let h = Finding(h);
        loop {
            let e = Self::entry(&f);
            let dots = e.name.len() <= 2 && e.name.iter().all(|c| *c == b'.' as u16);
            if !dots && !each(e) { return Ok(()) }
            if unsafe { FindNextFileW(h.0, &mut f) } == 0 { return match unsafe { GetLastError() } { 0 | 2 | 18 => Ok(()), e => Err(e) } }
        }
    }
    pub fn stat(&self, path: &[u16]) -> Option<Entry> {
        let mut f = EMPTY;
        let h = unsafe { FindFirstFileW(z(path).as_ptr(), &mut f) };
        if h as usize == BAD { return None }
        drop(Finding(h));
        Some(Self::entry(&f))
    }
    pub fn open(&self, path: &[u16]) -> Result<File, u32> {
        // the unit may go on writing to its files meanwhile
        let h = unsafe { CreateFileW(z(path).as_ptr(), 0x8000_0000, 3, null_mut(), 3, 0x80, null_mut()) };
        if h as usize == BAD { Err(unsafe { GetLastError() }.max(1)) } else { Ok(File(h)) }
    }
    /// 0 at the end
    pub fn read(&self, f: &mut File, to: &mut [u8]) -> Result<usize, u32> {
        let mut got = 0;
        done(unsafe { ReadFile(f.0, to.as_mut_ptr(), to.len() as u32, &mut got, null_mut()) }).map(|_| got as usize)
    }
    /// Fails with 80 if there is one.
    pub fn create(&self, path: &[u16]) -> Result<File, u32> {
        let h = unsafe { CreateFileW(z(path).as_ptr(), 0x4000_0000, 0, null_mut(), 1, 0x80, null_mut()) };
        if h as usize == BAD { Err(unsafe { GetLastError() }.max(1)) } else { Ok(File(h)) }
    }
    pub fn write(&self, f: &mut File, bytes: &[u8]) -> Result<(), u32> {
        let mut put = 0;
        done(unsafe { WriteFile(f.0, bytes.as_ptr(), bytes.len() as u32, &mut put, null_mut()) })?;
        if put as usize == bytes.len() { Ok(()) } else { Err(FULL) }
    }
    /// On the disk for good. time: the `written` of the original, or 0
    pub fn finish(&self, f: File, time: u64) -> Result<(), u32> {
        if self.stamp != 0 && time != 0 {
            let t = [time as u32, (time >> 32) as u32];
            let set: extern "C" fn(Handle, *const u32, *const u32, *const u32) -> i32 = unsafe { transmute(self.stamp) };
            set(f.0, null(), null(), t.as_ptr());
        }
        done(unsafe { FlushFileBuffers(f.0) })
    }
    pub fn mkdir(&self, path: &[u16]) -> Result<(), u32> { done(unsafe { CreateDirectoryW(z(path).as_ptr(), null_mut()) }) }
    /// Also one that is marked read-only
    pub fn unlink(&self, path: &[u16]) -> Result<(), u32> {
        let path = z(path);
        done(unsafe { DeleteFileW(path.as_ptr()) }).or_else(|e| {
            if self.marks == 0 || e != 5 { return Err(e) }
            let set: extern "C" fn(*const u16, u32) -> i32 = unsafe { transmute(self.marks) };
            set(path.as_ptr(), 0x80);
            done(unsafe { DeleteFileW(path.as_ptr()) })
        })
    }
    pub fn rmdir(&self, path: &[u16]) -> Result<(), u32> {
        if self.rmdir == 0 { return Err(MISSING) }
        let f: extern "C" fn(*const u16) -> i32 = unsafe { transmute(self.rmdir) };
        let path = z(path);
        done(f(path.as_ptr())).or_else(|e| { // Windows marks some folders read-only
            if self.marks == 0 || e != 5 { return Err(e) }
            let set: extern "C" fn(*const u16, u32) -> i32 = unsafe { transmute(self.marks) };
            set(path.as_ptr(), 0x80);
            done(f(path.as_ptr()))
        })
    }
    /// On one volume. Fails if `to` is there.
    pub fn rename(&self, from: &[u16], to: &[u16]) -> Result<(), u32> {
        if self.rename == 0 { return Err(MISSING) }
        let f: extern "C" fn(*const u16, *const u16) -> i32 = unsafe { transmute(self.rename) };
        done(f(z(from).as_ptr(), z(to).as_ptr()))
    }
    /// free, size
    pub fn space(&self, dir: &[u16]) -> Option<(u64, u64)> {
        if self.space == 0 { return None }
        let f: extern "C" fn(*const u16, *mut u64, *mut u64, *mut u64) -> i32 = unsafe { transmute(self.space) };
        let (mut free, mut size, mut all) = (0, 0, 0);
        (f(z(dir).as_ptr(), &mut free, &mut size, &mut all) != 0).then_some((free, size))
    }
}

/* ---- the app's own folder ---- */

extern "C" { fn tile_base() -> *const u16; }
/// "\HDD3\Qt\0x000000B6\data\", which stays over an update of the app
pub fn own() -> Vec<u16> {
    let (base, mut n) = (unsafe { tile_base() }, 0);
    while unsafe { *base.add(n) } != 0 { n += 1 }
    let mut p = unsafe { core::slice::from_raw_parts(base, n) }.to_vec();
    p.extend("data\\".encode_utf16());
    p
}
unsafe fn own_file(name: *const u16, access: u32, how: u32) -> Option<File> {
    let mut p = own();
    let mut n = 0;
    while *name.add(n) != 0 { p.push(*name.add(n)); n += 1 }
    p.push(0);
    let h = CreateFileW(p.as_ptr(), access, 0, null_mut(), how, 0x80, null_mut());
    (h as usize != BAD).then_some(File(h))
}
/// For unit.rs, which has them from the host in an app without this crate. 1 if all of it is written
#[no_mangle] unsafe extern "C" fn host_write(name: *const u16, bytes: *const u8, n: u32) -> i32 {
    let mut put = 0;
    let written = match own_file(name, 0x4000_0000, 2) {
        Some(f) => done((WriteFile(f.0, bytes, n, &mut put, null_mut()) != 0 && put == n) as i32).and(done(FlushFileBuffers(f.0))),
        None => done(0),
    };
    if let Err(e) = written { crate::log(&alloc::format!("not saved: error {e}")) }
    written.is_ok() as i32
}
/// The file's size, or -1; reads n bytes at the most
#[no_mangle] unsafe extern "C" fn host_read(name: *const u16, bytes: *mut u8, n: u32) -> i32 {
    let Some(f) = own_file(name, 0x8000_0000, 3) else { return -1 };
    let (mut got, size) = (0, GetFileSize(f.0, null_mut()));
    if n > 0 && (ReadFile(f.0, bytes, n, &mut got, null_mut()) == 0 || got != n) { return -1 }
    size as i32
}
