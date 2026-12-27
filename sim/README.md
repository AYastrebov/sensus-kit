# The simulators

They run apps for the Volvo Sensus head unit (IHU) on a Linux PC, without a car. No file of Volvo's is needed: what the unit would answer is written anew here.

**A pass here is no proof for a car.** Nothing here shows that a unit installs an app, starts it from its launcher, or how fast it runs there.

| | What it runs | Use it for |
|---|---|---|
| [`ihu-tile-sim.py`](#ihu-tile-simpy-an-app-as-a-tile) | the real ARM program of a tile app, with stand-ins for Qt and the unit's home screen | every app in this repository |
| [`ihu_look.py`](#ihu_lookpy-use-an-app-by-the-names-on-its-screen) | the same, but you say `tap Add` instead of coordinates | working on a Rust + Slint app |
| [`ihu-sim.py`](#ihu-simpy-the-base) | the real ARM program of a native app: Windows CE and OpenGL only | native apps made with the OpenIHU SDK; the base of the tile simulator |
| [`ihu-aa-sim.py`](#ihu-aa-simpy-android-auto) | the protocol code and the pages of [Android Auto+](https://github.com/aaayd/SensusAndroidAutoPlus), built for the PC | Android Auto+, with a make-believe phone or a real one |
| [the checks](#the-checks) | an app in many bad situations | `make test` of each app |

## Start

You need Linux with [uv](https://docs.astral.sh/uv/), which fetches the Python packages by itself, OpenGL ES 2 (`libGLESv2.so.2`) and a display. Building the apps needs
[some more](../README.md#make-your-own-app). Without a display, put `xvfb-run -a -s "-screen 0 1024x1200x24"` before a command. Only Fedora has been tried.

```sh
make -C OpenIHU/sdk libs            # once per clone
make -C apps/slint-showcase run     # builds the showcase and opens it in a window
```

The mouse is a finger. **F** gives the app the full screen, **T** the open tile, **H** hides it.

## How the ARM simulators work

```
 app.exe: the ARM program, the same file as in the package
    |  calls a function of a DLL
    v
 a stub in the emulated memory, one for each imported function
    |  stops the emulated processor
    v
 a Python function of the same name
    |-- files, time, memory, threads      answered in Python
    |-- OpenGL ES                         passed on to the PC's own driver
    '-- Qt, home screen, network, car     stand-ins that also check how they are called
```

1. **Loading.** The simulator reads the `.exe` as Windows CE would: it refuses a wrong processor type or start address, and puts the parts at their places in 64 MB of memory.
2. **The processor.** [Unicorn](https://www.unicorn-engine.org) emulates a Cortex-A9 (IHU 3.0) or a Cortex-A15 (IHU 3.2), as `--cpu` says. The A9 is the stricter one: it has no `sdiv`, `udiv` or `vfma`.
3. **System calls.** Each imported function gets a small stub. When the program calls one, the Python method of the same name does the work, on the same memory.
   A function that nobody has written is named at the start, and stops the run when it is called.
4. **Graphics.** OpenGL calls go to the PC's driver, so the picture is drawn for real, in a window of 768x1024 pixels.
5. **Files.** `\HDD3`, `\SD2`, `\UH1` (the USB stick) and so on are folders under `sim/root`, or where `--root` says.

`--trace` prints every call.

## ihu-tile-sim.py: an app as a tile

An app on the unit's home screen is a Qt program that talks to the unit's own user interface, the HMI. This simulator adds both to `ihu-sim.py`.

- **Qt.** Stand-ins for the Qt 5.1 functions that the host uses. They look for what would fail on a unit: a wrong place in a table of virtual functions, a connection to a slot that does not exist,
  OpenGL settings that are not put back.
- **The HMI.** It opens the tile, gives the full screen and hides the app, and expects an answer each time. In the open tile the top 179 pixels belong to the unit: touches there do not reach the app.
- **Threads.** A second thread is a second processor on the same memory. The two take turns of a few milliseconds.
- **The unit's troubles.** Options play a blocked network, a full disk, no memory, a crash, a position, or a car that drives.

**QML is not loaded.** An app in QML, such as the Stopwatch, shows an empty window here; `--signal` plays what its page would tell the program. Its tests show the pages in the PC's Qt 6 instead, which is newer than the unit's 5.1.
The two can be joined: with `--live NAME` each line of the standard input is a text, in JSON, that arrives as the page's signal NAME, and what the program tells the page is printed as `main.qml gets ...`. `apps/files/tests/run.py` does so.

```sh
make -C apps/slint-showcase         # builds the program
E=apps/slint-showcase/build/pkg/showcase.exe

sim/ihu-tile-sim.py $E                                                     # a window
sim/ihu-tile-sim.py $E --state 0.3,3 --state 2,4 --shot 4,full.png --exit-after 5   # tile, full screen, a picture
sim/ihu-tile-sim.py $E --net blocked --cpu a15                             # the unit lets nothing out
```

Times are in seconds after the start. States: 2 hidden, 3 open tile, 4 full screen. With `--state` the tile does not open by itself. For another app give its ID too, as `--id 0xB6`. The main options, `--help` has all of them:

| Option | What it plays |
|---|---|
| `--tap T,X,Y`, `--drag`, `--hold` | a finger |
| `--state T,2\|3\|4` | the HMI hides the app, opens the tile, gives the full screen |
| `--net unit\|blocked\|offline\|wrong\|silent\|slow\|cut` ... | the internet connection |
| `--fail memory\|disk\|full\|thread\|paint` ... | something of the unit fails |
| `--crash T,read\|jump\|thread` ... | an error in the program |
| `--gps LAT,LON`, `--car drives\|sets-off\|night\|radio` ... | the position and the car: it drives, sets off later, it is night, the radio takes the sound back |
| `--uptime SECONDS`, `--date YYYY-MM-DD` | how long the unit has been on, and its date |
| `--close-at T`, `--exit-after T` | the app ends in good order, or as in a crash |

The exit code is 1 if the simulator printed a `PROBLEM`.

## ihu_look.py: use an app by the names on its screen

```sh
sim/ihu_look.py apps/slint-showcase full 'tap Motion' look
```

It builds the app, does the steps one after the other, then prints the screen as text, saves a picture, and lists mistakes: text that is cut, too small or hard to read, buttons that are too small for a finger or have no name, and things that overlap.
`--help` has all steps, such as `type`, `scroll`, `slide` and `expect`.

**How it knows the names:** the app tells them. `src/shell.rs`, which all Rust apps here share, lists what is on the screen when the simulator asks. So it works only with apps that were made from this repository's kit.

## ihu-sim.py: the base

Runs a native program without Qt, in a window of its own. The apps in this repository are all tiles and do not start in it; it is the part that loads, emulates and draws for the tile simulator. It has no HMI and no second thread.

```sh
sim/ihu-sim.py app.exe --cpu a9 --tap 1,200,480 --shot 2,out.png --exit-after 3
```

## ihu-aa-sim.py: Android Auto

![The make-believe phone in full screen and in the small view, and a page of the app](../images/aa-sim.png)

Runs [Android Auto+](https://github.com/aaayd/SensusAndroidAutoPlus), an app by aaayd, from a clone of its source. It has been tried with the versions 1.2.0 to 1.6.0-beta. It needs `clang`, for sound `pw-cat` (PipeWire), and for a phone on a cable `adb`.

```sh
git clone -b beta https://github.com/aaayd/SensusAndroidAutoPlus reference/SensusAndroidAutoPlus
sim/ihu-aa-sim.py                      # a make-believe phone, which shows where it is touched
sim/ihu-aa-sim.py --phone              # your phone, on a USB cable
sim/ihu-aa-sim.py --phone 192.168.1.7  # your phone, over Wi-Fi
sim/ihu-aa-sim.py --map always         # with the map for the driver display, in a second window
```

**This one emulates no ARM processor.** It builds the app's protocol code for the PC and does the rest itself:

| Part | Here |
|---|---|
| Protocol and encryption (`core/`) | the app's own code, built for the PC |
| Menu pages (`qml/`) | the app's own, in the PC's Qt 6 |
| Video | decoded by FFmpeg on the PC |
| Connection, sound, microphone, car, driver display (`src/`) | **imitated**: a mistake in the app's `src/` does not show here |

**With a real phone:** in Android Auto's settings tap *Version* until it offers the developer mode, then choose *Start head unit server* in the menu. For a cable, allow USB debugging too.
While the server runs, others in the same Wi-Fi can reach it, so stop it afterwards. The phone hears silence unless you add `--mic`.

| Key | | Key | |
|---|---|---|---|
| F, T | full screen, tile | V | hold the voice button |
| N, D | night, driving | Space, ← → | play or pause, song before and after |
| R | the radio takes the sound, or gives it back | B | back |
| S | save a picture of the window | Q | quit |

`--test DIR` goes through all of it without a window and must end in `all passed`.

## The checks

The tests of the apps use these. The first three also run alone, with a built package and an empty folder for the results; they print what is wrong, or nothing.

| | Question |
|---|---|
| `ihu_loop.py` | Does the app stay out of the way after several starts that failed, so that it cannot restart the unit again and again? |
| `ihu_trouble.py` | Does it go on, or end with a reason in its log, when memory, disk or drawing fails? |
| `ihu_logs.py` | Does it keep its logs as the homebrew apps agreed to? |
| `ihu_cover.py apps/slint-showcase` | Which lines does no test run? Takes about 7 minutes |

```sh
sim/ihu_loop.py apps/slint-showcase/build/pkg /tmp/loop
```

An app can also bring a simulator of its own, built on the tile simulator: DIM Test did (tag `dim-test-0.1.0-beta`, `apps/dim-test/tests/dim_sim.py`), with a driver display.

## What they cannot show

- **Installing, the manifest and the launcher.** Only a unit reads them. The build checks a part of the rules.
- **Whether a function exists on a unit.** The stand-ins answer by name.
- **Speed.** The PC has another processor and another graphics chip.
- **Our own misreadings.** The stand-ins behave as we understood the unit. Where that is wrong, they are wrong in the same way.

A rare `access violation` in a second thread can be the emulator's own fault. Run the test again before you look for a mistake in the app.

The simulators are under the [GPL 3.0](../LICENSE).
