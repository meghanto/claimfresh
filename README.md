# ClaimFresh

**Same-day food placement for Montgomery County Food Bank** · [Problem 1 — Near-date food](problems/1-near-date-food.md) · Houston Claude Code Impact Lab

A partner is already coming to the dock at 8:30 AM. They have a cooler and distribute food at 1 PM. Can they take four cases of deli meals and seven cases of berries with their order?

ClaimFresh finds opportunities like this for the Retail Sourcing Coordinator. If the partner can take only nine cases, the coordinator sees which nine, and the planner looks for another home for the remaining two.

## Follow one pickup from offer to warehouse

### 1. Find room on a scheduled pickup

In **Today**, select **P-040** in the queue. The Conroe pantry is picking up order **SO900596** at 8:30 AM and distributing food at 1 PM. The order is already picked, so the warehouse would stage the extra food separately for the same trip.

Review the four cases of deli meals and seven cases of berries. The pantry has a cooler, but the berries carry a **Verify rule** flag. Staff need to check the product and date before approving the draft. Staff choose how to share it.

![Today shows P-040 selected in the queue, the 11-case add-on in the center, and the pickup, storage and date checks on the right.](docs/screenshots/today.png)

### 2. Let the partner choose quantities

On the partner page, reduce the deli meals from four cases to two, leave all seven cases of berries selected and choose **Accept 9 cases**. The partner can reply in English or Spanish without an account.

<img src="docs/screenshots/reply.png" width="320" alt="Partner reply for the 8:30 AM pickup with two cases of deli meals and seven cases of berries selected.">

### 3. Confirm what the warehouse should stage

**Today** shows the nine accepted cases. The other two deli cases go back into planning immediately. Confirm pickup and receiving space with the partner, select **Record checks**, then verify the order in Primarius. **Confirm and continue** adds the nine cases to the warehouse sheet and opens the next offer.

<img src="docs/screenshots/review.png" width="520" alt="Coordinator review shows nine accepted cases, two returned to planning, and the final Primarius confirmation button.">

### 4. Hand the pick list to the warehouse

Open **Warehouse sheet** and select **Print**. For this pickup, staff pull **two cases from C-15-3** and **seven from C-17-3**. Both rows reference the same order. The original 70 cases stay on the existing Primarius order.

![Warehouse sheet for SO900596 with pallet IDs, rack locations, accepted quantities and staff checks for both items.](docs/screenshots/warehouse.png)

## Try it

From the repository root, run the following with Python 3. The sample data is included. The planner runs without an API key.

```sh
python3 rescue/app.py
```

Open [localhost:8765](http://localhost:8765). To rehearse with separate records, run `python3 rescue/app.py --port 8784 --state /tmp/claimfresh-demo.json` and open [localhost:8784](http://localhost:8784).

To follow the screenshots, open [Today in demo mode](http://localhost:8784/?demo=1) on the separate server. The embedded partner page lets you play both roles without sending a message.

To see where the quantities come from, open **Inventory**. The first deli pallet has 54 cases on hand. Ten are already promised, leaving 44 available. Expand **Why** to see how the cutoff was calculated.

## What happens when the plan changes?

| What the coordinator learns | What ClaimFresh does |
| --- | --- |
| A partner declines or accepts fewer cases | Releases the remaining cases and recalculates proposals across partners. |
| A reply deadline passes | Shows the deadline. Staff select **No reply: move on** to release the hold and close the link. |
| A partner replies by text or email | Lets staff paste the reply, review the interpreted quantities and record the answer. |
| A truck returns with unexpected food | Takes a driver note or manual entry, including arrival time, storage and quantity. Staff review it before adding it to the plan. |
| A new order creates a pickup opportunity | Rechecks which food can ride along. Staff can enter changes between exports. |
| Staff place food by phone or at a market | Records the placement so those cases stay out of subsequent offers. |
| A partner repeatedly declines or misses offers | Shows response history alongside the partner’s recorded preferences for staff review. |

## What the planner can place

On the synthetic Friday morning, **15 pallets have 431 uncommitted cases** inside the planning window. Ask **“What if partners cannot make extra trips today?”** to rerun the same morning with that constraint.

| Sample scenario | Cases with a proposed recipient | Cases still needing a home |
| --- | ---: | ---: |
| Extra partner pickups allowed | 431 | 0 |
| Extra partner pickups disabled | 397 | 34 |

These counts measure proposed placements. Actual impact depends on partner replies, staff checks and collection. A pilot should compare confirmed pickups, discarded pounds and coordinator time against the current process.

The [planner](rescue/engine.py) checks storage, distribution dates, loading time, estimated travel and household capacity. It uses min-cost flow to allocate across pallets, then converts the result to whole cases. It favors existing trips. It does not dispatch trucks or change Samsara routes.

When a product and label date match the [Houston Food Bank donation guidelines](p1-extras/docs/hfb_donation_guidelines.md), the rule sets the cutoff. Missing dates and unmatched categories get provisional dates for staff review. Staff can shorten the window. Pallets past cutoff stay off offers.

## Where Claude fits

**Optional API setup.** Install the [Anthropic SDK](rescue/README.md#turning-claude-on) in the server environment. Supply `ANTHROPIC_API_KEY` through the server’s secret manager, or use `--ask-key` for a hidden terminal prompt. Without a key, ClaimFresh runs locally.

Claude can interpret a driver’s note, a partner’s reply or a coordinator’s planning question. For questions, Claude selects a read-only operation and the [local scenario code](rescue/scenarios.py) calculates the result. Staff review proposed changes before they affect the plan. [Setup and data-sharing details](rescue/README.md#turning-claude-on)

## Before a pilot

The prototype reads [synthetic CSV exports](data/README.md) and saves its own state locally. It does not write to Primarius, send messages or host externally accessible partner links. Staff verify food condition, actual capacity and final placement. A pilot needs a hosted reply page, an approved messaging channel and a way to reconcile manual entries with the next Primarius export.

## Team workspace

Built by Meghanto Majumder at the Houston Claude Code Impact Lab, December 12, 2026.

[Operating guide](rescue/README.md) · [Offer workflow](rescue/adaptive-offers.md) · [Original event guide and sample inspection](IMPACT-LAB.md#team-workspace)

Run the checks with `python3 -m unittest discover -s rescue`.
