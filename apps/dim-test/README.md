# DIM Test

Can an ordinary app draw on the 12.3-inch driver display of an IHU 3.2? This one tries: a moving pattern, for ten seconds, after you press **Start**.

> [!CAUTION]
> **No car has run this yet**; it has only been tried in the PC simulator. Use it only while parked, at your own risk, with a way to restore the unit at hand.
> The navigation's map goes away from the driver display while it runs, and may stay away, or a picture may freeze there, until the unit restarts.

It is for the 12.3-inch driver display. If the unit does not have the display layer it expects, it stops before it draws.

## Use

1. Park. In the car's settings, under My Car, Displays, choose the navigation for the driver display.
2. Put a USB stick in, open the app, press **Start** and look at the driver display: a white frame, red top left, green top right, blue bottom left, yellow bottom right, and an orange bar
   going back and forth.
3. **Stop**, or closing the tile, ends it early. If anything odd stays on the display, restart the unit.

Then please [say what you saw](https://github.com/AYastrebov/sensus-apps/issues), with your IHU version and `DimTest.log` from the stick. "Nothing" is a useful answer too.

The logs of the last ten runs are also on the unit, in `\HDD3\homebrew\logs\DimTest`, [where homebrew apps keep them](https://github.com/aaayd/SPAppstore/blob/main/docs/logging.md): other apps can read them there, and
RemoteLogger sends them to your server if you have set it up. If the app fails, the log says where. Nothing private is in it.

## What the log says

| Log | Meaning |
|---|---|
| `N frames ..., M of them seen on display`, M about N | every frame reached the display layer |
| M about 0 | none did: the way we read is wrong |
| M clearly below N | something else, probably the navigation, draws there as well |
| M about N, but nothing to see | the layer works, but the display does not show it: look at the car's setting |
| `before` / `after: the picture changed n times` | how often the navigation draws by itself |
| `not the surface this test is for` | another unit than the one we know; nothing was touched |

## How it works

Read in the code of a 3.2, not confirmed in a car. The unit's navigation draws its map for the driver display into a layer of 640x480, "surface 1" of `GraphicsLib.dll`, and we found no check of which program
uses it. The app asks `NGFX_GetSurfaceInfo(0, 1, ...)` for its two buffers, makes an EGL window surface from them, as Qt's own plugin does with surface 3, calls `NGFX_Show(1)`, draws and swaps.
At the end it wipes both buffers. It never calls `NGFX_Hide`, because the navigation shares that switch. It does nothing at all before **Start**, and sends nothing anywhere.

`make` builds, `make -j5 test` must give 24 PASS lines, `make dist` packs. `tests/dim_sim.py` plays the driver display as we read it, so a pass cannot show that we read it right. MIT, with [other people's parts](THIRD-PARTY.md).
