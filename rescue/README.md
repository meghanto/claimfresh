# ClaimFresh

**Problem:** Near-date food
**Built at:** Houston Claude Code Impact Lab, December 12, 2026

## In one line

For the Retail Sourcing Coordinator: each morning it identifies pallets needing prompt review, proposes partners who could hand that food out in time, and runs staff-approved offers. A partner can say yes or no on one page, and the plan recalculates when circumstances change.

## Who it's for

The **Retail Sourcing Coordinator** at Montgomery County Food Bank.

Bread, produce and deli food can't wait for the ordering portal, where orders are processed 48 hours before delivery. Today that food moves by what staff happen to know: who is open, who has a cooler, who is already coming to the dock. Each "no" means another phone call and starting the search again.

After the morning export, the coordinator reviews urgent pallets in Today. Where a trip and recipient fit, ClaimFresh suggests a quantity and explains the match. Reserving cases creates a draft. When a partner declines or takes less, the remaining cases go back into the plan.

## What it does

1. **What needs to move.** Reads the warehouse pallet export and lists pallets inside the planning window, counting only cases not already promised to an order. It explains the planning-date source and keeps pallets past that cutoff off the plan. A planning cutoff is never a food-safety determination.
2. **Who can take it.** Matches every urgent pallet to partners who hand out food in time and have the right storage. Food for a distribution today only rides a trip that already exists: a partner's planned pickup at the dock, or a food bank truck already going there. It has to arrive an hour before the doors open, and travel time comes from how far the partner is from the warehouse. Food for tomorrow can also wait for the partner's own pickup tomorrow morning. All pallets are planned together, so a partner's limited room goes to the food that most needs it.
3. **The offer.** Staff reserve the proposed cases, choose a contact channel, send the reviewed draft outside ClaimFresh, then record that send. Only then does the reply window start. The partner opens the link and accepts all, accepts fewer cases, or declines. No account, no phone call. The page says how the food travels and how many pounds it is, so a partner who has to drive in knows that before saying yes. A partner who accepted can change the answer until the answer time, and take more only where food is still free. Once staff have checked Primarius the answer is final and the partner calls.
4. **When someone says no.** Declined or leftover cases go straight back into the plan for other partners. No partner is asked twice in a day.
5. **Trucks rolling in.** The coordinator decides as each retail truck comes back with store food. The app lists the store-pickup trucks due today and what the same stores usually give. When a truck rolls in, its short-life food joins the plan at once, and only trips that leave after it arrived can carry it: usually tomorrow's trucks, which have to be staged before they start moving at 6 AM. Staff can also paste a driver's note about anything else on its way.
6. **Orders rolling in, and planning that keeps going.** Every partner order is a trip food can ride. When a new export lands in the data folder, the app reads it and redoes the plan without a restart. Between exports, staff record an order as it comes in, and the app says how many more cases found a home. "Follow the clock" keeps the time current, so truck runs drop out of the plan as they leave.
7. **Warehouse sheet.** Print confirmed quantities in rack order, then record staged, collected or delivered, or an explained warehouse exception. Recorded pulls are excluded from later printouts. These local notes never alter Primarius, inventory or accepted quantities. A separate loading checklist and partner call list are also available.
8. **What we have learned.** A running record of how each partner answered. The partner list says "nobody knows" for many partners' same-day capacity; each answer fills that in.

Nothing is sent and nothing is written to Primarius. In live mode, staff check the exact draft quantities and pallets in Primarius and initial that check before contacting a partner. The check is provisional for 15 minutes; changing the draft invalidates it. Staff send each message themselves and check Primarius again before confirming the placement.

Reply windows are bounded by the scheduled handoff. When a window closes, the partner page no longer accepts a reply. Staff can release the hold or extend it after notifying the partner, only if the plan still permits it. [The adaptive reply window spec](adaptive-offers.md) gives the underlying timing policy.

## How to try it

Use Python 3.10 or newer with the system time zone database. The main app uses the Python standard library.

1. Open a terminal in this repo's top folder.
2. Run `python3 rescue/app.py`
3. Open <http://localhost:8765> in a browser.

This starts **Planning**, a simulation with simulated partner responses. To start a separate live desk, run `python3 rescue/app.py --live --port 8766` and open <http://localhost:8766>. Live uses `rescue/live-state.json` by default and cannot reuse a planning state file. It follows the Houston clock; `--today` and manual day reset are unavailable. Use synthetic records while evaluating either mode.

