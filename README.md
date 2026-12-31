# sensus-kit

What every tile app for the centre display of Volvo Sensus head units (IHU: Windows CE 7, ARM, Qt 5.1) needs besides its own page: the view program, the build,
a simulator, and a script that starts a new app in a repository of its own. On Linux, without Visual Studio, Volvo files or Qt headers. Unofficial, and not affiliated with Volvo.

> [!CAUTION]
> Unofficial software can permanently damage a head unit. You use this at your own risk, without any warranty. Use the apps only while parked.

**State:** the view program in `host/` has run in one car, an IHU 3.2, in Files 0.1.2-beta and Booboink 0.2.0-beta. The driver in Gamepad was reported to work in one car, without details. The other apps were tried on a PC only, and so was the crate `sensus`. Nothing here is known to have run on a 3.0 or 3.1.
Its forerunner, the host of Slint Showcase 0.1.0, ran in one car with an IHU 3.2.

## The apps that use it

| App | Repository | What it adds to the kit |
|---|---|---|
| Stopwatch | [sensus-stopwatch](https://github.com/AYastrebov/sensus-stopwatch) | a page, and 150 lines that keep the time on the disk |
| Files | [sensus-files](https://github.com/AYastrebov/sensus-files) | a page, and a Rust part on the crate `sensus` that does all that touches files |
| NES Player | [sensus-nes](https://github.com/AYastrebov/sensus-nes) | a page, an emulator on a second thread, sound, and its picture in OpenGL over the page |
| Jelly | [sensus-jelly](https://github.com/AYastrebov/sensus-jelly) | a page, and a soft body on springs, drawn in OpenGL ES |
| Booboink | [sensus-boink](https://github.com/AYastrebov/sensus-boink) | the same for two panels on a dress form; for adults |
| VolvAmp | [sensus-volvamp](https://github.com/AYastrebov/sensus-volvamp) | a music player with Winamp3 skins, in Rust on the crate `sensus`: sound, the driver display, its picture in OpenGL |
| Gamepad | [sensus-gamepad](https://github.com/AYastrebov/sensus-gamepad) | a driver for an Xbox pad, in Rust, a page that shows the pad, and two files for games |
| Quake II | [sensus-quake2](https://github.com/AYastrebov/sensus-quake2) | a whole game engine in C, with an OpenGL ES 3 context of its own, sound, touch and pad; GPL-2.0-or-later |

Each pins the kit as a git submodule in `kit/`, so a tag of an app always builds the same program. The packages for cars are in [sensus-apps](https://github.com/AYastrebov/sensus-apps), but for Gamepad, an alpha on its own releases page.
Apps in Rust with Slint, and their widgets, are in [sensus-slint](https://github.com/AYastrebov/sensus-slint).

## A new app

Linux with clang, lld, llvm, make and uv; ImageMagick for the kit's own tests; rustup only for an app with Rust.

    git clone https://github.com/AYastrebov/sensus-kit && cd sensus-kit
    make -C OpenIHU/sdk libs
    skills/sensus-kit/scripts/new-app.py "Fuel Log" --id 0xBC --author YOU --summary "What it does."
    cd ../sensus-fuel-log && make test          # 9 lines, all PASS
    make run                                    # in the simulator, by hand

That is a repository beside the kit, with a page (`qml/main.qml`), a small program part (`host/`), tests, a README and the kit pinned in `kit/`. `ids.md` lists the PackageIDs in use.
[`docs/design.md`](docs/design.md) has the design guidelines: how an app looks like the unit's own.
For a coding agent, `skills/sensus-kit` is the skill that does this and says how to go on.

## What is in it

| | |
|---|---|
| `host/` | The view program, `tile.cpp`: the Qt window, the handshake with the unit's home screen, the log, crash reports, and the guard against endless restarts. `tile.h` says what an app can add. MIT |
| `qml/` | Page parts that apps share: `Button.qml`. MIT |
| `rust/` | For apps in Rust with a QML page: the crate `sensus` (the app and its moments, talk with the page, threads, saved records, files and USB sticks, the car's music output and the driver display), and the build flags. MIT |
| `app.mk` | The build of an app: its own Makefile is two lines. MIT |
| `template/`, `template-rust/` | The app that `new-app.py` starts from, and its program in Rust for `--rust`. MIT |
| `sim/` | The simulators: the real ARM program runs against stand-ins for Qt and the unit. [`sim/README.md`](sim/README.md) explains them. `ihu_app.py` is what an app's tests begin with |
| `tools/` | The manifest, the icons, the check for the IHU 3.0's processor, `ihu-cc.py` (compiles with room for a fault of the unit's kernel), `ihu-slots.py` (MIT), and the kit's tests |
| `site/`, `tools/ihu-site.py` | The landing page of an app, made from its `app.conf` and `site/page.json`; `.github/workflows/pages.yml` serves it with GitHub Pages. MIT, fonts under the OFL |
| `skills/sensus-kit/` | The skill, with `new-app.py` and `release.py` |
| `OpenIHU/sdk` | Start-up code, headers and import libraries from [x119/OpenIHU](https://github.com/x119/OpenIHU) (MIT), unmodified but for four `nop`s in the import stubs (`tools/ihu-genimports.py`, `tools/ihu-cxximports.py`) |

## Tests

    python3 tools/test.py        # the tools: a few seconds
    tools/trial.py               # makes an app in C and one in Rust, builds and runs them: 27 PASS lines, one to two minutes

A pass says nothing about installing, starting from the launcher, or speed on a unit. After a change to the kit, run the tests of each app against it too:
`make test KIT=../sensus-kit` in the app's folder.

## Licences

What is linked or copied into an app is MIT, so an app can have any licence: `host/`, `qml/`, `rust/`, `app.mk`, `template/`, `template-rust/`, `tools/ihu-slots.py` and `skills/sensus-kit`; the files say so with
`SPDX-License-Identifier: MIT`, and the text is in `host/LICENSE`. The simulators and the other tools are under the [GPL 3.0](LICENSE). `OpenIHU/sdk` is other people's, under MIT.
