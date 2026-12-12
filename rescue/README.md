# Same-Day Rescue

**Team:** [team name]
**Problem:** Near-date food
**Built at:** Houston Claude Code Impact Lab, December 12, 2026

## In one line

For the Retail Sourcing Coordinator: each morning it shows which pallets have to move in the next two days, proposes which partners could hand that food out in time, and runs the offers, so a partner says yes or no on one page and the plan redoes itself when someone says no.

## Who it's for

The **Retail Sourcing Coordinator** at Montgomery County Food Bank.

Bread, produce and deli food can't wait for the ordering portal, where orders are processed 48 hours before delivery. Today that food moves by what staff happen to know: who is open, who has a cooler, who is already coming to the dock. Each "no" means another phone call and starting the search again.

With this, the coordinator opens one page after the morning export. The urgent pallets are ranked, each has a proposed home with the reason, and each offer is one click to approve. When a partner declines or takes less, the leftover food goes back into the plan without anyone redoing the search.

## What it does

1. **What needs to move.** Reads the warehouse pallet export and lists pallets with two days or less, counting only cases not already promised to an order. It shows whether the cutoff comes from the label or from the date in the system plus the category shelf life, and keeps pallets past their cutoff off the plan.
2. **Who can take it.** Matches every urgent pallet to partners who hand out food in time and have the right storage. Food for a distribution today only rides a trip that already exists: a partner's planned pickup at the dock, or a food bank truck already going there. It has to arrive an hour before the doors open, and travel time comes from how far the partner is from the warehouse. Food for tomorrow can also wait for the partner's own pickup tomorrow morning. All pallets are planned together, so a partner's limited room goes to the food that most needs it.
3. **The offer.** Staff approve a proposed offer. The app drafts the message and a link. The partner opens the link and accepts all, accepts fewer cases, or declines. No account, no phone call. The page says how the food travels and how many pounds it is, so a partner who has to drive in knows that before saying yes. A partner who accepted can change the answer until the answer time, and take more only where food is still free. Once staff have checked Primarius the answer is final and the partner calls.
4. **When someone says no.** Declined or leftover cases go straight back into the plan for other partners. No partner is asked twice in a day.
5. **Trucks rolling in.** The coordinator decides as each retail truck comes back with store food. The app lists the store-pickup trucks due today and what the same stores usually give. When a truck rolls in, its short-life food joins the plan at once, and only trips that leave after it arrived can carry it: usually tomorrow's trucks, which have to be staged before they start moving at 6 AM. Staff can also paste a driver's note about anything else on its way.
6. **Orders rolling in, and planning that keeps going.** Every partner order is a trip food can ride. When a new export lands in the data folder, the app reads it and redoes the plan without a restart. Between exports, staff record an order as it comes in, and the app says how many more cases found a home. "Follow the clock" keeps the time current, so truck runs drop out of the plan as they leave.
7. **Warehouse sheet.** Accepted food, by partner and rack location, to print for warehouse leads.
8. **What we have learned.** A running record of how each partner answered. The partner list says "nobody knows" for many partners' same-day capacity; each answer fills that in.

Nothing is sent and nothing is written to Primarius. Staff approve each offer, send each message themselves, and check Primarius before food leaves.

The [adaptive reply window spec](adaptive-offers.md) proposes how to expire unanswered offers and leave time to ask another partner. Expiry is currently manual.

## How to try it

You need Python 3. Nothing to install for the main app.

1. Open a terminal in this repo's top folder.
2. Run `python3 rescue/app.py`
3. Open <http://localhost:8765> in a browser.

A path to follow:

1. **What needs to move:** 20 pallets, 614 free cases, on the sample morning of Friday, December 11. The plan proposes a home for 609 of them: 370 ride a trip already planned, and 239 need a partner to drive in (184 the same day, 55 on a later morning). The other 5 are listed as "No home yet", with the reason. These are offers, not acceptances.
2. **Plan and offers:** approve the first proposed offer. Open "Message to send" to see the draft.
3. Click **Open the partner's page**. Lower one amount and accept, or decline.
4. Back on the staff page, the offer shows the answer and the plan has been redone for what is left.
5. On an accepted offer, click **I checked Primarius**, then open **Warehouse sheet**.
6. **Food on its way:** paste `Driver E at S-11: extra bread today, about 12 trays, back at the dock by 1 pm`, read the note, and add it. It appears in the plan.
7. Set **Time now** to 3:00 PM and open **Trucks and orders**. Click "The truck has rolled in". 179 cases of bakery and deli join the plan and are spread over later trucks, pickups and partner drive-ins.
8. On **What needs to move**, use "Bring the date in" on a pallet with no label date, or "Placed another way" for food staff placed by phone.
9. **Start the day over** (top right) clears everything.