### Run the morning

1. Open **Loading checks** from **Today**. Start with committed cases. Check the actual label and condition and verify substitutions in Primarius. Initial the printed sheet. A staff date correction can shorten a cutoff. A frozen pallet without a recorded label date requires a corrected export before it can be offered.
2. In **Inventory**, expand a product to see pallet details. The supplied export has no split flag. Select **Require whole pallet** only when staff confirm that handling restriction. A pallet with committed cases or insufficient partner capacity stays unplaced. Review existing holds before changing the rule.
3. In **Today**, search by partner, food, pallet or rack. Review the trip, storage and proposed quantities. Expand **Order differences** when the add-on is linked to an order. Select **Reserve _N_ cases** to prepare the draft. In live mode, check the exact quantities and pallets in Primarius and initial the check before contact. It lasts 15 minutes and a draft change invalidates it. Choose the contact channel, send the reviewed draft outside ClaimFresh, then select **I sent this offer** to start the shown reply window. The reply link runs on this computer only.
4. Open the partner page, select quantities and reply. For a whole pallet the partner can take all or none. After a partial acceptance, check where the balance went. Check pickup and receiving space, select **Save checks**, verify Primarius, then select **Confirm pickup** or **Confirm delivery**. A late reply is rejected. Staff can release the hold or, after notifying the partner, extend a feasible deadline.
5. Open **Warehouse** for the rack-order pull sheet. In **More**, **Call list** separates overdue replies, pending replies and drafts. Record any phone decisions in the app. After a pull, save a staged, completed or exception outcome. Completed or otherwise recorded rows stay off a reprint to prevent duplicate pulling.

### Refresh the exports

Use synthetic records only. In **More → Update exports**, choose inventory, partners, distribution calendar, orders and delivery sheets. Include order lines to flag possible warehouse additions, store pickups for the arrival forecast, or both. The browser identifies files by header and strips unused columns before upload. Supply the inventory date if the latest receipt does not match the planning day. Check counts and conflicts before applying. **Review original sample** previews a return to the startup files with the same safeguards. In Live, enter the Houston date and time on the Primarius inventory export. This staff-entered value is separate from the time the files were loaded. An older day or a future time blocks the import.

Previewing leaves the active plan alone. Applying saves a new local CSV folder next to the state file and remembers it on restart. The original exports remain intact. Keep the state file and its active folder together. The latest import time is when ClaimFresh imported the files, not the source data's timestamp. In planning, **Reset day** clears local decisions and keeps the selected exports. Live has no manual reset; if the exports are for the wrong day, actions are blocked until current exports are applied or a separate dated live state is started with current exports using `--data`.

For each local arrival or order, verify the record in Primarius. If it is absent, choose **Keep local entry**. If the same shipment or order has appeared, select its new export ID. Arrival candidates share category, storage and case count. Order candidates share partner, date and pickup or delivery type. These similarities alone cannot establish a match. Check the exports again, then apply. Each export record can replace only one local entry.

If an entry was split across records, has a conflicting reservation or has no suitable match, close the preview and reconcile it with staff. Keep existing placements intact. For a new live day, use a separate dated live state and current exports, for example `python3 rescue/app.py --live --state /tmp/claimfresh-live-next-day.json --data /path/to/current-exports --port 8784`. Keep the old state until outstanding placements have been reconciled.

Run all checks from the project root with `python3 -m unittest discover -s rescue`. Use `rescue/.venv/bin/python` in place of `python3` to include the offline Anthropic SDK check.

### Review and hand off a shift

On **Today**, search by order number, partner, food, storage or rack. For example, `order:SO900430` opens a freezer conflict for nine picked cases. Only orders requested for the planning day appear in order search. Driver windows and checkout preferences are shown together for context. A time difference alone does not block the order.

Open **Loading checks** to assign initials and save a follow-up. Frozen cases released or picked despite a freezer restriction block add-ons to that order until staff verify the outcome. Blank release quantities require review without implying that anything was picked. Include the order lines export with storage and quantity columns to enable those checks.

Record the action taken and check the verification box before marking a review resolved. A change to the underlying evidence reopens the review. Reopening an order hold also hides its confirmed add-ons from the pull sheet while staff investigate. Committed pallet counts do not identify a particular order. Verify that link in Primarius. Use **Open checks CSV** for the outstanding list or **Warehouse print view** for a paper copy.

