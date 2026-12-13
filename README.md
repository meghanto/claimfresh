# ClaimFresh

ClaimFresh helps Montgomery County Food Bank’s Retail Sourcing Coordinator answer a daily question. **Which partner can use this food in time, and how can we get it there today?**

ClaimFresh checks which near-date food is still available, finds existing pickups and deliveries, suggests quantities, and tracks each offer through the warehouse handoff. Staff send the message, verify capacity and condition, and make the final placement in Primarius.

[Prototype assumptions](#prototype-assumptions) · [Run locally](#run-locally) · [Operating guide](rescue/README.md) · [Hosting and access](rescue/HOSTING.md)

## Start in Today

**Today** puts blocked orders and urgent replies above new offers. Select a row or search by order, partner, food or rack. The green button stays in view as you read the details. The text beside it explains what happens next.

Use **Inventory** to check a pallet or correct a label date. Open **Warehouse** for confirmed pulls, loading checks and calls. **More** holds the full plan, trucks and orders, history, summaries and file transfers.

In the synthetic records below, a Conroe pantry is picking up **70 cases at 8:30 AM** and distributing food at 1 PM. The original order is already picked. ClaimFresh proposes adding **four cases of deli meals and seven of berries** to the same pickup.

![The Today queue with an 11-case add-on for P-040, the existing pickup and the checks for each food.](docs/screenshots/today.png)

### From 11 proposed cases to 9 on the pull sheet

1. **Review the offer.** Search for `P-040` or `SO900596`. Check the pantry’s cooler space and verify the berries’ date because they lack a matching product rule. Adjust cases if needed. Select **Reserve 11 cases**. The cases are held. No message has been sent.
2. **Send the draft.** In Live, check the exact draft quantities and pallets in Primarius and initial the check before contacting the partner. The check lasts up to 15 minutes and changes to quantities or reservations invalidate it. Choose a channel. **Open email draft** and **Open text draft** prepare the message in your own app. Add the recipient and send it, or call the partner. Then select **I sent this offer** to activate the reply link and record the deadline. In Planning, select **Simulate sending** and try a partner reply.

![Live after staff check inventory. The message is ready to send, and recording contact activates the reply link.](docs/screenshots/draft.png)

3. **Review the reply.** The pantry takes two cases of deli meals and all seven cases of berries. The other two cases return to planning immediately. Staff can also enter a phone reply.

<img src="docs/screenshots/reply.png" width="310" alt="The pantry chooses two cases of deli meals and seven cases of berries on the partner page.">

4. **Confirm the placement.** Verify pickup and receiving space, then select **Save checks**. Check the placement in Primarius. Select **Confirm pickup** to add the nine cases to the warehouse sheet. For a delivery, confirm truck space and the stop with dispatch before selecting **Confirm delivery**.

![The coordinator reviews nine accepted cases and two released cases before confirming the pickup.](docs/screenshots/review.png)

5. **Stage the extra cases separately.** Open **Warehouse → Pull sheet** for rack and pallet IDs. Record actual quantities, explain any shortage and mark the handoff when the food leaves. Recorded pulls stay off subsequent printouts.

![Warehouse sheet with two cases at C-15-3 and seven at C-17-3, alongside fields for actual counts and exceptions.](docs/screenshots/warehouse.png)

## When the plan changes

| What happened | What to do |
| --- | --- |
| An order conflicts with a partner’s instructions | Open **Loading checks**. Verify the order, record the follow-up and mark it resolved once verified. |
| The partner missed the deadline | The link closes and the cases stay reserved. Release them or notify the partner and extend the deadline if the trip still allows it. |
| The partner accepted but the loading or pickup cutoff passed | Open **Check trip**. The cases stay reserved and off the pull sheet. If they left, reconcile in Primarius. If they stayed, notify the partner before withdrawing and releasing them. |
| The order quantities changed | Expand **Order differences** on the linked offer to compare ordered, released and picked quantities where available. |
| A new order or truck arrived between exports | Record it under **More → Trucks and orders**. When the next export arrives, use **More → Update exports** to match records and avoid double counting. |
| Food still needs a destination | Search `status:unplaced` or open **More → Morning summary → Distribution gaps** to check the remaining options. |
| A decision needs correcting | In Planning, **⌘Z / Ctrl+Z** undoes an action and **⌘ShiftZ / Ctrl+Shift+Z** redoes it. In Live, contact the partner and warehouse first. Open **More → Plan and offers → Corrections** to record the outcome. A note preserves the original counts and does not release food. |

On **SO900430**, the pantry reported no freezer space. The warehouse records show nine frozen cases picked. ClaimFresh blocks add-ons to that order. The coordinator checks whether the food has left, contacts the pantry and records the outcome. A change in the underlying evidence reopens the check.

<img src="docs/screenshots/order-check.png" width="560" alt="Order SO900430 with the freezer restriction, affected cases and fields to record a verified outcome.">

## How recommendations work

ClaimFresh subtracts cases already committed to orders and gives earlier cutoffs priority. It checks storage, distribution time, estimated capacity, loading time and travel. It can also suggest a separate partner pickup. Staff verify actual space and availability.

Where a product and label date match the [Houston Food Bank donation guidelines](p1-extras/docs/hfb_donation_guidelines.md), that rule sets the planning cutoff. Estimates and unmatched rules are flagged for review. Pallets past cutoff and frozen food without a recorded label date stay out of offers. Staff still assess food condition and safety.

## Prototype assumptions

Use the [food bank interview questions](rescue/pilot-questions.md) to check these assumptions against a recent shift.

**The bundled records are synthetic.** An offer is a proposal. Only a partner reply establishes acceptance, and only a warehouse record tells us what actually moved. The sample cannot establish pounds saved, staff time saved or partner response rates.

### What staff told us

- Primarius exports arrive **at most twice a day**. A new order can consume stock before the next file arrives. ClaimFresh subtracts exported commitments and local reservations, but cannot see other changes in Primarius.
- Trucks usually run near capacity. ClaimFresh looks for an existing stop or pickup and never schedules an extra food bank run. Dispatch must verify space. A partner may agree to make a separate trip.
- Staff described roughly **15–20 lb of fresh food per household**, a **6 AM** truck start, **15 minutes** to load and arrival at least **one hour** before distribution. The planner uses these as working estimates.

### Defaults to validate before a pilot

| Decision | What ClaimFresh assumes |
| --- | --- |
| Which food to show | Start with inventory due in **0–2 days** and consider distributions through **three days ahead**. New arrivals can also enter the plan. A missing label or unmatched product rule needs staff review. |
| How much to offer | Aim for **15 lb per expected household**, allow up to **20 lb**, and limit one item to **6 lb per household** by default. Storage capacity uses reported pallet spaces and estimated pallet weights. Neither household counts nor listed storage prove space is available today. |
| Who can take it | The sample same-day flag is invented. “No” excludes the partner, a blank remains unknown, and a positive flag improves the ranking. Confirm willingness, storage and transport directly. |
| Can a pallet be split? | The export has no split rule. Cases can be divided unless staff mark the pallet or item as whole. |
| Can it arrive in time? | [ZIP distances](rescue/zip_miles.csv) and **40 mph** approximate travel. Unknown ZIPs use the farthest mapped distance. The model assumes an **8 AM** dock opening, **20 minutes** at an earlier stop and a **noon** delivery deadline when the sheet has no window. It has no live traffic or Samsara capacity data. |
| How long to wait | Allow up to **90 minutes** for a reply, shortened by trip timing. A notified extension adds at most **15 minutes** if feasible. Unanswered cases stay reserved until staff release them. |
| How current is the stock? | Live requires staff to check the exact pallets and quantities in Primarius. The check expires after **15 minutes**, or sooner if the source or reservations change. This interval is a prototype choice. It does not lock stock in Primarius. |
| What will arrive? | Expected truck loads use prior pickups from the same stores and weekday. Verify the actual load at the dock. |

The [planner defaults](rescue/engine.py) and [stock checks](rescue/freshness.py) define these rules. The food bank should validate them against a real shift before relying on recommendations.

## Run locally

From the repository root, run the following command with Python 3.10 or newer.

```sh
python3 rescue/app.py
```

Open [ClaimFresh on this computer](http://localhost:8765). **Planning** starts at 7 AM on the sample day. Select **Simulate sending** to try the partner reply. Undo and Redo cover every type of action, with the last 60 edits held in memory. Click the clock to change the time, copy Houston time once or follow it continuously.

For **Live**, run `python3 rescue/app.py --live --port 8766` and open [the separate desk](http://localhost:8766). It follows Houston time and uses its own file, `rescue/live-state.json`. An old planning day pauses operations. In **More → Update exports**, enter the time Primarius generated the inventory file. ClaimFresh records the import time separately. Files opened directly from disk can have an unknown generation time. Neither timestamp guarantees current stock.

Under **Settings → Accessibility**, choose **Larger text**, **More spacing** or **Higher contrast**. The browser remembers your choices. Use the arrow keys to move through the Today queue.

- **Partner access.** Links work on this computer by default. A live partner link needs an [approved HTTPS host](rescue/HOSTING.md). The partner can reply in English or Spanish without an account.
- **Offline work.** In planning, save **More → Offline desk** before disconnecting. Export decisions from that file and review them through **More → Load decisions** when back online. Live mode does not import offline decisions.
- **Optional Claude assistance.** With a [server-side API key](rescue/README.md#turning-claude-on), staff can interpret notes and replies, translate drafts and review suggested limit changes. The planner works without a key.

ClaimFresh stores decisions locally. It does not send messages, write to Primarius or change Samsara routes. See the [operating guide](rescue/README.md) for assumptions, data handling and pilot requirements.

Built by Meghanto Majumder for the [near-date food challenge](problems/1-near-date-food.md) at the Houston Claude Code Impact Lab, December 12, 2026.
