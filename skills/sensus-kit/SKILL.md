---
name: sensus-kit
description: Start a new tile app for the Volvo Sensus head unit (IHU, Windows CE 7, Qt 5.1) in a repository of its own, with QML and C or Rust on the shared kit; change such an app, test it in the simulator, or prepare a release. Use for "new Sensus app", for work in a sensus-* app repository that has kit/, and for versions, tags and the beta and stable channels of these apps.
---

# Apps on sensus-kit

An app is a repository of its own (`sensus-<name>`) with the kit pinned as the submodule `kit/`. The kit has the view program, the build, and the simulator; the app has its page and what only it needs.
Read `kit/AGENTS.md` (or `AGENTS.md` here) for the rules that keep a unit working before you change a program part.

## A new app

1. Pick a free PackageID from `0x50` to `0xFF`: `ids.md` in the kit lists those in use. Ask the person for the name, and for the ID if they have a wish. The ID can never change later.
2. In the kit: `skills/sensus-kit/scripts/new-app.py "Fuel Log" --id 0xBC --author NAME --summary "What it does."` (`--owner` if the GitHub account is not the author; `--rust` for a program in Rust instead of C).
   It makes `../sensus-fuel-log`: page, program part, icons, tests, README, CHANGELOG, AGENTS.md, CI, and the kit pinned at the commit it is at now. It commits nothing and creates nothing on GitHub.
3. `cd ../sensus-fuel-log && make test`: 9 lines, all PASS. Then change the app.
4. Commit there, and commit `ids.md` in the kit. **Creating the GitHub repository and pushing are for the person to ask for.**

## What goes where in an app

| To do this | Change |
|---|---|
| What is on the screen | `qml/main.qml`: `import QtQuick 2.0`, ES5 only, no QtQuick.Controls. The window covers the whole screen: draw only inside `placeX`, `placeY`, `placeWidth`, `placeHeight`, and the title in the `banner` above it |
| How it looks | `kit/docs/design.md` first: colours, sizes, parts, icons and a list to check. A new app begins with that look; take `Bar.qml`, `Tick.qml` and `Panel.qml` from `sensus-files` when it needs them |
| The page tells the program something | a signal on the root of `main.qml`, a line in `host/page.def` (`saved(int,QString)  note_save`), and the C function in `host/` |
| The program tells the page something | `tile_set("name", 5)` or `tile_set_text`, for a property of the root |
| Keep something over a restart | a file in `data\` under `tile_base()`, written at once: the unit ends apps without a word. `template/host/count.c` is the pattern |
| Do something every 20 ms, at the start, when the app leaves the screen | a function `on_beat`, `on_start`, `on_shown` in `host/`: `kit/host/tile.h` lists them. No registration: the build finds them |
| Work that may take long (a stick, the network) | a second thread, `host_thread`; talk to the page only from Qt's thread, in `on_beat` |
| The name, the version, the IHU versions listed | `app.conf` |
| The icons | a white line drawing (`kit/docs/design.md`): `icons/src/icon.svg`, then `icons/draw.py`, whose first lines say how to run it. It draws the page's signs, plates and rows too |

An app that only needs a page has no `host/` at all.

### The program in Rust

Choose it for more than a few lines of logic: `new-app.py ... --rust` (step 2 above) makes the same app with its program in `src/lib.rs`, on the kit's crate `sensus`. The comments in `kit/rust/*.rs` are its reference;
`kit/tools/rust-trial/src/lib.rs` uses each part once, and `sensus-files` is a whole app on it. An app with Slint is another matter: `sensus-slint`.

- `sensus::app! { MyApp, "tag", count_keep(n) => counted }` names the app, the tag of its log lines, and the functions of `host/page.def` with the method for each. The methods are called on the next beat, not inside the page's own work.
- `page::set`, `set_text` for the page; `unit::later` and `load` for what must survive a restart; `unit::background` for what may take long, and `MyApp::with(|a| ...)` in its news.
- `disk` for files and USB sticks, `Lock` for what two threads share. The crate's feature `pool` in Cargo.toml: faster memory for an app with tens of thousands of small pieces.
- `sound::Output` for music, on a thread of its own: `open`, `put`, `whose`, `idle`, and `show` for the song on the driver display. The car gives its output to one app at a time, so handle `Open::Taken` and a `put` that says no.
  Such an app has `Category = 1` in app.conf. `kit/host/car.h` has the same for C. No car has confirmed either yet; VolvAmp's `src/player.rs` is the example.
- `ask::once("asking-NAME", || ...)` around a call into the unit's libraries that nobody has tried: if it ends the app, it is not made again in that version.
- The log says where a panic was, not its message, which may hold something of the user's.

## Testing

`make test` builds, runs the real ARM program in the simulator and the page in the PC's Qt 6. `tests/run.py` uses `kit/sim/ihu_app.py`: `app.unit()` for a run of the program, `app.page()` for the page,
`app.usual()` for what every app must pass. A new behaviour gets a test that fails without it. `make run` opens the simulator for a look by hand.
**A pass says nothing about a car.** Write "simulator only" in README and CHANGELOG until somebody reports a run in a car, with the IHU version.

## Changing the kit

Never inside an app's `kit/`. Change it in its own clone, run `tools/test.py` and `tools/trial.py` there, then every app against it (`make test KIT=../sensus-kit`), commit and push the kit, and
move each app's pin: `git -C kit fetch && git -C kit checkout <commit> && git add kit`. An app gets a kit fix only with a new version of the app.

## Versions, channels and a release

- `VersionName` is `0.2.0-beta` while no car has run that version, and `0.2.0` as a new release after a good report. `Version` is a whole number that goes up every time: units compare only that.
- The tag is `v<VersionName>` in the app's repository. Pushing it makes GitHub build and test that commit and create the release with the package (`.github/workflows/release.yml`); a beta is a pre-release. The store gets that package, so that what cars install is what GitHub built from the tag. A tag that has a published package is never moved.
- The store repository (`sensus-apps`) has the channels: branch `beta` for versions no car has confirmed, `main` for the others. **A push to its `main` reaches cars.**
- `kit/skills/sensus-kit/scripts/release.py`, run in the app's repository, checks all of this, runs the tests, builds the package and prints what is left. It pushes nothing. Ask the person before a tag
  is pushed, a release is created, or a package goes to the store.