Open **More → Morning summary → Distribution gaps** to find food whose last matching distribution falls before its cutoff or has no match. This view uses the current planning window, staff date adjustments and the same trip and storage checks as Today. It excludes cases on orders, held for partners or already placed. Staff still verify capacity. **Mobile markets** lists upcoming events to discuss with Programs.

**Order comments** matches bread, milk and produce requests in English or Spanish. Clear the matches filter to see other comments. A confirmed order, placeholder or warehouse addition calls for checking the original order. A blank line result leaves the outcome unknown. Freezer restrictions in the loaded order comments exclude frozen proposals for that partner until the source is reviewed and corrected.

In planning, **More → Download reports and decisions → Download decisions** includes a blank row per proposed pallet and records of previous decisions. Keep IDs and offered counts intact. For each partner, fill every proposed row with the same status and initials in `read_by`. For `accepted`, enter accepted cases per line, including zero for declined items. Use `declined` if the partner takes nothing. Use `confirmed` only after staff have verified transport and receiving and entered 1 in both check columns. Every status after `draft` also needs its actual `sent_channel` and the shown `respond_by` deadline. Leave untouched proposals blank. **Load decisions** previews changes and skips existing or mismatched offers. Review skipped rows manually. Live does not import offline decisions.

In planning, **Offline desk** works from a saved HTML file. It stores changes in that browser when storage is available. Export the decisions CSV before closing or moving computers. Import it on the same plan. Keep a copy until the shared desk shows the saved decisions. See [shared server setup](HOSTING.md) for sign-in and storage.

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

## What is implemented, and what remains a demo

ClaimFresh reads the supplied exports, subtracts cases already committed to orders, ranks near-date pallets, proposes feasible placements and records the full staff-reviewed offer loop. It recalculates after a partial reply, a staff-entered arrival or a new order. The warehouse sheet records actual handling without changing Primarius, inventory or accepted quantities.

The coordinator sends messages. ClaimFresh records the channel and deadline, then gives the partner a response page. By default that page is reachable only from the coordinator's computer. A shared HTTPS host is required for a live partner link. Claude is optional and cannot write to the plan.

The bundled data is synthetic. Distances, some travel and loading times, response windows, per-item household limits, same-day availability and retail-truck forecasts are planning assumptions. Confirm them before a pilot. The app does not claim pounds rescued or know truck capacity.

In planning, click the header clock to set the current Houston time once, follow it continuously, enter a planning time or move 30 minutes. The export determines the planning day. Undo and redo cover every action type, including simulated sends and replies, warehouse records, imports and resets. Automatic clock ticks do not use a history slot. The desk retains the last 60 edits in memory. The offline desk has its own temporary history. Live follows the Houston clock. Live undo cannot rewind external events; contact the partner or warehouse to reconcile them.

## Planning rules and staff review

- Food moves only on a scheduled pickup, delivery or approved partner pickup. Food needs to arrive one hour before a distribution. A run that has left cannot receive new food.
- Food bank trucks do not create new same-day trips. An extra partner pickup can be considered when the partner has its own vehicle and the plan permits it.
- The plan uses the Houston Food Bank donation-guideline window when both the category and label date match. It is a planning cutoff, not a food-safety determination or an acceptance guarantee.
- A label date without a matching guideline uses a provisional label-based cutoff. No label date uses a provisional category estimate. Both require staff review. Staff can shorten a cutoff after inspection. ClaimFresh does not extend it.
- Proposed cases are not accepted food. Staff verify capacity, condition, placement and Primarius before confirmation.

## System outline

`engine.py` jointly allocates eligible pallets across feasible partner trips. Earlier cutoffs take priority when slots compete. `app.py` hosts the desk and stores planning decisions in `state.json` and live decisions in a separate `live-state.json` by default. The staff and partner pages live in `static/`.

The partner page and staff desk offer English and Spanish. Food names and staff-entered notes remain in their original language. Food bank staff must review the Spanish before any live use.

## Pilot requirements

- Current morning exports from Primarius, the partner list, distribution calendar, orders and delivery sheets.
- A Retail Sourcing Coordinator who reviews offers as food arrives.
- A shared HTTPS host and approved email or text process for partner links.
- Confirmed operating assumptions for partner capacity, transport and short-notice pickups.
- Staff procedures for Primarius review, food-safety decisions and reconciling later exports.

## Team

- Meghanto Majumder
