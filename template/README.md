# @NAME@ for the Sensus

@SUMMARY@ For the Volvo Sensus head unit (IHU, Windows Embedded Compact 7 with Qt 5.1).

**@VERSION@, simulator only.** Nobody has tried it in a car yet.

> [!CAUTION]
> Unofficial software can damage the head unit; you use this at your own risk. Do not use it while driving.

## Install

With [Homebrew](https://github.com/aaayd/SPAppstore) on the unit: **Repositories**, **Add repository**, type `@OWNER@/sensus-apps`, **Add**, then the **Branch** button under it and `beta`. Then **Apps**, **@NAME@**, **Install**, while parked.
The package of each version is also on the [releases](../../releases) page, as the zip that Homebrew takes. [What changed in each version](CHANGELOG.md).

## Building

Linux with clang, lld, llvm, make and uv; ImageMagick for the icons@RUSTUP@.

    git clone --recursive https://github.com/@OWNER@/@REPO@
    make test          builds, then runs it in the simulator: every line must say PASS
    make run           by hand in the simulator
    make dist          dist/: the package as a zip

The build, the view program and the simulator are [sensus-kit](https://github.com/@OWNER@/sensus-kit), pinned in `kit/`.

## Licences

This app: MIT, `LICENSE`. Other people's parts: `THIRD-PARTY.md`.