Run all checks from the project root with `python3 -m unittest discover -s rescue`. Use `rescue/.venv/bin/python` in place of `python3` to include the offline Anthropic SDK check.

### Ask about the plan

Choose **Ask about the plan** in the staff header or **Ask why this partner** on a proposal. Try these questions on a fresh sample day.

- “What needs my attention first?” checks pending replies and proposed deadlines.
- “What if partners cannot make extra trips today?” reruns the planner. At 7 AM on the sample day the proposal drops from 609 cases to 452. These are proposed quantities, not accepted food.
- “What if P-040 declines?” releases that partner's pending offer in a private copy and checks the alternatives. Other holds remain in place.
- “Why PID487623?” shows the pallet's timing, storage and proposed recipients.

With Claude enabled, try “What if P-040 loses refrigeration, can take only 3 cases total and must leave the dock by 8:45 AM?” or “Could we place 20 cases of dry bread, 25 lb each, arriving at 2 PM with one day left?” Include the units and check the assumptions in the answer. A case limit simulates a partial acceptance, taking the most urgent proposed lines first. The app then replans the rest. It does not save temporary constraints.

Questions are independent. The app flags an answer when the plan changes. No question can approve an offer, change the plan or communicate with a partner. Use only synthetic operational details and IDs. Leave keys, names and contact details out of all free text.

### Turning Claude on

The app works locally without a key. The suggested questions and common ID lookups use simple rules in local mode. For broader phrasing and incoming-food simulations, install the optional SDK once and start the server with the hidden key prompt. Stop any previous server on the same port first.

```
python3 -m venv rescue/.venv
rescue/.venv/bin/pip install anthropic
rescue/.venv/bin/python rescue/app.py --ask-key
```

Enter the key only at the terminal prompt. The app keeps it in the server process for this run. If the environment already supplies `ANTHROPIC_API_KEY`, omit `--ask-key`. Set `RESCUE_CLAUDE_MODEL` to override the model.

