// SPDX-License-Identifier: MIT
//! The unit's disk and the USB sticks: any path, as the unit's own programs see it. Qt cannot open files on a stick, so what is there has to be read here.
//! Paths and names are the unit's 16-bit letters, for a name need not be good Unicode. Errors are the system's numbers. A sick stick can take seconds: not on Qt's thread.
//!
//! The names bound here are in OpenIHU's import list; the others are looked up while running, and all of them are in the export
//! list of a 3.2's coredll.dll. One that is missing makes its own function fail, nothing else.
use alloc::vec::Vec;
use core::{ffi::c_void, mem::transmute, ptr::{null, null_mut}, sync::atomic::{AtomicUsize, Ordering::Relaxed}};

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
    #[link_name = "ihu_x_SetFilePointer"] fn SetFilePointer(h: Handle, to: i32, high: *mut i32, from: u32) -> u32;
    #[link_name = "ihu_x_WriteFile"] fn WriteFile(h: Handle, from: *const u8, n: u32, put: *mut u32, o: Handle) -> i32;
    #[link_name = "ihu_x_FlushFileBuffers"] fn FlushFileBuffers(h: Handle) -> i32;
    #[link_name = "ihu_x_CloseHandle"] fn CloseHandle(h: Handle) -> i32;
    #[link_name = "ihu_x_DeleteFileW"] fn DeleteFileW(name: *const u16) -> i32;
    #[link_name = "ihu_x_CreateDirectoryW"] fn CreateDirectoryW(name: *const u16, sa: Handle) -> i32;
}

/// The times are UTC, in 100 ns since 1601; 0 is unknown.
pub struct Entry { pub name: Vec<u16>, pub dir: bool, pub size: u64, pub attributes: u32, pub id: u32, pub created: u64, pub accessed: u64, pub written: u64 }

