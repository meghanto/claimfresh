# ClaimFresh

ClaimFresh helps Montgomery County Food Bank’s Retail Sourcing Coordinator find partners who can distribute near-date food in time. It checks upcoming pickups and deliveries first, so staff can add food to a trip that’s already scheduled.

The coordinator reviews each offer, records the partner’s answer and gives the warehouse a printable pick list. Staff make the final decisions about food condition, capacity and placement.

## How ClaimFresh recommends an offer

ClaimFresh subtracts cases already committed to orders and prioritizes pallets approaching their cutoff. It checks each partner’s storage, distribution schedule and household capacity, along with loading and travel time.

When a product and label date match the [Houston Food Bank donation guidelines](p1-extras/docs/hfb_donation_guidelines.md), the guideline sets the cutoff. If the date is missing or the category has no matching rule, ClaimFresh flags the estimate for staff review. Pallets past cutoff stay out of offers.

**Loading checks** puts today’s order conflicts and committed pallets at or past cutoff first. Staff can assign a follow-up, record what they verified in Primarius and print or download open checks. Resolving a check leaves inventory and cutoffs unchanged. Frozen food without a recorded label date stays out of offers.

Use the search box on **Today** to find an order, partner, food or pallet. Type `rack:C-15-3` to find offers at a rack or `status:unplaced` to find food that still needs a home. Open a result to review it without leaving the queue.

## From offer to warehouse

The screenshots use synthetic records and follow one pickup through all four steps.

### 1. The coordinator reviews a proposed add-on

**Today** shows why a Conroe pantry is a candidate for four cases of deli meals and seven cases of berries. The pantry has a cooler, collects its order at 8:30 AM and distributes food at 1 PM. The **Verify rule** flag tells staff to check the berries’ product and date before approving the draft. Staff choose how to share the offer.

![Today shows P-040 selected in the queue, the 11-case add-on in the center, and the pickup, storage and date checks on the right.](docs/screenshots/today.png)

### 2. The partner chooses how much to take

The partner can reply in English or Spanish without an account. Here, the pantry can take all seven cases of berries but only two of the four cases of deli meals.

<img src="docs/screenshots/reply.png" width="320" alt="Partner reply for the 8:30 AM pickup with two cases of deli meals and seven cases of berries selected.">

### 3. The coordinator confirms the placement

The two unclaimed deli cases become available for other partners as soon as the reply arrives. The coordinator confirms pickup and receiving space with the pantry, checks the order in Primarius and releases the nine accepted cases to the warehouse. **Today** opens the next offer.

<img src="docs/screenshots/review.png" width="520" alt="Coordinator review shows nine accepted cases, two returned to planning, and the final Primarius confirmation button.">

### 4. Warehouse staff stage the additional cases

The original 70 cases for order **SO900596** have already been picked. The **Warehouse sheet** lists the additions in rack order. Staff pull **two cases from C-15-3** and **seven from C-17-3**, then check off each line as they stage it for the pantry.

![Warehouse sheet for SO900596 with pallet IDs, rack locations, accepted quantities and staff checks for both items.](docs/screenshots/warehouse.png)

## When plans change

- **No reply by the deadline.** The coordinator can close the link and release the held cases for other partners.
- **Staff need to call partners.** The printable call list separates waiting offers from drafts and leaves room to record replies. Staff can also open a draft in their email or text app and choose the recipient.
- **A new export arrives.** Staff compare arrivals and orders entered during the day with new export records. They can keep an entry that is still missing or match it to its Primarius record so it counts once. ClaimFresh flags conflicts before staff apply the plan.
- **A reply arrives by phone, text or email.** Staff can record a placement directly or paste a written reply and check the quantities before saving.
- **A truck brings unexpected food or a new order comes in.** Staff can enter the change between exports. ClaimFresh updates the proposed placements.
- **A partner’s capacity changes.** Staff can review response history and adjust limits. Existing offers and confirmed quantities stay in place.

## Working across shifts

Open **Tools → Morning summary** to see which cases still need a home. Select a count to inspect the pallets behind it. Distribution gaps highlights pallets that need to move early or have no matching trip. **Order comments** brings possible food matches to the top and flags requests the warehouse may already have handled.

Staff on the same server can see saved replies and approvals. ClaimFresh flags conflicting edits and keeps unsaved approvals off the warehouse sheet. For a shift without a connection, download **Tools → Offline desk**, record replies, then export the decisions CSV. Back online, choose **Load decisions** to review quantities and conflicts before importing.

[Download the offline desk with synthetic records](docs/ClaimFresh-offline.html) and open the saved HTML file in a browser. For the current plan, download a fresh copy from Tools.

## Optional Claude assistance

Claude can interpret driver notes and partner replies, answer questions about the plan and suggest changes to partner limits. The local planner calculates quantities. Staff review changes before applying them. The core workflow runs without an API key.

## Before a pilot

ClaimFresh reads [CSV exports](data/README.md) and stores placement records on the server. It does not write to Primarius, change Samsara routes or send messages. Partner links work on the coordinator’s computer by default. A pilot needs a [shared HTTPS host](rescue/HOSTING.md), an approved messaging channel and a staff procedure for resolving conflicting records.

[Operating guide](rescue/README.md) · [API setup and data sharing](rescue/README.md#turning-claude-on) · [Offer workflow](rescue/adaptive-offers.md)

Built by Meghanto Majumder for the [near-date food challenge](problems/1-near-date-food.md) at the Houston Claude Code Impact Lab, December 12, 2026.
