# sensus-kit

What every tile app for Volvo Sensus head units (IHU) shares: Windows CE 7 on ARM, Qt 5.1.0, 768x1024 portrait. Not Android. The apps are in repositories of their own
(`sensus-stopwatch`, `sensus-files`, `sensus-nes`; Slint apps in `sensus-slint`), each with this kit pinned as the submodule `kit/`. **A change here reaches an app only when its pin moves.**

## Layout

- `host/tile.cpp`: the view program of every app, MIT. `host/tile.h` is what an app can add: the moments (`on_start`, `on_beat`, ...) and what it may ask for (`tile_set`, ...).
  An app's `host/page.def` names the signals of its page; `tools/ihu-slots.py` writes Qt's tables for them (`build/slots.inc`), since the unit has no moc.
- `host/log.c`, `crash.c`, `guard.h`, `rt64.c`, `start.c`: the log, crash reports, the guard against endless restarts, 64-bit division, the C start-up without memcpy.
- `host/qt51.h`, `qt.imports`: Qt 5.1.0 declared by hand, and the names taken from the unit's DLLs.
- `app.mk`: the build of every app. `template/`: the app that `skills/sensus-kit/scripts/new-app.py` copies; with `--rust`, `template-rust/` over it. `qml/`: shared page parts; an app's own file of the same name replaces one.
- `rust/`: the crate `sensus`, for an app written in Rust with a QML page: `app.rs` (the trait `App`, the macro `app!`), `page.rs`, `disk.rs`, `unit.rs`, `sound.rs`, `ask.rs`, `lock.rs`, `heap.rs` (the feature `pool`), and in `lib.rs` the log and the panic. `sensus-files` is the
  small example, `sensus-volvamp` the large one. `sensus-slint` has the crate under a host of its own, without `app!`, `page`, `sound` and `ask`; its test compiles `unit.rs` alone on the PC, with stand-ins for `host_read` and `host_write`: keep that possible. `rust/rustflags.py`: the flags.
- `host/car/`, with `host/car.h`: the car's music output, the driver display, and `may_ask` for calls that nobody has tried on a unit. `app.mk` makes a library of it, so an app that calls none of it has none of it in its program.
- `sim/ihu-tile-sim.py`: runs the real ARM program against stand-ins for Qt and the HMI. `ihu_app.py`: what an app's `tests/run.py` begins with. `ihu_logs.py`, `ihu_loop.py`, `ihu_trouble.py`:
  the three checks that every app must pass. `ihu_look.py`, `ihu_cover.py`: for Slint apps. `sim/README.md` explains them for people: change it with their options.
- `site/` and `tools/ihu-site.py` (MIT): the look and the maker of every app's landing page; `.github/workflows/pages.yml` puts it on GitHub Pages for an app. After a change, make the three apps' pages (`make -C ../sensus-files site KIT=$PWD`) and look at them.
- `docs/design.md`: how an app looks: colours, sizes, parts, icons, after the unit's own screens. Read it before you make or change a page.
- `ids.md`: the PackageIDs in use. `new-app.py` adds to it.
- `OpenIHU/sdk`: other people's code (x119/OpenIHU, MIT). Keep it unmodified, but for the one change it has: four `nop`s in the import stubs of `tools/ihu-genimports.py` and `tools/ihu-cxximports.py`, which `tools/ihu-cc.py` needs.

## Build and test

Linux with clang, lld, llvm, make and uv; ImageMagick for the tests of the tools.

```sh
make -C OpenIHU/sdk libs         # once per clone
python3 tools/test.py            # after a change to tools/, new-app.py or template/: a few seconds, every line PASS (usb is skipped: the packer is not here)
tools/sim-test.py                # after a change to how sim/ runs threads, or a new unicorn: 2 PASS lines, some seconds
tools/trial.py                   # after any change to host/, rust/, app.mk, template/ or sim/: 27 PASS lines, one to two minutes: an app in C, one in Rust, and `tools/rust-trial/`, which uses each part of the crate
make -C ../sensus-stopwatch test KIT=$PWD    # then each app against this kit: 9 PASS lines
make -C ../sensus-files test KIT=$PWD        # 13
make -C ../sensus-nes test KIT=$PWD          # 48
make -C ../sensus-volvamp test KIT=$PWD      # 32, the one with sound from the kit
```

