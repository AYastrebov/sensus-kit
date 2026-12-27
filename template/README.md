# @NAME@ for the Sensus

@SUMMARY@ For the Volvo Sensus head unit (IHU, Windows Embedded Compact 7 with Qt 5.1).

**@VERSION@, simulator only.** Nobody has tried it in a car yet.

> [!CAUTION]
> Unofficial software can damage the head unit; you use this at your own risk. Do not use it while driving.

## Installing

With [Homebrew](https://github.com/aaayd/SPAppstore) on the unit: **Repositories**, add `@OWNER@/sensus-apps`, switch its **Branch** to `beta`, then install **@NAME@** from **Apps**, parked.

## Building

Linux with clang, lld, llvm, make and uv; ImageMagick for the icons.

    git clone --recursive https://github.com/@OWNER@/@REPO@
    make test          builds, then runs it in the simulator: every line must say PASS
    make run           by hand in the simulator
    make dist          dist/: the package as a zip

The build, the view program and the simulator are [sensus-kit](https://github.com/@OWNER@/sensus-kit), pinned in `kit/`.

## Licences

This app: MIT, `LICENSE`. Other people's parts: `THIRD-PARTY.md`.
