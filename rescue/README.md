# ClaimFresh

**Problem:** Near-date food
**Built at:** Houston Claude Code Impact Lab, December 12, 2026

## In one line

For the Retail Sourcing Coordinator: each morning it identifies pallets needing prompt review, proposes partners who could hand that food out in time, and runs staff-approved offers. A partner can say yes or no on one page, and the plan recalculates when circumstances change.

## Who it's for

The **Retail Sourcing Coordinator** at Montgomery County Food Bank.

Bread, produce and deli food can't wait for the ordering portal, where orders are processed 48 hours before delivery. Today that food moves by what staff happen to know: who is open, who has a cooler, who is already coming to the dock. Each "no" means another phone call and starting the search again.

With this, the coordinator opens one page after the morning export. The urgent pallets are ranked, each has a proposed home with the reason, and each offer is one click to approve. When a partner declines or takes less, the leftover food goes back into the plan without anyone redoing the search.

## What it does

1. **What needs to move.** Reads the warehouse pallet export and lists pallets inside the planning window, counting only cases not already promised to an order. It explains the planning-date source and keeps pallets past that cutoff off the plan. A planning cutoff is never a food-safety determination.
2. **Who can take it.** Matches every urgent pallet to partners who hand out food in time and have the right storage. Food for a distribution today only rides a trip that already exists: a partner's planned pickup at the dock, or a food bank truck already going there. It has to arrive an hour before the doors open, and travel time comes from how far the partner is from the warehouse. Food for tomorrow can also wait for the partner's own pickup tomorrow morning. All pallets are planned together, so a partner's limited room goes to the food that most needs it.
3. **The offer.** Staff approve a proposed offer, choose a contact channel, send the reviewed draft outside ClaimFresh, then record that send. Only then does the reply window start. The partner opens the link and accepts all, accepts fewer cases, or declines. No account, no phone call. The page says how the food travels and how many pounds it is, so a partner who has to drive in knows that before saying yes. A partner who accepted can change the answer until the answer time, and take more only where food is still free. Once staff have checked Primarius the answer is final and the partner calls.
4. **When someone says no.** Declined or leftover cases go straight back into the plan for other partners. No partner is asked twice in a day.
5. **Trucks rolling in.** The coordinator decides as each retail truck comes back with store food. The app lists the store-pickup trucks due today and what the same stores usually give. When a truck rolls in, its short-life food joins the plan at once, and only trips that leave after it arrived can carry it: usually tomorrow's trucks, which have to be staged before they start moving at 6 AM. Staff can also paste a driver's note about anything else on its way.
6. **Orders rolling in, and planning that keeps going.** Every partner order is a trip food can ride. When a new export lands in the data folder, the app reads it and redoes the plan without a restart. Between exports, staff record an order as it comes in, and the app says how many more cases found a home. "Follow the clock" keeps the time current, so truck runs drop out of the plan as they leave.
7. **Warehouse sheet.** Print confirmed quantities in rack order, then record staged, collected or delivered, or an explained warehouse exception. Recorded pulls are excluded from later printouts. These local notes never alter Primarius, inventory or accepted quantities. A separate loading checklist and partner call list are also available.
8. **What we have learned.** A running record of how each partner answered. The partner list says "nobody knows" for many partners' same-day capacity; each answer fills that in.

Nothing is sent and nothing is written to Primarius. Staff approve each offer, send each message themselves, and check Primarius before food leaves.

Reply windows are bounded by the scheduled handoff. When a window closes, the partner page no longer accepts a reply. Staff can release the hold or extend it after notifying the partner, only if the plan still permits it. [The adaptive reply window spec](adaptive-offers.md) gives the underlying timing policy.

## How to try it

You need Python 3. Nothing to install for the main app.

1. Open a terminal in this repo's top folder.
2. Run `python3 rescue/app.py`
3. Open <http://localhost:8765> in a browser.

### Run the morning

