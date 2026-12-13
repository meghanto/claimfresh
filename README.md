# ClaimFresh

ClaimFresh helps Montgomery County Food Bank’s Retail Sourcing Coordinator find partners who can distribute near-date food in time. It checks upcoming pickups and deliveries first, so staff can add food to a trip that’s already scheduled.

The **Today** queue puts the next action first: loading checks, reply windows, drafts ready to send, partner replies and confirmed pickups. Warehouse staff get a printable pick list once the coordinator verifies the placement in Primarius.

[Run ClaimFresh locally](rescue/README.md#how-to-try-it) · [Set up a shared desk](rescue/HOSTING.md) · [Open the operating guide](rescue/README.md)

## What needs attention today?

Start with **Loading checks**. Today’s order conflicts and committed pallets at or past cutoff appear first. Search by order number to open a check without leaving the queue.

For example, the pantry on **SO900430** reported it had no freezer space. The warehouse had already picked six cases of fish and three cases of frozen meals. ClaimFresh blocks add-ons to that order while staff check whether the food has left and confirm what the pantry can receive. The checkout time differs from the driver’s window, but that difference alone doesn’t block an order.

<img src="docs/screenshots/order-check.png" width="580" alt="Order SO900430 shows the partner’s freezer restriction, nine picked cases, and fields for the staff owner and verified outcome.">

Enter initials and an action to **Save follow-up**. After checking the source, record the outcome and **Mark resolved**. If the evidence changes, the check reopens. Staff can print the warehouse list or download open checks as a CSV. Resolving a check leaves inventory, cutoffs and Primarius records unchanged.

All examples and screenshots use synthetic records.

## How ClaimFresh recommends an offer

ClaimFresh subtracts cases already committed to orders and prioritizes pallets approaching their cutoff. It checks each partner’s storage, distribution schedule and household capacity, along with loading and travel time.

When a product and label date match the [Houston Food Bank donation guidelines](p1-extras/docs/hfb_donation_guidelines.md), the guideline sets the cutoff. If the date is missing or the category has no matching rule, ClaimFresh flags the estimate for staff review. Pallets past cutoff stay out of offers.

Frozen food without a recorded label date stays out of offers. Staff can mark a pallet **Require whole pallet** in Inventory when its cases must stay together.

## From offer to warehouse

Follow one pickup from the first proposal to the warehouse. Search **Today** for `partner:P-040`, `order:SO900596` or `rack:C-15-3` to find the records below.

### 1. The coordinator reviews a proposed add-on

**Today** shows why a Conroe pantry is a candidate for four cases of deli meals and seven cases of berries. The pantry has a cooler, collects its order at 8:30 AM and distributes food at 1 PM. The **Verify rule** flag tells staff to check the berries’ product and date before approving the draft. Expand **Order differences** only when needed to see additions, short picks, removals and proposed add-ons for that order.

![Today shows P-040 selected in the queue, the 11-case add-on in the center, and the pickup, storage and date checks on the right.](docs/screenshots/today.png)

### 2. The partner chooses how much to take

The coordinator chooses email, text, phone or another channel, sends the reviewed draft outside ClaimFresh, and records the send. That starts the displayed reply window. The partner can reply in English or Spanish without an account. Here, the pantry can take all seven cases of berries but only two of the four cases of deli meals.

<img src="docs/screenshots/reply.png" width="320" alt="Partner reply for the 8:30 AM pickup with two cases of deli meals and seven cases of berries selected.">

### 3. The coordinator confirms the placement

The two unclaimed deli cases become available for other partners as soon as the reply arrives. The coordinator confirms pickup and receiving space with the pantry, checks the order in Primarius and releases the nine accepted cases to the warehouse. **Today** opens the next offer.

<img src="docs/screenshots/review.png" width="520" alt="Coordinator review shows nine accepted cases, two returned to planning, and the final Primarius confirmation button.">

### 4. Warehouse staff stage the additional cases

The original 70 cases for order **SO900596** have already been picked. The **Warehouse sheet** lists the additions in rack order. Staff pull **two cases from C-15-3** and **seven from C-17-3**, then record staged, collected or delivered, or an explained warehouse exception. Completed lines stay out of later printouts so they are not pulled twice. These are local coordination records and never update Primarius or inventory.

![Warehouse sheet for SO900596 with pallet IDs, rack locations, accepted quantities and staff checks for both items.](docs/screenshots/warehouse.png)

## When plans change

Click the time in the header to set the plan to **current Houston time**, move it by 30 minutes or type a time. **Follow Houston time automatically** keeps it running. The plan date stays tied to the export.

Use **⌘Z** or **Ctrl+Z** to undo up to 60 actions. Add **Shift** to redo. Inside a text field the shortcuts edit the text. Undo can reopen an offer or remove a completed pull from the record. Check with the partner or warehouse if messages went out or food already moved. History lasts until the server restarts or the source files change outside ClaimFresh.

- **No reply by the deadline.** The partner page stops accepting a reply. The coordinator can release the held cases or extend the window only after notifying the partner, when the trip still permits it.
- **Staff need to call partners.** The printable call list separates waiting offers from drafts and leaves room to record replies. Staff can also open a draft in their email or text app and choose the recipient.
- **A new export arrives.** Staff compare arrivals and orders entered during the day with new export records. They can keep an entry that is still missing or match it to its Primarius record so it counts once. ClaimFresh flags conflicts before staff apply the plan.
- **A reply arrives by phone, text or email.** Staff can record a placement directly or paste a written reply and check the quantities before saving.
- **A truck brings unexpected food or a new order comes in.** Staff can enter the change between exports. ClaimFresh updates the proposed placements.
- **A partner’s capacity changes.** Staff can review response history and adjust limits. Existing offers and confirmed quantities stay in place.

## Working across shifts

Search `status:unplaced` for food that still needs a home. In **Tools → Morning summary**, select **Distribution gaps** to find pallets that need to move early or have no matching trip. Open **Order comments** to see possible food matches and requests the warehouse may already have handled.

Staff on the same server can see saved replies and approvals. ClaimFresh flags conflicting edits and keeps unsent drafts off the warehouse sheet. For a shift without a connection, download **Tools → Offline desk**, record the manual send and reply, then export the decisions CSV. Back online, choose **Load decisions** to review quantities and conflicts before importing. The CSV records the send channel and reply deadline for any sent or completed decision.

[Download the offline desk with synthetic records](docs/ClaimFresh-offline.html) and open the saved HTML file in a browser. For the current plan, download a fresh copy from Tools.

## Optional Claude assistance

Claude can interpret driver notes and partner replies, summarize an order comment, translate a draft, answer planning questions and suggest changes to partner limits. The local planner calculates quantities. Staff review changes before applying them. The core workflow and English and Spanish partner templates work without an API key.

## Before a pilot

ClaimFresh reads [CSV exports](data/README.md) and stores placement records on the server. It does not write to Primarius, change Samsara routes or send messages. Partner links work on the coordinator’s computer by default. A pilot needs a [shared HTTPS host](rescue/HOSTING.md), an approved messaging channel and a staff procedure for resolving conflicting records.

[Operating guide](rescue/README.md) · [API setup and data sharing](rescue/README.md#turning-claude-on) · [Offer workflow](rescue/adaptive-offers.md)

Built by Meghanto Majumder for the [near-date food challenge](problems/1-near-date-food.md) at the Houston Claude Code Impact Lab, December 12, 2026.