`host/` is linked into every app: **a change there is not done until all these apps pass against it.** The simulator runs the real ARM program against stand-ins. A pass says nothing about
installing, starting from the launcher, or speed on a unit, and the simulator forgives a wrong Qt signature. Say "simulator only" of anything until somebody reports a run in a car, with the IHU version.
A test must not depend on how fast the computer is: wait for what is on the screen or in the log, and leave a run some seconds after the last thing it checks.

## Rules that keep a unit working

- Build for the Cortex-A9 of the IHU 3.0: it has no `sdiv`, `udiv` or `vfma`, and a program that uses them crashes there. `app.mk` sets the flags, `tools/ihu-a9-check.py` looks through the
  finished program; the tests run on both an A9 and an A15.
- Our code is Thumb code, the unit's is ARM code, and the unit's kernel may come back from a call with condition bits of other Thumb code still set: up to four instructions of ours are then skipped.
  So `tools/ihu-cc.py` compiles everything (`CC`, `CXX`, `RUST` in `app.mk`): four `nop`s after each call and at the start of each function; the SDK's import stubs have them too. `ihu-cc.py --check`
  looks through the finished program, and the tests run with `--leftover`, where the simulator always leaves such bits: a program compiled without it shows nothing. Never compile an app's file with `clang` directly.
- No background service (`ServiceProcessName`): the unit starts it at every boot, so a crash in it can restart the unit endlessly. `ihu-manifest.py` refuses one, and a second program in a package. Keep both checks.
- `host/guard.h` keeps an app that Homebrew starts with the car from failing at every boot. It runs before Qt and the HMI in `ihu_main`: put nothing in front of it.
- Logs follow the convention of aaayd's apps ([`docs/logging.md`](https://github.com/aaayd/SPAppstore/blob/main/docs/logging.md)): `\HDD3\homebrew\logs\<App>\view.log`, ten runs, the `====` line. `host/log.c`
  does it, written anew: do not copy their `applog.h`, its licence does not fit our MIT host. Other apps can read these files and send them on: nothing private in a log. `LOG_NAME` of an app never changes.
- `host/crash.c` writes `[crash]` lines when the program fails. `stopwatch.exe+1fe2` there is address `10000 + 1fe2` in `build/stopwatch.map` of the same source (the app's tag, with the kit it pins).
- Imports must exist on the unit. `ihu-check.py` runs in the build and refuses compiler helpers and relocations the unit lacks; **it cannot tell whether a name exists on a unit**: compare a new line in
  `host/qt.imports` or a new `GetProcAddressW` with a unit's export list.
- `host/qt51.h` declares Qt 5.1.0 by hand. Check any addition against the 5.1.0 source: a wrong virtual order crashes only on the unit.
- **Which unit:** `host/log.c` tells an IHU 3.0 from a 3.2 by the display driver (`\\Windows\\DDI_SGX.dll` or `DDI_RGX.dll`, as Homebrew does; a 3.1 counts as a 3.2, nobody has looked at one) and writes it as the log's second line. A call that was only read in a 3.2's firmware (car signals, the sound's owner, the driver display, the night setting) is made only where `unit_car_calls()` says yes: on a 3.2's kind, or after the user's word (`unit_allow`). Resolve such a function at run time, never in `qt.imports`. The simulator plays the others with `--unit 3.0` and `--unit none`; `ihu_logs.py` checks the line.
- Rust is one program, made with LTO: `lto = true` and `crate-type = ["staticlib"]` alone, or Cargo leaves LTO out without a word. With `+no-movt` LLVM reads a `static` of another crate as if its value were its address;
  `rustflags.py` has the flag against that, and `ihu-cc.py --rust` refuses a library in parts.
- `KIT=` brings the crate `sensus` along (`paths` of Cargo); `sensus-slint` has no `KIT=`, there move the pin. The crate's version and dependencies must stay the pinned ones for that: it has none.
- No weak symbols: clang reads an undefined weak function through address 0 on this target, and the program ends. `ihu-slots.py` finds the moments an app has instead.
- A program that fails a check is deleted by make. Keep `.DELETE_ON_ERROR:` and `ihu-a9-check.py` in `app.mk`.
- `PackageID` identifies an app for ever: `ids.md`.

## Licences

`host/`, `qml/`, `rust/`, `app.mk`, `template/`, `template-rust/`, `tools/ihu-slots.py` and `skills/sensus-kit` are MIT, because they end up in apps: every file there says so, and **no GPL code goes into them**. NES Player is GPL-2.0 and
uses them; nothing of it or of QuickNES comes back here. The simulators and the other tools are GPL-3.0. SensusDoom (GPL-2.0) and SPAppstore (noncommercial) may be read for facts, but their code cannot be copied in.
