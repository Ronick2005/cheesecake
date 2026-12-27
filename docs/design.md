# Cheesecake design

A black page, white type, thin lines, and one object with color: the cake. Every app is a slab that
stands next to the others, glossy, with drops of glaze and a shadow on its neighbor, like in a photo.
Every layer in a slab is a version of that app, the blue one is live, and
the crust is at the bottom. An app's own page shows the same slab from closer by, with a version per
layer.

The values are in `frontend/src/styles/tokens.css`. Use the names, never raw values.

## Principles
- **Color has a job.** It belongs to the cake. Outside it, custard marks focus, a switch that is on and
  what needs a look. Red means something failed. Whatever is fine stays white.
- **Round can be pressed.** Buttons, fields, tabs and switches are capsules. Everything else has
  straight corners.
- **The page is flat, the cake is real.** Sections start with a line. There are no cards, shadows,
  blurs or gradients, except on the cake: it has light, gloss and shadows.
- **One white button per group,** for what most people came to do.
- There is one look, dark, for everyone.

## Color
| Token | Value | For |
|---|---|---|
| ground / raised | #000000 / #121212 | the page / dialogs and messages |
| ink / soft | #f5f5f2 / #a3a39e | text / secondary text |
| line / edge | #2b2b29 / #7a7a76 | between things / around controls |
| custard, cream, berry, crust | #ffd166, #fff1cc, #4a5df0, #b5733a | the cake |
| ...-side | #f0b22e, #ffdf8f, #3343c9, #8a5426 | the sides of a flat slab, without a graphics card |
| warn / bad | #ffd166 / #ff8a80 | needs a look / failed, always with a word and a shape |

Text has a contrast of at least 5 to 1, outlines of controls at least 4 to 1. More contrast is there
for people who ask their system for it.

## Type
Instrument Sans, one family for everything. The file is in `frontend/src/assets` with its license, so
nothing is loaded from other websites.

| Name | Size | Weight, spacing | For |
|---|---|---|---|
| Display | 40 to 96, with the window | 500, -0.055em | home, the share of checks answered |
| Title | 36 to 64 | 500, -0.045em | the title of a page |
| Heading | 24 | 500, -0.025em | sections and dialogs |
| Body | 16, or 15 with a mouse | 400 | everything else |
| Small | 13 | 400 | details, column names, code |

## Spacing
4, 8, 12, 16, 24, 32, 48, 64, 96. Inside a group 8 to 16, between groups 24, between sections 64. The
page has 16 at the sides on phones, growing to 32. From 60rem on, sections have their heading on the
left and their content on the right. Controls are 44 high for fingers and 40 for a mouse.

## The cake
`frontend/src/cake` draws it with three.js, which is only loaded on pages with cake.

- `look.ts` says what a slab is made of: blue glaze is live, red glaze crashes, grey is stopped, red
  glass is a version that failed, clear glass is a free place.
- `scene/materials.ts` has the glaze, the cake, the biscuit and the photo studio that they mirror.
  Reflections depend on the position in that room, so they glide along when the view moves.
- One pixel in the page is one unit in the scene. Names, links and the keyboard belong to the page, the
  canvas is only the picture behind them.
- On a slow device the picture gets fewer pixels. Without a graphics card, or when it is still too slow,
  the stylesheet shows flat slabs instead.

## Navigation
In the middle of the bar at the top. Below 56rem it is behind the menu button, as a list that fills the screen.

## Motion
Nothing moves faster than 60 frames a second, and nothing moves by itself for long.

- `lib/motion.ts` draws at most 60 times a second, also on a 120 Hz screen, and stops completely when
  it has arrived.
- In CSS, use `--quick`, `--calm` or `steps(n)` with no more than 60 steps per second. Never `ease`.
- On the shelf, our point of view glides in once, and then follows the pointer. A slab comes forward
  when it is pointed at or focused.
- People who ask for reduced motion get none of this.

## Logo
The files are in `brand/`. Use them as they are.

| File | Where |
|---|---|
| `ch-logo-on-dark.svg` | the dashboard, and other dark backgrounds |
| `ch-logo.svg` | light backgrounds |
| `ch-app-icon.svg` | browser tabs and home screens |
| `ch-logo-one-colour.svg` | print, stamps and anything with a single ink |

It appears once per page. Icons come from Lucide, always next to a word or with a label.

## Words
Buttons, headings and labels use title case: "Make It Live", "Go Back to This", "Open as Preview".
Sentences stay sentences. Say what happens. Cake words stay in pictures, never on buttons.
