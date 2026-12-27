# Cheesecake design

The dashboard is one picture repeated at two scales. A tenant is a cake: every app is a slice, every
free slice is room for one more. An app is a stack of layers: every version is a layer you can open,
preview or go back to. The cake is the only thing with more than one color. Everything around it
follows Apple's Human Interface Guidelines, as far as they apply to a website: familiar navigation,
quiet grouped lists, clear type, and light and dark from the system.

The values are in `frontend/src/styles/tokens.css`. Use the names, never raw values.

## Structure
- From 900 pixels wide, navigation is a floating sidebar. Below that it is a bar at the top for the
  tenant, search and account, and a tab bar at the bottom.
- Content sits in cells on a grouped background. A section is a heading, a line about it, and a cell.
- Tables become cards where they do not fit. That depends on the room they have, not on the screen.
- Glass is for what floats: the sidebar, the bars and search. Never for cells, rows or content.
- A segmented control switches between two to five views. A switch is for something that is on or off
  and changes at once. A checkbox is for choosing several from a list.
- One filled button per group, for what most people came to do. Destructive ones are red and ask first.

## Color
| Token | Light | Dark | Role |
|---|---|---|---|
| page / cell / raised | #f2f2f7 / #ffffff / #ffffff | #000000 / #1c1c1e / #2c2c2e | background / content / dialogs |
| label / label-2 | #1c1c1e / #5c5c63 | #f5f5f7 / #aeaeb5 | text / secondary text |
| accent-fill / accent-text | #3a4bc0 / #3546b8 | #4d5cd6 / #a9b3ff | what can be pressed or is selected |
| good, warn, bad | #17692f, #7d5200, #b3202a | #5fd98a, #ffcf6b, #ffa19b | status, always with a word and a shape |
| custard, cream, crust, icing | #ffd166, #ffe9b3, #a8692b, #8594e6 | same | the cake only |

All text has a contrast of at least 4.5 to 1 in both. More contrast and less transparency, when
someone asks their system for it, are handled at the end of the tokens.

## Type
The system font: San Francisco on Apple devices, and what each other system uses for itself. No font
files. Sizes are in rem, so they follow the text size set in the browser.

| Name | Size | Weight | For |
|---|---|---|---|
| Large title | 34 | 700 | the title of a page |
| Title 1 | 28 | 700 | signing in |
| Title 2 | 22 | 700 | sections |
| Headline | 17 | 600 | groups inside a cell, dialogs |
| Body | 17 on phones, 15 with a sidebar | 400 | everything else |
| Footnote | 13 | 400 | details, column names, code |
| Caption | 11 | 500 | the tab bar |

## Spacing and shape
Steps of 4: 4, 8, 12, 16, 20, 24, 32, 40. Cells have 20 inside, pages 16 on phones and 32 otherwise.
Radius 12 for fields, 20 for cells, 26 for what floats, and capsules for buttons. Only what floats
has a shadow. Controls are 44 high for fingers and 34 for a pointer, 28 inside tables.

## Logo
The files are in `brand/`. Use them as they are.

| File | Where |
|---|---|
| `ch-logo.svg` | light backgrounds |
| `ch-logo-on-dark.svg` | dark backgrounds |
| `ch-app-icon.svg` | browser tabs and home screens |
| `ch-logo-one-colour.svg` | print, stamps and anything with a single ink |

It appears once per page. Icons come from Lucide, always next to a word or with a label.

## Motion
Slices settle once when the page opens, lift on hover or focus, and rise while deploying. Dialogs and
messages arrive in 0.35 seconds. All of it is off when someone asks for reduced motion.

## Words
Buttons, headings and labels use title case: "Make It Live", "Go Back to This", "Open as Preview".
Sentences stay sentences. Say what happens. Cake words stay in pictures, never on buttons.
