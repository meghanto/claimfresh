# Skeptical review: rescue/ + p1-extras/ (Dec 11 snapshot)

## What changed (re-check at 1:20 PM, 12 Dec, after the app update)

rescue/ was read, not changed. Its 16 tests pass. The only change on my side: p1-extras/compare_plans.py now passes the new `settings` argument to `allocate()`. All numbers below were re-run.

**Verdict moved from "works, but oversold" to "honest and usable, with a smaller claim".** The app no longer claims pounds saved. It plans only on trips that already exist and shows what it can't place. The default 2-day plan now offers **8,097 of 15,362 lb (53%)**, down from 15,360, and lists 7,262 lb as "no home yet" with a reason for each. Every planned pound rides a pickup, delivery or market truck already scheduled, or a partner's own pickup the next morning. Planning all pallets together now matters: 337 vs 325 cases, and +625 lb on 1-day food over one-at-a-time.

### The ranked holes, re-checked

| # | Hole | Status | What the app does now |
|---|---|---|---|
| 1 | Baseline is a straw man | **Partly fixed** | No pounds-saved claim. "Placed another way" logs what staff place by phone, which gives a first count. My score.md still compares against "post and wait", so treat it as an upper bound, not the demo headline. |
| 2 | New trips and acceptance | **Mostly fixed** | No new same-day trips (staff rule). Of the 8,097 lb: 5,538 on today's pickups, 874 on a market truck, 820 on deliveries, 865 on next-morning dock pickups. Yes rates are still unknown, and 2,840 lb goes to partners whose same-day answer is "unknown". |
| 3 | Days left are estimates | **Partly fixed** | Every estimated date is flagged, staff can correct it, and offers say "by our estimate". Their sensitivity check: one day off either way moves the list from 18 to 30 pallets. Still the biggest data gap. |
| 4 | Morning window too tight | **Fixed, mostly** | 60-minute drop lead plus travel time from estimated ZIP miles. The 9 and 10 AM distributions are gone; today's food now goes to 1 PM and later. One gap: the 90-minute answer time is only applied to extra trips, so an 8:30 pickup can still be offered at 7:00. |
| 5 | Demand per household invented | **Partly fixed** | Slider on the plan page (state.json is set to 10 lb, the default is 15). At 10 lb the plan offers 7,077 lb. Their finding: 30 lb would place 525 cases instead of 337. Still a guess. |
| 6 | Partner storage treated as empty | **Remains** | Cooler room is still cold pallets × 867 lb. No plan overbooks it. |
| 7 | Truck room unknown | **Remains** | Still "ask dispatch". The market truck has no cap other than households: 874 lb at 15 lb, 2,126 lb at 10 lb. |
| 8 | Weekend | **Partly fixed** | Tomorrow's food rides today's pickups or a next-morning dock pickup. That assumes the dock opens at 8:00 on Saturday and that the partner can store food overnight. |
| 9 | Add-on orders (p1-extras) | **Remains** | My assumption that Entered or Reviewed orders can take a line. |
| 10 | Simulated picking (p1-extras) | **Remains** | 19 pallets, a demo of the risk. |
| 11 | Modelling shortcuts | **Mostly gone** | Joint now beats one-at-a-time in every band (horizon 7: +2,346 lb). Up to 10% over the household cap is still allowed when small lines are tidied (2 partners at horizon 2). |
| 12 | Past-date food | **Improved** | Each past-date pallet is checked against the HFB donation guideline: 6 of 13 are inside it, 1 outside, 6 have no rule. Staff decide. |

### New holes

