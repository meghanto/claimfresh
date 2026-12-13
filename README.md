# ClaimFresh

ClaimFresh helps Montgomery County Food Bank’s Retail Sourcing Coordinator answer a daily question. **Which partner can use this food in time, and how can we get it there today?**

ClaimFresh checks which near-date food is still available, finds existing pickups and deliveries, suggests quantities, and tracks each offer through the warehouse handoff. Staff send the message, verify capacity and condition, and make the final placement in Primarius.

[Run locally](#run-locally) · [Operating guide](rescue/README.md) · [Hosting and access](rescue/HOSTING.md)

## Start in Today

**Today** puts blocked orders and urgent replies above new offers. Select a row or search by order, partner, food or rack. The green button stays in view as you read the details. The text beside it explains what happens next.

Use **Inventory** to check a pallet or correct a label date. Open **Warehouse** for confirmed pulls, loading checks and calls. **More** holds the full plan, trucks and orders, history, summaries and file transfers.

In the synthetic records below, a Conroe pantry is picking up **70 cases at 8:30 AM** and distributing food at 1 PM. The original order is already picked. ClaimFresh proposes adding **four cases of deli meals and seven of berries** to the same pickup.

![The Today queue with an 11-case add-on for P-040, the existing pickup and the checks for each food.](docs/screenshots/today.png)

### From 11 proposed cases to 9 on the pull sheet

1. **Review the offer.** Search for `P-040` or `SO900596`. Check the pantry’s cooler space and verify the berries’ date because they lack a matching product rule. Adjust cases if needed. Select **Reserve 11 cases**. The cases are held and the draft is marked **Not sent**.
2. **Send the draft.** Choose a channel. **Open email draft** and **Open text draft** prepare the message in your own app. Add the recipient and send it, or call the partner. Then select **I sent this offer** to activate the reply link and record the deadline.

![An unsent reservation with the partner message, contact options and the button that activates the reply link.](docs/screenshots/draft.png)

3. **Review the reply.** The pantry takes two cases of deli meals and all seven cases of berries. The other two cases return to planning immediately. Staff can also enter a phone reply.

<img src="docs/screenshots/reply.png" width="310" alt="The pantry chooses two cases of deli meals and seven cases of berries on the partner page.">

4. **Confirm the placement.** Verify pickup and receiving space, then select **Save checks**. Check the placement in Primarius. Select **Confirm pickup** to add the nine cases to the warehouse sheet. For a delivery, confirm truck space and the stop with dispatch before selecting **Confirm delivery**.

![The coordinator checks the nine accepted cases and the two released cases before confirming in Primarius.](docs/screenshots/review.png)

5. **Stage the extra cases separately.** Open **Warehouse → Pull sheet** for rack and pallet IDs. Record actual quantities, explain any shortage and mark the handoff when the food leaves. Recorded pulls stay off subsequent printouts.

![Warehouse sheet with two cases at C-15-3 and seven at C-17-3, alongside fields for actual counts and exceptions.](docs/screenshots/warehouse.png)

## When the plan changes

| What happened | What to do |
| --- | --- |
| An order conflicts with a partner’s instructions | Open **Loading checks**. Verify the order, record the follow-up and mark it resolved once verified. |
| The partner missed the deadline | The link closes and the cases stay reserved. Release them or notify the partner and extend the deadline if the trip still allows it. |
| The order quantities changed | Expand **Order differences** on the linked offer to compare ordered, released and picked quantities where available. |
| A new order or truck arrived between exports | Record it under **More → Trucks and orders**. When the next export arrives, use **More → Update exports** to match records and avoid double counting. |
| Food still needs a destination | Search `status:unplaced` or open **More → Morning summary → Distribution gaps** to check the remaining options. |
| A decision needs correcting | Use **Undo** or **⌘Z / Ctrl+Z**. Add **Shift** to redo. Correct any messages or physical handoffs separately. |

On **SO900430**, the pantry reported no freezer space. The warehouse records show nine frozen cases picked. ClaimFresh blocks add-ons to that order. The coordinator checks whether the food has left, contacts the pantry and records the outcome. A change in the underlying evidence reopens the check.

<img src="docs/screenshots/order-check.png" width="560" alt="Order SO900430 with the freezer restriction, affected cases and fields to record a verified outcome.">

## How recommendations work

ClaimFresh subtracts cases already committed to orders and gives earlier cutoffs priority. It checks storage, distribution time, estimated capacity, loading time and travel. It can also suggest a separate partner pickup. Staff verify actual space and availability.

Where a product and label date match the [Houston Food Bank donation guidelines](p1-extras/docs/hfb_donation_guidelines.md), that rule sets the planning cutoff. Estimates and unmatched rules are flagged for review. Pallets past cutoff and frozen food without a recorded label date stay out of offers. Staff still assess food condition and safety.

## Run locally

From the repository root, run the following command with Python 3.10 or newer.

```sh
python3 rescue/app.py
```

Open [ClaimFresh on this computer](http://localhost:8765). The included [exports](data/README.md) and screenshots use synthetic records. Click the header clock to copy Houston time once, follow it continuously or plan at a different time. The date comes from the export.

Under **Settings → Accessibility**, choose **Larger text**, **More spacing** or **Higher contrast**. The browser remembers your choices. Use the arrow keys to move through the Today queue.

- **Partner access.** Links work on this computer by default. A live partner link needs an [approved HTTPS host](rescue/HOSTING.md). The partner can reply in English or Spanish without an account.
- **Offline work.** Save **More → Offline desk** before disconnecting. Export decisions from that file and review them through **More → Load decisions** when back online.
- **Optional Claude assistance.** With a [server-side API key](rescue/README.md#turning-claude-on), staff can interpret notes and replies, translate drafts and review suggested limit changes. The planner works without a key.

ClaimFresh stores decisions locally. It does not send messages, write to Primarius or change Samsara routes. See the [operating guide](rescue/README.md) for assumptions, data handling and pilot requirements.

Built by Meghanto Majumder for the [near-date food challenge](problems/1-near-date-food.md) at the Houston Claude Code Impact Lab, December 12, 2026.
