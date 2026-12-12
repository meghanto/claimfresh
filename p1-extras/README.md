# p1-extras: date flags, score and pick sheet for near-date food

Built beside `rescue/` (which does the morning matching). This folder adds the pieces `rescue/` doesn't have yet. It reads `rescue/engine.py` and never changes it.

**For:** the Retail Sourcing Coordinator (owner to confirm with MCFB), plus a printout for the warehouse lead.
**In:** `data/p1_inventory_on_hand.csv`, `shared_partners.csv`, `shared_distribution_calendar.csv`, `p3_orders.csv`, `p3_delivery_sheets.csv`.
**Out:** files in `output/`. Nothing writes to Primarius. Staff approve every line.

```
python3 p1-extras/extras.py      # from the project root, Python 3.10+, standard library only
```

| File | What it is |
|---|---|
| `output/date_flags.csv` | Pallets that need a look, with the reason: oldest-first picks them behind a fresher pallet of the same item, sorting reset their received date, still on the DOCK, near-date but not posted, no label date (estimate only), or past date (staff food-safety call). |
| `output/addon_orders.csv` | Portal orders still Entered/Reviewed (not released) and the near-date pallets that would still be good on that order's date and fit the partner's storage. Food that rides a truck already going out. |
| `output/score.md` / `score.csv` | Pounds placed before their date: the `rescue/` plan vs "post to portal and wait", by days left. |
| `output/pick_sheet.html` / `.csv` | One printable page in walking order (DOCK first, then rack). Past-date pallets show in red as HOLD. |

## Dec 11 results

- **Score:** of 51,496 free lb with 0 to 7 days left, post-and-wait places at most 29,296 lb and the `rescue/` plan offers 28,535 lb, of which 14,349 lb is food the portal would lose. The two do different jobs. For food with 0 to 3 days left the plan offers 16,060 lb against the portal's 5,609 lb, and every pallet with 0 or 1 days left (6,577 lb) is lost under the portal. For food with 4 to 7 days left the portal does better (23,686 lb against 12,474 lb). These figures use the staff rules added on Dec 12: no new same-day trips, each truck run leaves at its marked time, 15 minutes to load, food arrives an hour before a distribution, and 15 to 20 lb of fresh food per household. An earlier run without those rules had the plan offering 50,574 lb.
- **Date problem:** 19 near-date pallets (about 15,500 free lb) would be picked after a fresher pallet of the same item that was received on an earlier day and still has free cases. 5 of them (about 3,100 lb) are sorted produce boxes whose received date was reset by sorting. Example: PID487154 MIXED PRODUCE BOX was sorted on Dec 11, so it looks newest, but only 1 day is left. This is a simulated picking rule (strict oldest-received-first) applied to the snapshot, not observed picks: the export has no pick history and order lines don't name pallets. Most "fresher" figures are category estimates, not label dates; only 4 of the 19 compare two label dates.
- **Add-ons:** 127 unreleased orders could carry near-date food.

Both sides of the score are upper bounds. The baseline assumes someone orders every posted pallet, and the plan assumes every partner says yes.

## Assumptions (ours, not MCFB rules; change them at the top of `extras.py`)

- Near-date means 0 to 7 days left, using the export's `est_days_left`.
- Orders are processed 48 h before delivery, and deliveries run Monday to Friday (as in the delivery sheets). So food posted Friday morning arrives Monday at the earliest.
- An order that is Entered or Reviewed can still take an added line.
- Past-date pallets are never offered. They go on the sheet as HOLD for a staff decision.

## Questions for the fellows (Jacob, Francisco)

- When can staff pull the export, and when does loading start?
- Can staff add lines to an Entered, Reviewed, Released or Picked order? Up to when?
- Can a stop be added to a route, or only to stops already on it? How many pallets fit on a truck?
- Is there a written shelf-life rule per category, or is it judgment? Is there a hard cutoff (e.g. no bread past date)?
- How often does a real export carry a label date?
- Can partners refuse food pushed onto their order? Is short-life food always free to them?
- Do partners prefer text or email for same-day offers, and who sends them?
- Can a scheduled mobile market take extra pallets at short notice?
- Does Primarius record disposals? If so, there is already a waste baseline.
- Who owns this: Retail Sourcing or Operations? What time do they start?
- When Houston Food Bank takes overflow, is it same day? What is the minimum load?