1. Open **Loading checks** from **Today**. Start with committed cases. Check the actual label and condition and verify substitutions in Primarius. Initial the printed sheet. A staff date correction can shorten a cutoff. A frozen pallet without a recorded label date requires a corrected export before it can be offered.
2. In **Inventory**, expand a product to see pallet details. The supplied export has no split flag. Select **Require whole pallet** only when staff confirm that handling restriction. A pallet with committed cases or insufficient partner capacity stays unplaced. Review existing holds before changing the rule.
3. In **Today**, search by partner, food, pallet or rack. Review the trip, storage and proposed quantities. Expand **Order differences** when the add-on is linked to an order. Approve the draft, choose the contact channel, send it outside ClaimFresh, and click **I sent this offer** to start the shown reply window. The reply link runs on this computer only.
4. Open the partner page, select quantities and reply. For a whole pallet the partner can take all or none. After a partial acceptance, check where the balance went. Record pickup and receiving checks, verify Primarius, then confirm. A late reply is rejected. Staff can release the hold or, after notifying the partner, extend a feasible deadline.
5. Print the **Warehouse sheet**. Its **Call list** separates overdue replies, pending replies and drafts. Record any phone decisions in the app. After a pull, save a staged, completed or exception outcome. Completed or otherwise recorded rows stay off a reprint to prevent duplicate pulling.

### Refresh the exports

Use synthetic records only. In **Tools → Update exports**, choose inventory, partners, distribution calendar, orders and delivery sheets. Include order lines to flag possible warehouse additions, store pickups for the arrival forecast, or both. The browser identifies files by header and strips unused columns before upload. Supply the inventory date if the latest receipt does not match the planning day. Check counts and conflicts before applying. **Review original sample** previews a return to the startup files with the same safeguards.

Previewing leaves the active plan alone. Applying saves a new local CSV folder next to the state file and remembers it on restart. The original exports remain intact. Keep the state file and its active folder together. **Reset day** clears local decisions and keeps the selected exports.

For each local arrival or order, verify the record in Primarius. If it is absent, choose **Keep local entry**. If the same shipment or order has appeared, select its new export ID. Arrival candidates share category, storage and case count. Order candidates share partner, date and pickup or delivery type. These similarities alone cannot establish a match. Check the exports again, then apply. Each export record can replace only one local entry.

If an entry was split across records, has a conflicting reservation or has no suitable match, close the preview and reconcile it with staff. Keep existing placements intact. For a new day, start with a separate state file, for example `python3 rescue/app.py --state /tmp/claimfresh-next-day.json --port 8784`. Keep the old state until outstanding placements have been reconciled.

Run all checks from the project root with `python3 -m unittest discover -s rescue`. Use `rescue/.venv/bin/python` in place of `python3` to include the offline Anthropic SDK check.

### Review and hand off a shift

On **Today**, search by order number, partner, food, storage or rack. For example, `order:SO900430` opens a freezer conflict for nine picked cases. Only orders requested for the planning day appear in order search. Driver windows and checkout preferences are shown together for context. A time difference alone does not block the order.

Open **Loading checks** to assign initials and save a follow-up. Frozen cases released or picked despite a freezer restriction block add-ons to that order until staff verify the outcome. Blank release quantities require review without implying that anything was picked. Include the order lines export with storage and quantity columns to enable those checks.

Record the action taken and check the verification box before marking a review resolved. A change to the underlying evidence reopens the review. Reopening an order hold also hides its confirmed add-ons from the pull sheet while staff investigate. Committed pallet counts do not identify a particular order. Verify that link in Primarius. Use **Open checks CSV** for the outstanding list or **Warehouse print view** for a paper copy.

Open **Tools → Morning summary → Distribution gaps** to find food whose last matching distribution falls before its cutoff or has no match. This view uses the current planning window, staff date adjustments and the same trip and storage checks as Today. It excludes cases on orders, held for partners or already placed. Staff still verify capacity. **Mobile markets** lists upcoming events to discuss with Programs.

**Order comments** matches bread, milk and produce requests in English or Spanish. Clear the matches filter to see other comments. A confirmed order, placeholder or warehouse addition calls for checking the original order. A blank line result leaves the outcome unknown. Freezer restrictions in the loaded order comments exclude frozen proposals for that partner until the source is reviewed and corrected.

**Download decisions** includes a blank row per proposed pallet and records of previous decisions. Keep IDs and offered counts intact. For each partner, fill every proposed row with the same status and initials in `read_by`. For `accepted`, enter accepted cases per line, including zero for declined items. Use `declined` if the partner takes nothing. Use `confirmed` only after staff have verified transport and receiving and entered 1 in both check columns. Every status after `draft` also needs its actual `sent_channel` and the shown `respond_by` deadline. Leave untouched proposals blank. **Load decisions** previews changes and skips existing or mismatched offers. Review skipped rows manually.

