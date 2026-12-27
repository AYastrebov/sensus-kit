# Files

A file manager for Volvo Sensus head units (IHU). **Beta: it has run in a PC simulator only, not in a car.**

> [!CAUTION]
> Unofficial software can permanently damage a head unit. You use this at your own risk, and only while parked.

| Places | A USB stick | Copy, move, delete |
|---|---|---|
| ![Places](https://github.com/AYastrebov/sensus-slint/raw/main/images/files-places.png) | ![A USB stick](https://github.com/AYastrebov/sensus-slint/raw/main/images/files-stick.png) | ![Chosen files](https://github.com/AYastrebov/sensus-slint/raw/main/images/files-chosen.png) |

| A picture | Copying | Open tile |
|---|---|---|
| ![A picture](https://github.com/AYastrebov/sensus-slint/raw/main/images/files-picture.png) | ![Copying](https://github.com/AYastrebov/sensus-slint/raw/main/images/files-copy.png) | ![Open tile](https://github.com/AYastrebov/sensus-slint/raw/main/images/files-tile.png) |

All from the PC simulator, with made-up files.

- Shows USB sticks and the folders of the unit, with sizes, dates and free space.
- Shows pictures (JPEG and PNG) and the first 64 KB of texts. GIF and BMP are left out: the unit's old Qt reads them with code that has known faults.
- Copies from anywhere to a USB stick or to **My files**, a folder of its own on the unit's hard disk.
- Moves, deletes and makes folders **only on USB sticks and in My files**. Everything else is view only: `src/files.rs` refuses it, whatever the page asks.

## How to use it

1. Tap a place, then folders and files, to open them.
2. Tap the circles in front of the files and folders you want, then **Copy**, **Move** or **Delete**.
3. For a copy or move, open the USB stick or **My files**, go to the folder, and tap **Copy here** or **Move here**.

The unit's internal storage to USB: from any folder. USB to internal storage: into **My files** only.

## Good to know

If you stop a copy, the file or folder it was at is taken back; those before it stay.

Nothing is overwritten: a second `Trip.txt` becomes `Trip (2).txt`. A copy is called `NAME.ihupart` until it is whole, so if the unit goes off in the middle, such a file is left: delete it. A move to another volume takes the original away only when
the copy has its full size. On the hard disk 200 MB are always left free for the unit.

There is no renaming, no search, and no turning of photos by what the camera noted: there is a button for that. Pictures over 64 megapixels (12 for PNG and progressive JPEG) are not shown, since the unit's memory is small.
**My files** is `data\files` in the app's folder: updates keep it, but removing the app may delete it.

`qml/` is the page, `src/` the Rust side that does all with the disk in a second thread, `host/host.cpp` the program between them and the unit. The comment at the top of `src/lib.rs` has what they say to each other. Some files are shared with
`../slint-showcase`. The log, in `\HDD3\homebrew\logs\Files` and on a USB stick as `Files.log`, has numbers only, never the name of a file.

## Install

With [Homebrew](https://github.com/aaayd/SPAppstore) on the unit: **Repositories**, **Add repository**, type `AYastrebov/sensus-apps`, **Add**, then the **Branch** button under it and `beta`. Then **Apps**, **Files**, **Install**. It is listed for the IHU 3.2.
Read [what to know first](https://github.com/AYastrebov/sensus-apps#readme). For a first try use a stick whose files you have elsewhere too.

## Building

On Linux, with clang, lld, llvm, make, rustup, Python 3 and uv:

```sh
make -C ../../OpenIHU/sdk libs     # once
make                               # build/pkg, the package
make test                          # 12 PASS lines, about a minute; ONLY="page logic" for some
make dist                          # the package as a zip
```

The test `page` taps through `qml/main.qml` in the PC's Qt with the real ARM program behind it; its pictures are in `build/test`.
`make shots` makes the pictures above. Icons: `icons/src`, then `icons/draw.py`.

## Licence

[MIT](LICENSE), with [other people's parts](THIRD-PARTY.md).
