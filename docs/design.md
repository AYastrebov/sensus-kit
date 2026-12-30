# Design guidelines

An app should look as if it came with the unit. Follow this for every new app and every new page; leave it only for a reason you can name (a game's own picture, a Winamp skin).

The colours and sizes marked *unit* were measured on 2026-12-30 on the unit's own radio, settings and app screens, running in an emulator on a PC. The rest are our choices to go with them. **No car has shown this look yet**: a report about
brightness, reflections or touch goes before anything written here.

**A new app begins with this look**: the kit's `template/` has the banner, the ground, `qml/Button.qml` and `icons/draw.py`, which draws icons and surfaces. Copy the other parts from [`sensus-files`](https://github.com/AYastrebov/sensus-files)
when you need them: `Bar.qml` (how far a list is scrolled), `Tick.qml`, `Panel.qml` (a question or a progress). The kit's own `qml/Button.qml` is the older flat one, kept for the apps that use it.

## Principles

1. **Black, quiet, and the content bright.** Surfaces are near black; white is for what one reads and touches.
2. **Colour means something.** Blue: chosen, running, a heading. Red: cannot be undone. No other colour for decoration, and no brand colour.
3. **Large and few.** One look must be enough. Fewer, larger things beat a full page; the rest goes to full screen.
4. **Nothing of Volvo's in the package.** Draw everything yourself. No icon, picture or font from the unit, also not in the pictures of a README.
5. **Say the state in words or shape too**, never by colour alone: "Running", a lit bar, a tick.

## Colours

| Use | Colour | |
|---|---|---|
| Page | `#000000` and `#0a0a0a`, line by line | *unit* |
| Row of a list | `#0f0f0f` and `#181818`, first line `#1e1e1e`, last `#000000` | *unit* |
| Row, pressed | `#2c2c2c` and `#343434` | |
| Row, chosen | fades from near black down to `#2a3a46` | *unit*, about |
| Button | edge `#484848` above, then `#303030` fading to near black | *unit* |
| Button, pressed | the same, 34 of 255 lighter | |
| Edge above a tile or a foot | `#3d3d3d` | *unit* |
| Panel | `#2c2c2c` to `#141414`, border `#484848`, over the page under `#d0000000` | |
| Text | `#ffffff` | *unit* |
| Second line, hint | `#959595`; on a chosen row `#c8c8c8`, for the grey is too weak there (3.9 to 1) | *unit*; ours |
| Heading, a word on state | `#739fbf` | *unit* |
| Something large that runs, a button of a game held | `#8ab8da` | |
| Cannot be undone | bar `#e04848`, text `#ff9a92` | |
| Scroll bar | `#959595` on `#1d1d1d` | *unit* |

Text needs a contrast of 4.5 to 1 against its ground. All the pairs above have it, but `#e04848` does not on a button: it is for the bar only.

## Fine lines

What makes a surface look like the unit's: **every second line of dots is a little lighter**, under a light edge that fades downwards.

- Draw each surface as a picture 4 dots wide and exactly as high as what it is for. Stretch only the width. A height that has no picture needs one: a stretched one blurs the lines.
- `smooth: false` on these pictures, and whole numbers for `y` (`Math.round` when something is centred), or the lines swim.
- The page's ground is a picture of 4x4 dots with `fillMode: Image.Tile`. Leave it out under a picture that covers it, such as a game's.
- No round corners, shadows, glass or glow. Circles are for ticks, knobs and a game's buttons only.

## Letters

- **Set no `font.family`.** The unit's Qt then uses the unit's own light font. The PC shows another, somewhat wider or narrower: leave room, and look in the emulator or a car before a text is said to fit.
- No bold. Size and brightness make the order.
- `textFormat: Text.PlainText` and an `elide` for every text that comes from a file, a name or a network.

| Text | Size |
|---|---|
| The app's name in the open tile | 36 |
| Title of a page, a question | 32 to 36 |
| Row, button | 28 to 30 |
| Large button (110 high) | 40 |
| Body, hint, message | 24 to 28 |
| Second line of a row, of a title | 20 to 24, nothing smaller |
| The one number the app is about | 110 to 150 |

Digits that change need a cell each, or they jump: `clock` in the Stopwatch's `main.qml`.

## Layout

The host gives the place (`placeX` ... `placeHeight`, `banner`, `full`); lay out by it, never by fixed screen numbers.

| | Open tile | Full screen |
|---|---|---|
| Room | 748x397, below a banner of 179 | 748x856 |
| For | the one thing the app is opened for | lists, settings, everything else |

- **Banner:** gradient `#1b1b1b` to `#0a0a0a` with the lines over it and the edge above; logo 84x84 at x 32, the name 26 beside it, both centred in the height. No buttons: the unit takes the touches there.
- **Head** 88 high: back at the left, title and second line, then up to three buttons at the right. **Foot** 92 high, only while something is chosen, with an edge above.
- Text begins 24 to 32 from the edge. 10 between buttons in a row, 20 or more where a wrong tap would hurt.
- The way to full screen is the sign with four corners, 84x72, always at the right.
- A list fades nowhere and ends in the middle of a row, so that one sees that it goes on.

## Parts

| Part | Size | Rules |
|---|---|---|
| Button | 72 high; 110 for the main ones, 64 in a row; at least 84 wide | A word or a sign, not both, but for a row of tabs. Not live: 40 % opacity, and the page says why |
| Button that is on | a white bar 4 wide at its left, 8 in, 14 from above and below | For tabs and what runs. Not to recommend something |
| Button that cannot be undone | the same bar in red, red text | It asks first: a panel, or its own name becomes **Sure?** for some seconds |
| Row | 80 to 88 high | The whole row is one touch. A second one, such as a tick, has at least 80x80 at an end |
| Tick | a circle of 36, border 2 | Blue with a check when chosen; the row turns blue too |
| Panel | 30 from the sides, in the middle | A question as title, one or two sentences, the harmless button first. It covers the page and takes its touches |
| Progress | a bar 6 high, blue on `#3a3a3a` | With a number or a name, and a **Stop** |
| Message | a plate 60 high, 14 above the foot | One line, gone after 5 seconds. What must be read is a panel |
| Scroll bar | 4 wide, 4 from the right | Only when there is something to scroll. It takes no touches |
| Slider | a line 4 high, a white knob of 24 or more | The touch is at least 56 high |

Every touch shows at once (the pressed picture) and acts when the finger is lifted; a pad of a game acts when it goes down. Animate only what explains itself by moving, under 200 ms.

## Icons

**White line drawings without a ground**: the unit draws the plate behind an app's icon itself.

- Lines `#f0f0f0`, round ends and corners, no fill, no colour, no shades.
- In a page: drawn in 48x48 with lines of 2.5 to 3.
- The app's own: `icons/src/icon.svg` in 96x96 with lines of about 4.5. In the app overview it stands about 50 high in a picture of 84. **Three to five shapes at most**: details closer than 6 of the 96 run together there.
- One thing one knows by its outline: a folder, a stopwatch, a gamepad. No letters.
- `icons/draw.py` makes the package's `icon`, `app_pane`, `mini`, `tile` and the page's `logo.png` in one go. `tools/ihu-icons.py` does the first four from any picture, larger.
- The landing page shows the same white icon: use its colours `"tint": "#7fabc9", "ink": "#0f1c26", "accent": "#2f6690"` in `site/page.json`.

## Words

Short and plain: "Copy here", "Play only while parked". A button says what it does, a question can be answered by the names of its buttons ("Delete Photos?" with **Keep** and **Delete**). An error says what happened and what to do.
Nothing blinks, moves by itself or asks for attention while the car may be driving.

## What the unit's old Qt does not take

Qt 5.1.0: `import QtQuick 2.0`, ES5, no QtQuick.Controls, no `layer`, shader or blur for looks. **No old reserved word as a name** (`long`, `int`, `final`, `short`, ...): the page then does not load on the unit, while the PC's Qt shows it. The
test `words` finds them: `app.words()` of `sim/ihu_app.py`, in every new app.

## Before a release

- [ ] The page opens on the unit's own Qt, in an emulator or a car. A pass on the PC does not show it.
- [ ] Open tile and full screen, with an empty list, a long one, the longest name, and an error.
- [ ] Each button seen pressed, on, and not live.
- [ ] Lines are sharp: a picture at 100 %, no grey bands.
- [ ] The icon in the app overview, beside the unit's own.
- [ ] Texts fit in the unit's font, and in German or Russian if the app has them.
- [ ] New pictures in the README, the landing page and the store.

Apps in Rust with Slint have their own widgets and `Theme` (`sensus-slint`), which do not follow this yet. An app that draws its own surfaces can take the numbers from here; VolvAmp's
[`tools/make-base.py`](https://github.com/AYastrebov/sensus-volvamp/blob/main/tools/make-base.py) does.