- **Miles are estimates.** zip_miles.csv is a guess per ZIP, and an unknown ZIP is treated as farthest. Staff should correct it, because the 60-minute rule depends on it.
- **The partner page isn't hosted.** It runs on the same laptop, so the "yes without a phone call" loop works only in the demo.
- **One state file.** state.json holds offers and replies for one user on one machine. Two coordinators, or a lost laptop, would lose the day's record.
- **The answer time on existing trips** (see #4).

### Realistic effectiveness, updated

Each morning about 15,000 lb sits in the 0 to 2 day band. The plan offers about 8,100 lb (15 lb per household) or 7,100 lb (10 lb). These partners already have a trip coming, so staff probably reach some of them today from memory.

| | Pessimistic | Optimistic |
|---|---|---|
| Offered per morning | ~7,100 lb | ~8,100 lb |
| Accepted | 50% | 80% |
| Staff would have placed anyway | 60% | 30% |
| **Extra pounds saved per day** | **~1,400 lb** | **~4,500 lb** |
| Per week (5 runs) | ~7,000 lb | ~22,000 lb |

The range is narrower and lower than before (it was 1,500 to 6,000 lb a day) but rests on firmer ground: no invented trips and no unreachable morning distributions. The upside the app now shows clearly is the 7,262 lb with no home, which staff know about by 7 AM instead of finding it later.

### Who it is for

Unchanged, with one sharper point: the Retail Sourcing Coordinator runs it, and the app now also gives them a working record of who says yes. Dispatch decides on truck add-ons. Staff approve every offer and every food-safety call.

---

# First review (12 Dec, before the update)


Reviewed 12 Dec 2026. rescue/ was read, not changed. No code was changed for this review: none of the holes below is a plain bug. They are assumptions or missing data.

Short version: the matching logic works. The headline (50,574 lb placed vs 29,296 lb for "post and wait") overstates the gain. It compares a plan that assumes every partner says yes against a baseline that assumes staff do nothing, and staff already place short-life food by phone today. A realistic gain is **about 1,500 to 6,000 lb a day** of near-date food placed that would otherwise be lost. That range rests on guesses about acceptance, and the food bank can only check it by measuring waste.

## 1. Holes, ranked by how much each could change the result

| # | Hole | Evidence in the data | Could change the result by |
|---|---|---|---|
| 1 | **The baseline is a straw man.** "Post and wait" scores 0 lb for food with 0 to 2 days left, but the brief says staff already push it to partners they know (step 6). The real comparison is the plan vs staff's phone list, and nobody has measured that. | No disposal or waste records in the pack. | Most of the headline. If staff already place half, the gain halves. |
| 2 | **Partners must say yes, and half must make a new trip.** For the default 2-day plan, 7,798 of 15,360 lb (51%) go to partners with no trip planned today. They would have to drive to the dock. Only 8,846 lb go to partners marked "yes" to same-day offers. The rest are "call first" (4,357 lb) or unknown (2,157 lb). | `can_take_same_day_offer` is blank for 32 of 95 partners, and the column is invented. | 40 to 70% of placed pounds. |
| 3 | **Days left are estimates.** Most near-date pallets have no label date. Their days left come from a category shelf life the export made up ("our estimate"), not an MCFB rule. An error of one day moves food between "save today" and "already gone". | 142 of 309 pallets are estimate-based, including most bread, produce boxes, milk and deli. | ±30% of the at-risk pool, either way. |
| 4 | **The time window is tighter than the model.** The export lands at 6:30 AM. The engine plans at 7:00 and allows any distribution starting 2 hours later. In practice staff still have to approve, send, get a reply, pick and load. 1,645 lb are planned for distributions that start at 9 or 10 AM today, and those are unlikely to make it. | `plan_time` and `lead_hours` are assumptions in engine.py. | 1,600 to 2,000 lb of "today" food each morning. |
| 5 | **Demand per household is invented.** Each partner's cap is 15 lb of short-life food per expected household, with at most 6 lb of any one item. If a church pantry's 40 families don't want 6 lb of deli meals each, the food comes back. | Our assumption. The pack has no take-up data. | ±25%. |
| 6 | **Partner storage ignores what is already there.** Cooler room is `cold_storage_pallets` × 867 lb (the median pallet), as if the cooler were empty. Today's regular order is already in it. No plan overbooks the nominal room, but the real room is smaller. | No on-hand data for partners. | Mostly refrigerated lines at small pantries. |
| 7 | **Truck room and route changes are unknown.** Delivery add-ons say "ask dispatch if there is room". The delivery sheets leave the truck and stop order blank. Pickup add-ons for orders already picked mean re-picking. | `truck` and `stop_order` are blank in p3_delivery_sheets. | About 1,850 lb a day on delivery add-ons. |
| 8 | **The weekend.** Dec 12 is a Saturday with 16 distributions. 8,387 lb of the 2-day plan go to Saturday distributions. That needs a Friday pickup and overnight storage at the partner, or a Saturday dock. | Saturday dock hours unknown. | Up to half of a Friday run. |
| 9 | **Unreleased orders for add-ons.** My `addon_orders.csv` assumes Entered or Reviewed orders can still take a line. With 48-hour processing, Monday's orders are reviewed on Saturday, so the window may already be closed. | The brief only says "processed 48 hours out". | The 127 orders could be far fewer. |
| 10 | **Picking is simulated.** The "oldest first picks the wrong pallet" count (19 pallets, 15,516 lb) applies a strict received-date rule to the snapshot. Order lines don't name pallets, and there is no pick history. | Observed fact: sorting resets the received date (5 produce boxes). | It's a demo of the risk, not a measured loss. |
| 11 | **Modelling shortcuts.** The joint plan rounds down to whole cases, so a pallet logged as a single 918 lb case never fits (PID487122). The small-line step lets 12 partners go up to 10% over their household cap. Each partner is matched only to its first usable distribution. | compare_plans.md | Under 1,000 lb. |
| 12 | **Already lost.** 13 pallets (11,957 lb) are past their estimated date this morning. The plan only flags them. That is a sign of how much is lost today, but it is one snapshot. | inventory export | Not a gain. It is the baseline evidence. |

Things a staff member would trip over:
- Offers need a person to send and track replies. Without the reply loop (rescue/claude_help.py), a "call first" list is still 10 or more phone calls.
- Pallet IDs and rack locations are the only link to the warehouse. A pallet moved since 6:30 AM breaks the pick sheet.
- Mixed and unsorted pallets (one "case" of 600 to 900 lb) can't be split on paper the way the plan splits them.
- Nothing records which offers were taken, so next week's run learns nothing unless someone types in the replies.

## 2. How effective this might be

Inputs from the data: retail pickups run about 48,000 lb a day, Monday to Saturday. About 250,000 lb a week of that is short-life (produce, dairy, bakery, meat, deli). On Dec 11 at 6:30 AM, 15,362 free lb had 0 to 2 days left, and 11,957 lb were already past date.

Assumptions, all ours:
- (A) About 15,000 lb sits in the 0 to 2 day band each morning, with about half new each day. So about 7,500 lb a day newly reaches "move now". One snapshot only.
- (B) Staff today already place a share of it by phone. Pessimistic 50%, optimistic 30%.
- (C) The share of the plan's offers that are accepted and actually move. Pessimistic: only partners with a trip already planned and a "yes" or "call first" answer, at 60% → about 3,000 lb of the 15,360 lb run. Optimistic: 70% of everything offered → about 10,700 lb.

| | Pessimistic | Optimistic |
|---|---|---|
| Placed per morning run (0 to 2 days) | ~3,000 lb | ~10,700 lb |
| Staff would have placed anyway | ~1,500 lb | ~3,200 lb |
| **Extra pounds saved per day** | **~1,500 lb** | **~6,000 lb** (capped by A at ~7,500) |
| Per week (5 runs) | ~7,500 lb | ~30,000 lb |

The cheapest pounds are offers that ride a trip already planned (pickup, delivery or mobile market). They make up about half of the 2-day plan and need no extra miles. If the food bank does only one thing, it should start there.

How to make the range real: compare consecutive daily inventory exports. A short-life pallet that disappears with no order line was wasted. Run that for two weeks before and two weeks after. The plan also needs one column to log offers sent and accepted.

## 3. Who it is for

- **Daily user: the Retail Sourcing Coordinator** (or whoever in Sourcing or Operations pulls the export). They run it around 6:30 to 7:00 AM, review the ranked offer list, approve offers, and send the drafts. They have Claude. The owner still needs to be confirmed with MCFB (fellows' question).
- **Warehouse lead:** gets the pick sheet on paper (no Claude, no screen). Pulls approved lines, DOCK first.
- **Transportation Supervisor or dispatch:** decides whether a delivery add-on fits on the truck.
- **Partner agencies:** mostly church and school pantries in this plan (7,579 lb and 5,755 lb of the 2-day run). They get a short offer and reply yes with a case count. Each one decides whether it can hand the food out before it goes bad.
- **Households:** about 2,200 households at Friday and Saturday distributions get fresher bread, produce, dairy and deli food.
- **Who approves:** staff approve every offer and line (food-safety calls and "where it goes" stay with them, as the brief requires). The Operations and Inventory manager approves pulling pallets. Nothing writes to Primarius.
