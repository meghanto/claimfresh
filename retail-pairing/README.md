# Store and partner pairing

**Team:** [team name]
**Problem:** Near-date food
**Built at:** Houston Claude Code Impact Lab, December 12, 2026

## In one line

For the Retail Sourcing Coordinator: a list of which partner agency could collect straight from each grocery store that is still on the food bank's truck route, so bread, produce and deli food skip the warehouse and the 48-hour ordering wait.

## Who it's for

The **Retail Sourcing Coordinator** at Montgomery County Food Bank.

Today some stores are collected by a partner agency every morning, and the rest by the food bank's truck. Food from the truck route is weighed, logged, posted to the portal and ordered, and orders are processed 48 hours before delivery. Short-life food often can't wait that long. Deciding which partner could take over a store depends on what staff happen to know about each partner.

With this, the coordinator starts from a ranked proposal for every store, with the reason for each choice and the questions to ask the partner before agreeing. They also get a list of towns where no suitable partner exists yet.

## What it does

It reads the store pickup log and the partner list. For each store on the truck route it proposes one partner, or two that alternate mornings, using rules the food bank's staff gave us during the day. It writes a review sheet to print, spreadsheets to mark up, and a draft message to each proposed partner.

Nothing is sent and nothing is written to Primarius. Staff decide every pairing.

## How to try it

You need Python 3, which is already on a Mac. Nothing to install and no API key.

1. Open a terminal in this repo's top folder.
2. Run `python3 retail-pairing/pairing.py`
3. Open `retail-pairing/output/pairing_review.html` in a browser. Print it if you want paper.
4. Open `retail-pairing/output/proposed_pairings.csv` in Excel and fill in the `staff_decision` column.

To run it on your own exports:

```
python3 retail-pairing/pairing.py --pickups path/to/pickup_log.csv --partners path/to/partners.csv
```

To try a different rule:

| Setting | Default | What it means |
|---|---|---|
| `--min-days 3` | 3 | A retail partner hands out food at least this many days a week |
| `--reach town` | town | How far the plan looks: `zip`, `town` or `any` |
| `--max-stores 2` | 2 | Most stores one partner collects from |
| `--max-lb-per-family 90` | largest current pairing | Most store food a pantry takes per family a week |
| `--lb-per-meal 1.2` | 1.2 | Pounds in one meal, for sizing shelters and meal sites |

If you use Claude Code, open this folder and type `/pairing-review`. Claude runs the script, tells you what it found, and can answer questions like "why did S-13 get no partner?" or rerun it with a different rule.

To check the rules still hold after a change: `python3 retail-pairing/test_pairing.py`

### What comes out

All in `retail-pairing/output/`:

| File | What it is |
|---|---|
| `pairing_review.html` | The one-page review: proposals, stores with no partner, and current pairings worth a check, with boxes to tick |
| `proposed_pairings.csv` | One row per truck-route store: the proposed partner or partners, why, what to confirm, and blank columns for the staff decision |
| `candidate_shortlist.csv` | The top three partners for each store, including ones farther away that the plan did not pick |
| `where_partners_are_needed.csv` | By town: stores with no partner, their perishable pounds, and partners one day a week short of qualifying |
| `current_pairings_check.csv` | The same rules applied to the pairings that already exist |
| `outreach_drafts.md` | A draft message to each proposed partner, for staff to edit and send themselves |

### On the sample data

| | |
|---|---|
| Stores in the pickup log | 70 |
| Already collected by a partner | 14 |
| On the food bank's truck route | 56 |
| Proposed pairings | 13 stores (6 of them shared by two partners on alternating mornings) |
| Perishable pounds a week that would skip the warehouse | 46,599 of 191,178 |
| Stores where a new partner is needed | 43 |

The biggest gaps are Conroe (20 stores, 56,623 lb a week) and The Woodlands (10 stores, 31,152 lb a week, with one qualifying partner in town).

If partners that hand out food two days a week also counted (`--min-days 2`), the plan reaches 38 stores and 117,271 lb a week. That makes the 3-day rule the setting with the most effect on the result.

