# Civic Console for Same-Day Rescue

The design language for the app's two pages: the partner's offer page (a phone, opened from a text) and the coordinator's dashboard. The mockups are the two Design canvases made on Dec 12: "Same-Day Rescue · Civic Console partner page" and "Same-Day Rescue · coordinator dashboard". This folder is what code uses.

- `civic-console.css`: colours, type, spacing and the shared components (buttons, panels, pictogram tiles, storage chips, status chips, the phone action bar).
- `pictograms/`: OpenMoji SVGs, named by meaning. See `pictograms/CREDITS.md`.

## Rules to build by

1. **Recognition before reading.** A pictogram always sits next to its words. Never an icon on its own.
2. **One meaning per pictogram.** Use the table below, and the same picture everywhere.
3. **Colour means a function, and is never the only signal.** Blue: navigation and cold. Green: yes and food. Amber: shelf and time pressure. Red: problems. Every status also has words.
4. **Controls look pressable.** Use `.cc-btn`. At least 48 px tall. One green primary button per screen.
5. **Confirmations stay on screen.** No toasts that disappear.
6. **Information and decisions are kept apart.** The dashboard puts what is happening on the left and what the coordinator decides on the right. The partner page puts the offer above and the decision in a sticky bar below.
7. **Text stays readable.** No condensed or thin fonts, no all-caps sentences, body text 16 px or more.
8. **Nothing is sent automatically.** Every screen that drafts an offer says so.

## Partner page decisions (from the team's review)

- One primary button that changes with the selection: "Accept all 28 cases", "Accept 18 cases", and no accept button when nothing is chosen. "Not this time" is the secondary action.
- A live summary of the selection: cases, about how many pounds (from the engine's weights), and how many are shelf and how many are chilled.
- Storage is its own labelled chip (`.cc-storage`), not a badge on the food picture.
- States to build: open, accepted (can be changed until the answer time, and taking more depends on what is still free), confirmed (call to change), declined, expired, withdrawn. Each closed state offers a call button.
- English and Spanish switch in the header. Spanish text needs review by staff before partners see it.

## Pictograms

| File | Means |
|---|---|
| `answer-by.svg` | A time to reply |
| `short-date.svg` | Short date: today or within 2 days |
| `truck.svg` | A food bank truck |
| `dock-pickup.svg` | Collect at the Conroe dock |
| `partner.svg` | A partner pantry or agency |
| `box-shelf.svg` | Shelf storage; also the retail truck's load |
| `chilled.svg` | Keep chilled |
| `frozen.svg` | Frozen |
| `thermometer.svg` | Cold storage required |
| `food.svg` | Food in general |
| `bread.svg`, `pastries.svg`, `deli-meals.svg`, `sandwich.svg`, `produce.svg`, `apples.svg`, `bananas.svg`, `berries.svg`, `oranges.svg` | That food |
| `accepted.svg` | A partner said yes |
| `no-home.svg` | No home yet |
| `message.svg` | A message or answer |
| `phone.svg` | Call the coordinator; the phone list |
| `warehouse-sheet.svg` | The warehouse sheet |
| `distribution-day.svg` | A distribution day |
| `home.svg` | The food bank |
| `language.svg` | Language choice |

## Using it with Claude Code

Open the repo in Claude Code and ask for one page at a time, for example:

> Restyle `rescue/static/partner.html` using `design/README.md` and `design/civic-console.css`. Keep the API calls as they are. Follow the partner page decisions in the README.

Then run `cd rescue && python3 test_rescue.py` and open the page to check it. `app.py` must also serve the `design/` folder (or copy the CSS and SVGs into `rescue/static/`).