/// A function that OpenIHU's list lacks: 0 not looked for yet, 1 the unit does not have it
struct Late(AtomicUsize, &'static str);
impl Late {
    const fn new(name: &'static str) -> Late { Late(AtomicUsize::new(0), name) }
    fn get(&self) -> Option<usize> {
        let mut p = self.0.load(Relaxed);
        if p == 0 {
            p = unsafe {
                let dll = LoadLibraryW(crate::wide("coredll.dll").as_ptr());
                if dll.is_null() { 1 } else { (GetProcAddressW(dll, crate::wide(self.1).as_ptr()) as usize).max(1) }
            };
            if p == 1 { crate::log(&alloc::format!("coredll.dll has no {}", self.1)) }
            self.0.store(p, Relaxed);
        }
        (p != 1).then_some(p)
    }
}
static RENAME: Late = Late::new("MoveFileW");
static RMDIR: Late = Late::new("RemoveDirectoryW");
static MARKS: Late = Late::new("SetFileAttributesW");
static SPACE: Late = Late::new("GetDiskFreeSpaceExW");
static STAMP: Late = Late::new("SetFileTime");
static LOCAL: Late = Late::new("FileTimeToLocalFileTime");

/// With the zero at the end
fn z(s: &[u16]) -> Vec<u16> { let mut v = Vec::with_capacity(s.len() + 1); v.extend_from_slice(s); v.push(0); v }
fn done(ok: i32) -> Result<(), u32> { if ok != 0 { Ok(()) } else { Err(unsafe { GetLastError() }.max(1)) } }

/* ---- files ---- */

/// Closed when it is dropped
pub struct File(Handle);
unsafe impl Send for File {}
impl Drop for File { fn drop(&mut self) { unsafe { CloseHandle(self.0); } } }
fn opened(path: &[u16], access: u32, share: u32, how: u32) -> Result<File, u32> {
    let h = unsafe { CreateFileW(z(path).as_ptr(), access, share, null_mut(), how, 0x80, null_mut()) };
    if h as usize == BAD { Err(unsafe { GetLastError() }.max(1)) } else { Ok(File(h)) }
}
impl File {
    /// To be read. The unit may go on writing to its files meanwhile.
    pub fn open(path: &[u16]) -> Result<File, u32> { opened(path, 0x8000_0000, 3, 3) }
    /// To be written. Fails with 80 if there is one.
    pub fn create(path: &[u16]) -> Result<File, u32> { opened(path, 0x4000_0000, 0, 1) }
    /// To be written, in the place of one that may be there
    pub fn replace(path: &[u16]) -> Result<File, u32> { opened(path, 0x4000_0000, 0, 2) }
    pub fn size(&self) -> u64 { let mut high = 0; let low = unsafe { GetFileSize(self.0, &mut high) }; (high as u64) << 32 | low as u64 }
    /// 0 at the end
    pub fn read(&mut self, to: &mut [u8]) -> Result<usize, u32> {
        let mut got = 0;
        done(unsafe { ReadFile(self.0, to.as_mut_ptr(), to.len() as u32, &mut got, null_mut()) }).map(|_| (got as usize).min(to.len()))
    }
    pub fn read_at(&mut self, place: u64, to: &mut [u8]) -> Result<usize, u32> {
        let mut high = (place >> 32) as i32;
        // a failure and the last place of 4 GB look the same: that one is not reached
        if unsafe { SetFilePointer(self.0, place as u32 as i32, &mut high, 0) } == u32::MAX { return Err(unsafe { GetLastError() }.max(1)) }
        self.read(to)
    }
    pub fn write(&mut self, bytes: &[u8]) -> Result<(), u32> {
        let mut put = 0;
        done(unsafe { WriteFile(self.0, bytes.as_ptr(), bytes.len() as u32, &mut put, null_mut()) })?;
        if put as usize == bytes.len() { Ok(()) } else { Err(FULL) }
    }
    /// On the disk for good. time: the `written` of the original, or 0
    pub fn finish(self, time: u64) -> Result<(), u32> {
        if let Some(f) = STAMP.get().filter(|_| time != 0) {
            let t = [time as u32, (time >> 32) as u32];
            let set: extern "C" fn(Handle, *const u32, *const u32, *const u32) -> i32 = unsafe { transmute(f) };
            set(self.0, null(), null(), t.as_ptr());
        }
        done(unsafe { FlushFileBuffers(self.0) })
    }
}

/* ---- folders, and what is in them ---- */

struct Finding(Handle);
impl Drop for Finding { fn drop(&mut self) { unsafe { FindClose(self.0); } } }
const EMPTY: Found = Found { marks: 0, made: [0; 2], used: [0; 2], written: [0; 2], high: 0, low: 0, id: 0, name: [0; 260] };
/// pattern: with the 0 at its end. It takes no memory.
fn find(pattern: &[u16], each: &mut dyn FnMut(&Found) -> bool) -> Result<(), u32> {
    let mut f = EMPTY;
    let h = unsafe { FindFirstFileW(pattern.as_ptr(), &mut f) };
    if h as usize == BAD { return match unsafe { GetLastError() } { 2 | 18 => Ok(()), e => Err(e.max(1)) } } // an empty folder
    let h = Finding(h);
    loop {
        if !each(&f) { return Ok(()) }
        if unsafe { FindNextFileW(h.0, &mut f) } == 0 { return match unsafe { GetLastError() } { 0 | 2 | 18 => Ok(()), e => Err(e) } }
    }
}
fn entry(f: &Found) -> Entry {
    let ticks = |t: [u32; 2]| (t[1] as u64) << 32 | t[0] as u64;
    Entry {
        name: f.name.iter().copied().take_while(|c| *c != 0).collect(), dir: f.marks & 0x10 != 0, size: (f.high as u64) << 32 | f.low as u64,
        attributes: f.marks, id: f.id, created: ticks(f.made), accessed: ticks(f.used), written: ticks(f.written),
    }
}
/// What is in a folder, in the order of the disk. `each` returns false to end it.
pub fn list(dir: &[u16], each: &mut dyn FnMut(Entry) -> bool) -> Result<(), u32> {
    let mut pattern = dir.to_vec();
    if pattern.last() != Some(&(b'\\' as u16)) { pattern.push(b'\\' as u16) }
    pattern.extend([b'*' as u16, 0]);
    find(&pattern, &mut |f| {
        let e = entry(f);
        let dots = e.name.len() <= 2 && e.name.iter().all(|c| *c == b'.' as u16);
        dots || each(e)
    })
}
pub fn stat(path: &[u16]) -> Option<Entry> { let mut e = None; let _ = find(&z(path), &mut |f| { e = Some(entry(f)); false }); e }

const STICKS: [u16; 5] = [b'\\' as u16, b'U' as u16, b'H' as u16, b'*' as u16, 0];
/// The USB sticks that are in: "\\UH10"
pub fn sticks() -> Vec<Vec<u16>> {
    let mut all = Vec::new();
    let _ = find(&STICKS, &mut |f| { let e = entry(f); if e.dir { let mut p = [b'\\' as u16].to_vec(); p.extend(e.name); all.push(p) } true });
    all.sort();
    all
}
/// A number that changes when a stick comes or goes. It takes no memory: ask it each second.
pub fn sticks_mark() -> u32 {
    let mut sum = 0;
    let _ = find(&STICKS, &mut |f| { for c in f.name.iter().take_while(|c| **c != 0) { sum = u32::wrapping_mul(sum, 31).wrapping_add(*c as u32) } true });
    sum
}

pub fn mkdir(path: &[u16]) -> Result<(), u32> { done(unsafe { CreateDirectoryW(z(path).as_ptr(), null_mut()) }) }
/// Again without the mark "read-only", which Windows gives some folders too
fn or_unmarked(path: &[u16], f: impl Fn(*const u16) -> i32) -> Result<(), u32> {
    let path = z(path);
    done(f(path.as_ptr())).or_else(|e| {
        let Some(marks) = MARKS.get().filter(|_| e == 5) else { return Err(e) };
        let set: extern "C" fn(*const u16, u32) -> i32 = unsafe { transmute(marks) };
        set(path.as_ptr(), 0x80);
        done(f(path.as_ptr()))
    })
}
/// Also one that is marked read-only
pub fn unlink(path: &[u16]) -> Result<(), u32> { or_unmarked(path, |p| unsafe { DeleteFileW(p) }) }
pub fn rmdir(path: &[u16]) -> Result<(), u32> {
    let f: extern "C" fn(*const u16) -> i32 = unsafe { transmute(RMDIR.get().ok_or(MISSING)?) };
    or_unmarked(path, |p| f(p))
}
/// On one volume. Fails if `to` is there.
pub fn rename(from: &[u16], to: &[u16]) -> Result<(), u32> {
    let f: extern "C" fn(*const u16, *const u16) -> i32 = unsafe { transmute(RENAME.get().ok_or(MISSING)?) };
    done(f(z(from).as_ptr(), z(to).as_ptr()))
}
/// free, size
pub fn space(dir: &[u16]) -> Option<(u64, u64)> {
    let f: extern "C" fn(*const u16, *mut u64, *mut u64, *mut u64) -> i32 = unsafe { transmute(SPACE.get()?) };
    let (mut free, mut size, mut all) = (0, 0, 0);
    (f(z(dir).as_ptr(), &mut free, &mut size, &mut all) != 0).then_some((free, size))
}
/// The unit's own time zone, for showing a time
pub fn local(time: u64) -> u64 {
    let Some(f) = LOCAL.get().filter(|_| time != 0) else { return time };
    let (from, mut to) = ([time as u32, (time >> 32) as u32], [0u32; 2]);
    let f: extern "C" fn(*const u32, *mut u32) -> i32 = unsafe { transmute(f) };
    if f(from.as_ptr(), to.as_mut_ptr()) != 0 { (to[1] as u64) << 32 | to[0] as u64 } else { time }
}

/* ---- the app's own folder ---- */

extern "C" { fn tile_base() -> *const u16; }
/// Without the 0 at its end
pub(crate) unsafe fn text(p: *const u16) -> Vec<u16> { let mut n = 0; while *p.add(n) != 0 { n += 1 } core::slice::from_raw_parts(p, n).to_vec() }
/// "\\HDD3\\Qt\\0x000000B6\\data\\", which stays over an update of the app
pub fn own() -> Vec<u16> { let mut p = unsafe { text(tile_base()) }; p.extend("data\\".encode_utf16()); p }

unsafe fn own_file(name: *const u16) -> Vec<u16> { let mut p = own(); p.extend(text(name)); p }
/// For unit.rs, which gets them from here and not by name, so that a test on the PC can bring its own. 1 if all of it is written
#[no_mangle] unsafe extern "C" fn host_write(name: *const u16, bytes: *const u8, n: u32) -> i32 {
    let written = File::replace(&own_file(name)).and_then(|mut f| f.write(if n > 0 { core::slice::from_raw_parts(bytes, n as usize) } else { &[] }).and(f.finish(0)));
    if let Err(e) = written { crate::log(&alloc::format!("not saved: error {e}")) }
    written.is_ok() as i32
}
/// The file's size, or -1; reads n bytes at the most
#[no_mangle] unsafe extern "C" fn host_read(name: *const u16, bytes: *mut u8, n: u32) -> i32 {
    let Ok(mut f) = File::open(&own_file(name)) else { return -1 };
    if n > 0 && f.read(core::slice::from_raw_parts_mut(bytes, n as usize)) != Ok(n as usize) { return -1 }
    f.size() as i32
}