## What's real and what's faked

**Works today:**

- Reads the two exports and writes all six files. The same input always gives the same output.
- Reads the current pairings from who collected each store's pickups.
- Applies the staff rules below, and tests check that the plan never breaks them.
- Works on IDs and totals only. No names of people anywhere.

**Rules from food bank staff, as told to us on December 12:**

- A paired store gives everything to its partner, and nothing to the food bank.
- One partner collects per morning, between 8 and 10 a.m. Two partners may alternate days.
- Only partners that hand out food every day, or at least 3 to 4 days a week, can be retail partners.
- Pairings are long term. There are no one-off pickups.
- Stores can't say ahead of time what they will have.
- Nothing writes into Primarius.

**Our assumptions, which staff should confirm or replace:**

- **Distance.** The data has no distances. "Near" means the same ZIP code, then the same town. `zip_neighbors.csv` is an empty list where staff can enter ZIP codes that count as next door.
- **How much a pantry can take.** At most 90 lb of store food per family a week. That is the largest current pairing in the sample; the typical one is 52.
- **How much a shelter or meal site can take.** 1.2 lb a meal, three meals a day for shelters and one for lunch sites. We counted the partner list's "families" figure as people for these sites.
- **Two stores per partner at most.** That is the most any partner collects from in the sample.
- **Cold food.** A store that gives dairy, meat or deli needs a partner with a cooler. Cold transport isn't in the data, so it is a question for the partner.
- **Collecting on other days.** The plan lets a partner collect on a morning it doesn't hand out food, and shows how long the food would wait.

**Faked or not done:**

- All data is invented, and the pickup log covers one week.
- The pounds figure is perishable food that would skip the warehouse. It is not a measure of waste. The sample has no waste figures.
- Messages are drafts from a template. There are no partner contacts and nothing is sent.
- The `/pairing-review` command was written but not tried in a fresh session.
- **The sample's 14 current pairings don't follow the staff rules.** In 11 of them the partner hands out food fewer than 3 days a week, 7 partners have no cooler on record, and none is in the store's ZIP code. Either the made-up data is loose or practice differs from the rule. Staff should say which before trusting section 3 of the review.

**Data:** `data/p1_store_pickups_week.csv` and `data/shared_partners.csv`, with `data/shared_zip_codes.csv` for towns and `data/p3_orders.csv` to compare volume with what a partner orders. All are the organizers' made-up files.

## How it works

The matching is plain rules in one Python file, `pairing.py`. Stores with the most perishable pounds are placed first. Each store takes the best-scoring partner still free: up to 40 points for distance, 30 for how soon the food goes out to families, and 30 for a volume the partner can use. When a store is too much for one partner, the script tries two that alternate mornings. A store that can't be placed gets the reason.

Claude did two jobs. It built the tool during the day, turning staff answers into rules and checking each one against the sample data. And it is how office staff would run it: in Claude Code, `/pairing-review` runs the script and Claude explains any row, reruns with a changed rule, or reworks a draft message. The proposals themselves don't come from a model, so they are repeatable and every reason can be read.

## What the food bank would need to use this

- **A store pickup log export** with the store ID, store ZIP code, weekday, who collected, category and pounds. A week or more.
- **The partner list** with distribution days, families a week and whether there is a cooler.
- **Who runs it:** the Retail Sourcing Coordinator, when a store is added, a partner drops out, or a few times a year as a review. This is a planning tool, not a daily one.
- **Staff answers** to the assumptions above, mainly distance, how much a partner can take, and whether partners will collect on days they don't hand out food.
- **Staff still decide** each pairing, make the food safety call, and send every message.

## What we'd build next

1. **A neighbors list and real size limits from staff**, replacing our distance and volume assumptions.
2. **Holiday closures.** Read the distribution calendar to show which mornings a paired store goes back to the truck because its partner is closed.

## Team

- Meghanto Majumder
- [Name], [what you did]