**Offline desk** works from a saved HTML file. It stores changes in that browser when storage is available. Export the decisions CSV before closing or moving computers. Import it on the same plan. Keep a copy until the shared desk shows the saved decisions. See [shared server setup](HOSTING.md) for sign-in and storage.

### Ask about the plan

Choose **Ask about the plan** in the staff header or **Ask why this partner** on a proposal. Try these questions on a fresh sample day.

- “What needs my attention first?” checks pending replies and proposed deadlines.
- “What if partners cannot make extra trips today?” reruns the planner and reports the proposed cases that depend on that assumption. These are proposals, not accepted food.
- “What if P-040 declines?” releases that partner's pending offer in a private copy and checks the alternatives. Other holds remain in place.
- “Why PID487623?” shows the pallet's timing, storage and proposed recipients.

With Claude enabled, try “What if P-040 loses refrigeration, can take only 3 cases total and must leave the dock by 8:45 AM?” or “Could we place 20 cases of dry bread, 25 lb each, arriving at 2 PM with one day left?” Include the units and check the assumptions in the answer. A case limit simulates a partial acceptance, taking the most urgent proposed lines first. The app then replans the rest. It does not save temporary constraints.

Questions are independent. The app flags an answer when the plan changes. No question can approve an offer, change the plan or communicate with a partner. Use only synthetic operational details and IDs. Leave keys, names and contact details out of all free text.

### Turning Claude on