Choose a personal [Developer API key](https://platform.claude.com/keys/api-keys) scoped to one workspace in the organization with your credits. If you already have an organization-wide key, supply the **workspace ID** from Console along with it. For example, run `RESCUE_WORKSPACE_ID=wrkspc_YOUR_ID rescue/.venv/bin/python rescue/app.py --ask-key`. [Anthropic explains the workspace header](https://platform.claude.com/docs/en/manage-claude/api-keys#select-a-workspace).

On a machine with Claude Code and an existing `claude-use` Console profile, run `python3 rescue/app.py --claude-console` instead. This uses the profile's own API billing and requires no copied key. Only use one server per state file. Stop the previous server before switching modes. To try an isolated demo, add `--port 8782 --state /tmp/rescue-console-demo.json`.

To remember this choice locally, create the empty marker `rescue/.use-claude-console`. Then `python3 rescue/app.py` uses that profile. Git ignores the marker. Remove it to return to the SDK or offline default. An explicit `--ask-key` takes precedence for that run.

The header distinguishes configured credentials, a successful request and a failed request with local fallback. Ask a plan question to test the connection. Check the source on the answer. If the API rejects a request, the app shows a short diagnostic without the raw provider response. The app never switches billing profiles automatically.

For plan questions, Claude receives the question and the fixed instructions for choosing a tool. Inventory, offers, links and partner records stay local. The separate intake and reply tools send the text staff submit and relevant category or offer-line details. Review the interpreted quantities before recording a reply. A cancelled preview leaves the offer unchanged.

## What's real and what's faked

**Works today:**

- Reads the exports and ranks urgent pallets, net of cases already on orders.
- Plans all pallets together under each partner's limits, and shows how that compares with placing one pallet at a time.
- The full offer loop: approve, draft, partner answers, plan redone, staff confirm, warehouse sheet.
- Incoming food reported by staff joins the plan.
- Automated checks cover the planner, offers, scenario comparisons, review of pasted replies, stale answers and the optional SDK request using a simulated response.

**Faked or stubbed for the demo:**

- **Nothing is sent.** The app drafts the message; staff would send it. The partner's page runs on the same computer, so a real partner couldn't open the link yet. That needs hosting.
- **Claude is optional.** The Console profile was tested live with a planning question and an intake note. Direct SDK tests use a simulated response. The original direct API session returned HTTP 400 and fell back to rules.
- **The per-item limit is our assumption:** at most 6 lb of any one item per household. Storage on file and the 20 lb ceiling are firm.
- **Miles are estimated.** The sample has no distances. `zip_miles.csv` holds our estimate of road miles from the warehouse (1 Food for Life Way, Conroe 77385) to each ZIP code, from 5 to 42 miles. Staff told us the real range is 5 to 48. Staff should correct the file.
- **Other timing figures are our assumptions:** 40 mph, the dock opens at 8:00, and a partner gets up to 90 minutes to answer. A delivery that is not on a sheet yet is assumed to leave at 6 AM and arrive by noon. Unloading at an earlier stop is assumed to take 20 minutes. A partner's own vehicle is assumed to load in 15 minutes, like a truck.
- **What a retail truck brings is an estimate:** what the same stores gave on the same weekday in the one-week pickup log. Staff would correct it at the dock.
- **Trucks.** When a partner has a delivery today, the app says "ask dispatch if there is room." It doesn't know truck space.
- **The next export.** The app reloads a changed export on its own, but it does not match it against food or orders staff recorded by hand. Staff remove those so nothing is counted twice.
- **No orders arrive during the sample day.** Every order in the sample was placed before Dec 11, so the demo adds one by hand.
- **The day is the sample's:** Friday, December 11. The time is whatever "Time now" is set to; a real version would use the clock.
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
- **Date cutoffs are hard.** Food does not go out past its cutoff, even if it looks fine. The cutoff is the date the pallet was put into the system plus the shelf life for its category. The app applies it. A recorded label date is the cutoff where there is one (our assumption). The rule covers the rest, counting from the donation date on record, which is the date in the system. A sorted box keeps its original donation date, so it counts from that date and not from the day it was sorted. A staff look at a pallet can bring its date in, never push it out, and a past-date pallet stays off the plan. **The shelf lives in `rescue/shelf_life.csv` are placeholders:** medians of the sample export's own estimates, because the sample has no fixed shelf life per category to read back (assorted bread 2 to 5 days, gallon milk 6 to 13). Staff need to supply the category table. Every number in this README moves when they do: by the export's own estimates the list would be 24 pallets and 758 cases.

**What the sample says about truck times.** The delivery sheets give each delivery a two-hour window (7 to 9, 8 to 10, 9 to 11 or 10 to 12) and nothing else: no stop order and no truck number. We read the start of the window as the run's departure time, and a handwritten "Moved to 1pm" as a new departure. The sheets fit the two-partner rule: of 36 runs (same driver, day and window), 33 have one or two partners and 3 have three. A truck's arrival is its departure plus the drive, plus 35 minutes for each nearer partner on the same run. Store pickups are all marked "afternoon", with no time, so retail food rolls in after the morning's deliveries.

Two switches on the plan page show what each rule costs. "Partners may collect at the dock on a later morning" is on: it only applies to partners who collect their own orders. "Partners may make an extra trip today" is on, following the staff fact: it only applies to partners with their own vehicle, and it ranks below every planned trip. With it off, the plan places 452 of 614 cases.

**Not yet asked:** can the dock load unplanned partner pickups when it is understaffed? If not, the 184 same-day drive-in cases have nobody to hand them over.

## Spoiled and past-date food: what the offered guidelines say

Two Houston Food Bank documents were offered during the day. We read both from the PDFs.

- **Date-label one-pager** (`data/Food-Product-Label-Dates-One-Pager-sm.pdf`): date labels are about quality, not safety. Infant formula is the exception. Food past its date should be safe if it was stored properly. The signs of spoiled food are a change in smell or texture, dairy that smells of vinegar or has clumped, and cans that bulge or have popped seals.
- **Donation guidelines** (September 2025): how close to, or how far past, the code date Houston Food Bank still accepts an item. Frozen food up to 9 months past. Bread up to 2 days past. Dried groceries up to 8 months past, canned goods 24 months. Milk, eggs and prepared foods must be 4 to 6 days before their date, cheese 2 to 3 days, other refrigerated processed foods 2 days. Fresh meat on or before its date. It does not accept unsealed packaging, cans with spillage or rust, baby food past its date, or items with no code date. It has no rule for fresh produce.

These are Houston Food Bank's acceptance rules, not MCFB's, and not shelf lives. Neither document says what to do with food that has spoiled. The app uses them to inform staff and never decides for them:

- **Past-date pallets.** Of the 13 pallets past their date on the sample morning, 6 (202 cases, 5,236 lb of frozen meals and dry goods) are still inside the donation guideline, 1 (cheese) is outside it, and 6 have no rule or no label date. The app shows this beside each pallet and lists the signs of spoilage. The cutoff is hard, so a past-date pallet stays off the plan.
- **Overflow to Houston Food Bank.** None of the 5 cases the plan can't place would qualify: all are prepared foods, 4 too close to their date and 1 with no label date. The "No home yet" list says this for each pallet.

## Known holes, and what the app does about each

1. **The baseline is not "nothing."** Staff already place short-life food by phone and at mobile markets, and nobody has measured how much. The app makes no claim about pounds saved. "Placed another way" records what staff place themselves, so the food bank would get its first count of what each route moves.
2. **Trips are the real limit.** At 7 AM on the sample morning, 19 of the 56 partners with a distribution in the next three days have a trip today that food can still ride: their own pickup, or one of 7 truck runs that have not left. Planned trips and later-morning pickups alone place 452 of 614 cases; 162 have no home. Partners driving in the same day take that to 609, with 5 left over. **609 counts offers, not acceptances.** Staff do not call partners today, so no acceptance rate exists; the answers this app records would be the first. When the afternoon retail truck rolls in at 3 PM, all 179 of its short-life cases find a later truck, pickup or drive-in. The app shows the unplaced food and why, so staff know what to phone around.
3. **The same-day column is invented in the sample**, so it is only a small tiebreak. An explicit "no" is the one value that rules a partner out. Real knowledge comes from the answers the app records.
4. **Most cutoffs come from the placeholder table.** 11 of the 20 urgent pallets have no label date, so their cutoff is the date in the system plus the category shelf life. If the table is a day too generous, 31 pallets (999 cases) belong on the list; if a day too short, 10 (321 cases). The app flags every cutoff that comes from the table, lets staff bring a date in after looking at the pallet, and says "by our estimate" in the offer.
5. **Early distributions.** An earlier version planned about 1,600 lb for 9 and 10 AM distributions the food could not have reached. The one-hour rule and travel time now exclude them.
6. **Food arriving later in the day.** Timing is per pallet. Food that rolls in at 3 PM is only offered for trips that leave after it arrives: a later truck, a later pickup, or a mobile market drop.

**One honest finding.** Room at the partners who can get the food in time is what runs out, so how the food is shared matters. Planning all pallets together places 609 cases against 565 one pallet at a time. Holding every partner to 15 lb per household would place 563; going up to 20 where needed adds 46 cases.

**Data:** the organizers' made-up files in `data/`: `p1_inventory_on_hand.csv`, `shared_partners.csv`, `shared_distribution_calendar.csv`, `p3_orders.csv` and `p3_delivery_sheets.csv`. Partner and store IDs only, no names of people.

## How it works

`engine.py` holds the rules. It scores each pallet-and-partner pair (a trip that already exists and that the food can ride counts most, then how soon the partner hands food out) and solves all pallets at once as a min-cost flow, where the shortest-dated food always wins a contested slot. `app.py` is a small web server that keeps offers and replies in its own file, `state.json`. The two pages in `static/` are the staff view and the partner's page.

Both pages use the Civic Console design in `../design/` (rules in `design/README.md`). The server hands out that folder's stylesheet and pictograms at `/design/`, so run the app from this repo with the `design/` folder beside `rescue/`. Pictograms are OpenMoji, CC BY-SA 4.0, credited at the foot of each page. The staff page puts what is happening on the left and what the coordinator decides on the right, with offers ordered by the last time a decision can still work. The timeline from the design mockup is not built.

The partner's page has an English and Spanish switch. The Spanish has not been checked by food bank staff and says so on the page; food names stay in English. The page shows a call button when the coordinator's office line is set: `RESCUE_COORDINATOR_PHONE="..." python3 rescue/app.py`. Without it the page shows a sentence and no number.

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
2. **Match reported food against the next Primarius export**, so nothing is counted twice and discrepancies are flagged.

## Team

- Meghanto Majumder
- [Name], [what you did]
