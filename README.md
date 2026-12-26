# sensus-slint

Make apps for the centre display of Volvo Sensus head units (IHU: Windows CE 7, ARM, Qt 5.1), in **Rust with [Slint](https://slint.dev)**, on Linux, without Visual Studio.
It is made so that a coding agent can build a good app with it, and works as well for people. Unofficial, and not affiliated with Volvo or SixtyFPS.

> [!CAUTION]
> Unofficial software can permanently damage a head unit. You use this at your own risk, without any warranty. Use the apps only while parked.

**Only want to use the apps?** See [Install the apps](#install-the-apps). A short tour is on [the website](https://ayastrebov.github.io/sensus-slint/).

| Open tile | Controls | Gauges | Themes |
|---|---|---|---|
| ![Open tile](images/showcase-tile.png) | ![Controls](images/showcase-controls.png) | ![Gauges](images/showcase-gauges.png) | ![Theme](images/showcase-theme-night.png) |

The Slint Showcase in the PC simulator. [More screenshots](#screenshots)

**State:** beta. Showcase 0.1.0 ran in one car, with an IHU 3.2. Everything later has run in the simulator only, as far as we know.

## Install the apps

The finished apps are in **[AYastrebov/sensus-apps](https://github.com/AYastrebov/sensus-apps)**, a repository for **[Homebrew](https://github.com/aaayd/SPAppstore)**, aaayd's app installer that runs on the head unit.

**The apps are listed for the IHU 3.2 only.** With an IHU 3.1, do not install Homebrew for them: nobody has reported it working there, and owners report endless restarts with 1.1.3 or older.
On an IHU 3.0, one owner reports that a newer version works; **never install 1.1.3 or older** there either.

1. Install Homebrew on the unit, as [its README](https://github.com/aaayd/SPAppstore#install) says. Read its warnings first.
2. In Homebrew: **Repositories**, **Add repository**, type `AYastrebov/sensus-apps`, **Add**.
3. **Apps**, choose **Slint Showcase** or **Stopwatch**, **Install**. **Files**, **NES Player** and **DIM Test** are on the repository's `beta` branch only: the **Branch** button under it.

What has been tried in a car, and what to do if a unit keeps restarting, is in the [README of sensus-apps](https://github.com/AYastrebov/sensus-apps#readme).

## What you get

| | |
|---|---|
| `apps/slint-showcase` | **Slint Showcase**: every component, animations, themes, and tests of the internet connection, the position and the car's settings. New apps take their shared parts from here |
| `apps/slint-showcase/ui/kit` | the component kit: cards, buttons, fields with an on-screen keyboard and number pad, dials, lists, tabs, themes |
| `apps/slint-showcase/host` | the program that shows Slint's picture as a tile of the unit, in its own Qt. MIT, for any app |
| `apps/stopwatch-tile` | **Stopwatch**: a small app in plain QML on the same host, without Rust. MIT |
| `apps/dim-test` | **[DIM Test](apps/dim-test/README.md)**: tries to draw on the 12.3-inch driver display. Not yet tried in a car. QML and C++ on the same host. MIT |
| `apps/files` | **[Files](apps/files/README.md)**: a file manager for USB sticks and the unit's folders. Not yet tried in a car. QML with a Rust side on the same host. MIT |
| `apps/nes`, `third_party/quicknes` | **[NES Player](apps/nes/README.md)**: plays `.nes` files from a USB stick, or copied to the unit, with the emulator QuickNES. Not yet tried in a car. QML and C on the same host. GPL 2.0 |
| `skills/sensus-slint` | the skill for coding agents, with [`KIT.md`](skills/sensus-slint/KIT.md) (each component with a working example), [`SLINT.md`](skills/sensus-slint/SLINT.md) (what Slint does differently here), and the script that starts an app |
| `sim/` | **[the simulators](sim/README.md)**, with how they work. They run the real ARM program, use it by the names on its screen, print a screen as text, find mistakes in it, and play a unit that fails. `ihu-aa-sim.py` there runs aaayd's [Android Auto+](https://github.com/aaayd/SensusAndroidAutoPlus) from a clone of it |
| `tools/` | makes the manifest, and checks a program for the older processor of the IHU 3.0 |
| `OpenIHU/sdk`, `third_party/bearssl` | the parts of the [OpenIHU SDK](https://github.com/x119/OpenIHU) and [BearSSL](https://www.bearssl.org) that the apps use. Both MIT, unmodified |

## Screenshots

**Slint Showcase**, 0.1.10-beta. Each page is made of the component kit.

| | | |
|---|---|---|
| ![Open tile](images/showcase-tile.png) | ![Controls page](images/showcase-controls.png) | ![Motion page](images/showcase-motion.png) |
| The open tile on the home screen | **Controls:** buttons, sliders, switches, choices | **Motion:** easing curves and other animations |
| ![On-screen keyboard](images/showcase-keyboard.png) | ![Number pad](images/showcase-numbers.png) | ![Work on a second thread](images/showcase-thread.png) |
| **Keyboard:** appears with a text field, has accented letters; the note is kept | **Number pad** for number fields | **Second thread:** slow work while the screen goes on moving |
| ![Gauges page](images/showcase-gauges.png) | ![Lists page](images/showcase-lists.png) | ![About page](images/showcase-about.png) |
| **Gauges:** a dial and bars, with made-up values | **Lists:** scroll, choose, add, remove | **About:** how fast the unit draws |
| ![Night theme in blue](images/showcase-theme-night.png) | ![Light theme in orange](images/showcase-theme-light.png) | ![Teal theme with square corners](images/showcase-theme-square.png) |
| **Theme:** night, in blue | **Theme:** light, in orange | **Theme:** teal, with square corners |
| ![Car page](images/showcase-car.png) | ![Position](images/showcase-position.png) | ![The unit's settings](images/showcase-unit.png) |
| **Car:** an internet test | **Car:** the position, here of the Brandenburg Gate | **Car:** driving, and the unit's settings |
| ![Blocked connection](images/showcase-blocked.png) | | |
| **Car:** what it says when the unit lets nothing out | | |

**Stopwatch**, 0.1.6-beta, in plain QML.

| ![Open tile](images/stopwatch-tile.png) | ![Full screen](images/stopwatch-full.png) |
|---|---|
| The open tile, running | Full screen, with all laps |

**[Files](apps/files/README.md)**, 0.1.0-beta, in QML with a Rust side.

| | | |
|---|---|---|
| ![Places](images/files-places.png) | ![A USB stick](images/files-stick.png) | ![Chosen files](images/files-chosen.png) |
| **Places:** USB sticks and the unit's folders | **A USB stick** with folders and files | **Chosen** files, to copy, move or delete |
| ![A picture](images/files-picture.png) | ![Copying](images/files-copy.png) | ![Open tile](images/files-tile.png) |
| **A picture** from the stick | **Copying** to the unit | The open tile |

**[NES Player](apps/nes/README.md)**, 0.1.1-beta, in QML and C. It has no games in it; the one shown is [Thwaite](https://github.com/pinobatch/thwaite-nes) by Damian Yerrick (GPL 3.0 or later).

| ![The games](images/nes-list.png) | ![A game](images/nes-game.png) | ![Pause](images/nes-pause.png) |
|---|---|---|
| The games on the unit and on a stick | A game, with its pad | Pause |

All from the PC simulator; the speed on the About page is the PC's.

## Make your own app

You need Linux with clang, lld, llvm, make, rustup and [uv](https://docs.astral.sh/uv/), and ImageMagick for the icons.
The tests use Python 3.13: `uv python install 3.13`, if your uv does not load it by itself, as Fedora's.
The simulator needs OpenGL ES 2 (`libGLESv2.so.2`) and a display. On a computer without one put `xvfb-run -a -s "-screen 0 1024x1200x24"` before a command.

```sh
git clone https://github.com/AYastrebov/sensus-slint && cd sensus-slint
make -C OpenIHU/sdk libs
skills/sensus-slint/scripts/new-app.py "Fuel Log" --id 0xB7 --author "Your name"
make -C apps/fuel-log test                  # in the simulator
sim/ihu_look.py apps/fuel-log full look     # the screen as text and picture, with the mistakes in it
```

That is a counter with an open tile, a full screen, a text field with the keyboard, saved values, icons, a way to do slow work on a second thread, and tests, also of failing starts, no memory and a
full disk. Internet access is not in it; [the skill](skills/sensus-slint/SKILL.md) says how to add it from the showcase.

Choose an ID from `0x50` to `0xFF` that no other app in the store has. To let an agent build the app, have it read `skills/sensus-slint/SKILL.md`, or link that folder into your agent's skills.

To try the showcase: `make -C apps/slint-showcase run`, then F for full screen, T for the tile, and the mouse for your finger.

## Publish it

People install apps with [Homebrew](https://github.com/aaayd/SPAppstore), from any public GitHub repository that has an app list.

1. `make -C apps/fuel-log dist` makes the package and, for the GPL, a zip of its source.
2. Make a repository for your packages, as the [sample repository](https://github.com/aaayd/SPAppstore-SampleRepo) shows. [sensus-apps](https://github.com/AYastrebov/sensus-apps) is an example.
3. People add it in Homebrew by its name, `you/your-repository`. To be in the list that Homebrew starts with, make a pull request to [SPAppstore-Repo](https://github.com/aaayd/SPAppstore-Repo#add-your-app).

## Licences

The showcase, its component kit and apps made from them are under the [GPL 3.0](LICENSE), because they use Slint under it. The host, `src/unit.rs`, the Stopwatch, Files and DIM Test are MIT: files say so with
`SPDX-License-Identifier: MIT`. Everything of ours without such a mark, also the simulator and the tools, is under the GPL. For an app without the GPL, start from the Stopwatch. NES Player is under the [GPL 2.0](apps/nes/LICENSE), because of its emulator, which must not get into a program with Slint. Other people's parts: [showcase](apps/slint-showcase/THIRD-PARTY.md), [Stopwatch](apps/stopwatch-tile/THIRD-PARTY.md), [Files](apps/files/THIRD-PARTY.md), [NES Player](apps/nes/THIRD-PARTY.md), [DIM Test](apps/dim-test/THIRD-PARTY.md).