ClaimFresh runs locally without credentials. To enable Claude, use an [Anthropic API key](https://platform.claude.com/keys/api-keys) from the food bank’s approved workspace. The server needs Python and the Anthropic SDK. Staff can use the browser without signing in to Claude.

**Install once** from the repository root.

```sh
python3 -m venv rescue/.venv
rescue/.venv/bin/python -m pip install anthropic
```

**On a server**, configure the service to receive `ANTHROPIC_API_KEY` from its secret manager. Restart the service with the following command.

```sh
rescue/.venv/bin/python rescue/app.py
```

**For a local test**, run this instead and paste the key at the hidden prompt. The key lasts for that run only. Keep it out of shell commands, project files and browser forms.

```sh
rescue/.venv/bin/python rescue/app.py --ask-key
```

**Check the connection.** Open [ClaimFresh](http://localhost:8765), select **Ask Claude** and enter “Morning briefing”. A **Claude** source on the answer confirms a successful request. **Local planner** means the local rules answered. Check the diagnostic if the request failed.

If your organization uses an organization-wide key, set `RESCUE_WORKSPACE_ID` to the approved workspace ID. To change the model, set `RESCUE_CLAUDE_MODEL` before starting the server.

For plan questions, Claude receives the question and the fixed instructions for choosing a tool. Inventory, offers, links and partner records stay local. The separate intake and reply tools send the text staff submit and relevant category or offer-line details. Review the interpreted quantities before recording a reply. A cancelled preview leaves the offer unchanged.

With an API key, **Summarize with Claude** sends the selected order comment and **Translate with Claude** sends the selected English draft. Both actions require a click. Check the wording, units and quantities against the original. English and Spanish templates also work without a key.

## What's real and what's faked

**Works today:**

- Reads the exports and ranks urgent pallets, net of cases already on orders.
- Plans all pallets together under each partner's limits, and shows how that compares with placing one pallet at a time.
- The full offer loop: approve, staff-recorded send, deadline-bound partner answer, plan redone, staff confirmation, warehouse outcome.
- Incoming food reported by staff joins the plan.
- Automated checks cover the planner, offers, scenario comparisons, review of pasted replies, stale answers and the optional SDK request using a simulated response.

**Faked or stubbed for the demo:**

- **Staff send messages.** ClaimFresh records the channel and deadline but does not send or prove delivery. Partner links open on the same computer by default. External access requires an approved host.
- **Claude is optional.** Automated tests exercise the SDK with a simulated response. Verify the server’s key with a planning question before a pilot.
- **The per-item limit is our assumption:** at most 6 lb of any one item per household. Storage on file and the 20 lb ceiling are firm.
- **Miles are estimated.** The sample has no distances. `zip_miles.csv` holds our estimate of road miles from the warehouse (1 Food for Life Way, Conroe 77385) to each ZIP code, from 5 to 42 miles. Staff told us the real range is 5 to 48. Staff should correct the file.
- **Other timing figures are our assumptions:** 40 mph, the dock opens at 8:00, and a partner gets up to 90 minutes to answer. A delivery that is not on a sheet yet is assumed to leave at 6 AM and arrive by noon. Unloading at an earlier stop is assumed to take 20 minutes. A partner's own vehicle is assumed to load in 15 minutes, like a truck.
- **What a retail truck brings is an estimate:** what the same stores gave on the same weekday in the one-week pickup log. Staff would correct it at the dock.
- **Trucks.** When a partner has a delivery today, the app says "ask dispatch if there is room." It doesn't know truck space.
- **The next export.** Use Update exports for reconciliation. Staff check suggested matches before replacing local records.
- **No orders arrive during the sample day.** Every order in the sample was placed before Dec 11, so the demo adds one by hand.
- **Planning time.** Click the header clock to use the current Houston time once, follow it continuously, enter a time or move 30 minutes in either direction. Manual changes pause the clock. The export still determines the planning day. Undo and redo apply to clock changes, offers, replies, warehouse work, imports and resets. Automatic ticks do not use a history slot. The server retains up to 60 recent edits in memory. The offline file keeps its own undo history until the page closes or reloads.
- The sample's "can take a same-day offer" field is invented, as the organizers note.

## Rules from food bank staff (December 12)

- **Food bank trucks add no same-day trips.** Trucks are the limit. A partner's own extra trip to the dock the same day can happen. Staff do not call partners to ask today, because they are understaffed. The offer link stands in for that call.
- **Trucks start moving at 6 AM and take 15 minutes to load.**
- **A truck serves at most two big partners, then comes back.** So trucks return often, and each run leaves at the time marked on its sheet. A run that has left takes nothing more.
- **Food is dropped at least an hour before a distribution starts.**
- **Partners are 5 to 48 miles from the warehouse**, so travel time matters.
- **A household can take about 15 to 20 lb of fresh food.** The plan fills every partner to 15 lb per expected household first, and goes up to 20 only for food that would otherwise have no home. The slider on the plan page moves the ceiling.
- **The coordinator decides as retail trucks roll in** with store food.
- Partner capacity rarely fills, and retail food is the bigger unknown.
- **Planning cutoffs are hard.** When a pallet has a label date and its category matches a Houston Food Bank donation-guideline rule, ClaimFresh uses that rule as the planning cutoff. For example, bread is eligible through two days after its label date, while milk, eggs and deli food must be at least four days before it and cheese at least two days before it. Rules stated in months use calendar months, not a fixed day count. This is an operational planning rule. It does not establish food safety, quality, or acceptance by any organization. When no matching rule exists but the export has a label date, the app provisionally uses the label date. When the export lacks a label date, it provisionally estimates from the date on record and category. Both provisional cases are flagged for staff review. A sorted box retains its original date on record. Staff can only shorten a cutoff after inspecting food. A pallet past its planning cutoff stays off the plan.

**What the sample says about truck times.** The delivery sheets give each delivery a two-hour window (7 to 9, 8 to 10, 9 to 11 or 10 to 12) and nothing else: no stop order and no truck number. We read the start of the window as the run's departure time, and a handwritten "Moved to 1pm" as a new departure. The sheets fit the two-partner rule: of 36 runs (same driver, day and window), 33 have one or two partners and 3 have three. A truck's arrival is its departure plus the drive, plus 35 minutes for each nearer partner on the same run. Store pickups are all marked "afternoon", with no time, so retail food rolls in after the morning's deliveries.

Two switches on the plan page show what each transport assumption costs. "Partners may collect at the dock on a later morning" applies only to partners who collect their own orders. "Partners may make an extra trip today" applies only to partners with their own vehicle and ranks below every planned trip.

Can the dock load unplanned partner pickups when it is understaffed? In the sample morning plan, turning off extra partner trips reduces proposed placements from 431 to 397 cases after reallocation.

## Planning dates and staff review

ClaimFresh uses the Houston Food Bank donation-guideline categories and label-date windows as the operative planning cutoff where both are present. The guideline is not a safety determination and is not a prediction that another food bank will accept a pallet. Food-safety, condition, capacity and final placement remain staff decisions.

The app clearly marks the date source for every planned pallet:

- **Guideline match:** category and export label date support a guideline planning cutoff.
- **Label-only provisional:** a label exists but no guideline category matches. The label date is used until staff provide a rule.
- **Category-estimate provisional:** the export has no label date, so the date on record and category estimate are used until staff check it.

An inspected pallet can receive an earlier cutoff. For a range such as four to six days before the code date, the planner uses the last eligible day, four days before the code date. Month-based rules use calendar months. If an existing offer includes a pallet past cutoff, the app blocks replies and confirmation. Withdraw the offer to release the other cases for replanning.

## Known holes, and what the app does about each

1. **The baseline is not "nothing."** Staff already place short-life food by phone and at mobile markets, and nobody has measured how much. The app makes no claim about pounds saved. "Placed another way" records what staff place themselves, so the food bank would get its first count of what each route moves.
2. **Trips are the real limit.** The app distinguishes food that can ride a scheduled pickup, delivery or mobile-market drop from food that depends on a partner drive-in. Proposed cases are not acceptances. Staff do not call partners today, so actual acceptance rates are unknown. The app shows the unplaced food and the limiting reason.
3. **The same-day column is invented in the sample**, so it is only a small tiebreak. An explicit "no" is the one value that rules a partner out. Real knowledge comes from the answers the app records.
4. **Missing labels need staff review.** A provisional category estimate is used only where the export has no label date. ClaimFresh flags those pallets and lets staff bring the cutoff in after inspecting the food. It never extends a planning cutoff.
5. **Early distributions.** An earlier version planned about 1,600 lb for 9 and 10 AM distributions the food could not have reached. The one-hour rule and travel time now exclude them.
6. **Food arriving later in the day.** Timing is per pallet. Food that rolls in at 3 PM is only offered for trips that leave after it arrives: a later truck, a later pickup, or a mobile market drop.

**One honest finding.** The model can compare joint allocation with a pallet-by-pallet baseline. Any displayed difference is a result on the synthetic snapshot, not evidence of food rescued in operation.

**Data:** the organizers' made-up files in `data/`: `p1_inventory_on_hand.csv`, `shared_partners.csv`, `shared_distribution_calendar.csv`, `p3_orders.csv` and `p3_delivery_sheets.csv`. Partner and store IDs only, no names of people.

## How it works

`engine.py` holds the rules. It scores each pallet-and-partner pair (a trip that already exists and that the food can ride counts most, then how soon the partner hands food out) and solves all pallets at once as a min-cost flow, where the shortest-dated food always wins a contested slot. `app.py` is a small web server that keeps offers and replies in its own file, `state.json`. The two pages in `static/` are the staff view and the partner's page.

Both pages use the Civic Console design in `../design/` (rules in `design/README.md`). The server hands out that folder's stylesheet and pictograms at `/design/`, so run the app from this repo with the `design/` folder beside `rescue/`. Pictograms are OpenMoji, CC BY-SA 4.0, credited at the foot of each page. The staff page puts what is happening on the left and what the coordinator decides on the right, with offers ordered by the last time a decision can still work. The timeline from the design mockup is not built.

The partner's page has an English and Spanish switch. Staff can also switch the coordinator desk language. These translations have not been checked by food bank staff, and food names and staff-entered notes stay in their original language. The page shows a call button when the coordinator's office line is set: `RESCUE_COORDINATOR_PHONE="..." python3 rescue/app.py`. Without it the page shows a sentence and no number.

Claude helped build the tool and can interpret a driver's note, a pasted reply or a coordinator's question. For plan questions, `advisor.py` validates the chosen operation and `scenarios.py` computes the answer using the local planner. The model has no write operations.

## What the food bank would need to use this

- **The morning exports:** the Primarius pallet list, the partner list, the Airtable distribution calendar, and the day's orders and delivery sheets.
- **Who runs it:** the Retail Sourcing Coordinator, after the morning export and again when food arrives.
- **A place to host it** that partners can reach, and a staff decision on how offers go out: email, text, or both.
- **The coordinator's office line** for the partner page's call button, and a **staff review of the Spanish wording** before any partner sees it.
- **Staff answers** to replace our assumptions, mainly how much a household takes and which partners will collect on short notice.
- **Staff still decide:** every offer, every food safety call, and the Primarius check before food leaves.

## What we'd build next

1. **Host the partner page and send offers by text**, each one approved by staff, so the "yes without a phone call" works outside the demo.
2. **Test reconciliation with staff**, especially split shipments and partial orders.

## Team

- Meghanto Majumder
