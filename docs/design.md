# Cheesecake design

The dashboard is one picture repeated at two scales. A tenant is a cake: every app is a slice, every
free slice is room for one more. An app is a stack of layers: every version is a layer you can open,
preview or go back to. Everything around those two pictures stays plain.

## Color
| Token | Light | Dark | Role |
|---|---|---|---|
| ground / surface | #f1f3f9 / #ffffff | #12162c / #1c2140 | page / tables, panels |
| ink / soft | #1b2147 / #545b80 | #eceffc / #a9b1d4 | text / secondary text |
| berry | #34439b | #a3affa | actions, links, the live version |
| band | #232c6b | #1c2456 | top bar and the home page behind the cake |
| custard, cream, crust | #f3c969, #fbe6b0, #a8692b | same | cake only, plus "New app" and the current tab |
| good, warn, bad | #1a7247, #7d5200, #ae2029 | #74d6a5, #f3c969, #ff9da4 | status, always with a word and a shape |

## Logo
The files are in `brand/`. Use them as they are.

| File | Where |
|---|---|
| `ch-logo.svg` | light backgrounds |
| `ch-logo-on-dark.svg` | the band and other dark backgrounds |
| `ch-app-icon.svg` | browser tabs and home screens |
| `ch-logo-one-colour.svg` | print, stamps and anything with a single ink |

The logo's slice is the only yellow in the top bar besides the current tab and the count.

## Type
Onest for everything. 40 home headline, 30 page title, 19 section, 16 body, 14 secondary. Weights 400, 560, 630.
System monospace only for file names, commands and output.

## Shape and spacing
Radius 6 controls, 10 panels, 16 drop zone. No shadows. Steps of 4. Content 1200 wide. Controls 44 high.

## Motion
Slices settle once when the page opens, lift on hover or focus, and rise while deploying.
All of it is off when the person asks for reduced motion.

## Words
Say what happens: "Make it live", "Go back to this", "Open as preview". Cake words stay in pictures, never on buttons.
