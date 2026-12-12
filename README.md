# Houston Claude Code Impact Lab

**Saturday, December 12, 2026 · Check-in opens 8:30 AM, program 9:00 AM to 6:00 PM · University of Houston, CBB 328**

A one-day build for the Montgomery County Food Bank. Teams pick one of four problems from the food bank's daily work and build a working solution with Claude. Everything built goes to the food bank to use.

This page is the home base for the day. Everything you need is linked from here.

## Team workspace

**Our build: [Same-Day Rescue](rescue/README.md).** A web app for the Retail Sourcing Coordinator. It ranks the pallets that have to move in the next two days, proposes partners who can hand the food out in time, and runs the offers: a partner answers on one page, and the plan redoes itself when someone says no. Run `python3 rescue/app.py`, then open <http://localhost:8765>. An earlier idea, long-term [store and partner pairing](retail-pairing/README.md), is kept as a side exploration. The notes below are from earlier in the day.

Our first choice to explore is **1, near-date food**. The proposed user is the Retail Sourcing Coordinator. On the morning pallet list, which food has uncommitted cases, and which partner has suitable storage and a distribution coming up? Staff confirm the date, availability and destination before making an offer. Ask the coordinator to walk through the last pallet they struggled to place. Which dates could they see, and would finding a recipient earlier have changed the outcome? [Builder pack](https://claude.ai/artifact/Mf748SfWgM36TQgaUY8AxN#p1)

**Transportation for problem 1.** The team reports that trucks leave full and rarely change routes. For food at the warehouse, ask before loading whether dispatch can include it. After a delivery frees space, a truck can go directly to a donor and deliver that new food to a partner without returning to the warehouse. Keep the donor's offer separate from warehouse stock.

For a dispatch walkthrough, try **P-071 → S-11 → P-063**. The December 11 [delivery sheet](data/p3_delivery_sheets.csv) gives Driver A a 9–11 a.m. delivery window at P-071. Driver E has the afternoon pickup at S-11 with the note “added: extra bread.” [P-063](data/shared_partners.csv) normally picks up at the dock, is marked “call first” and [distributes at 4 p.m.](data/shared_distribution_calendar.csv) All three sites share ZIP 77365. The [previous week's pickup log](data/p1_store_pickups_week.csv) gives the store ZIP. It cannot tell us how much bread was available on December 11.

This is a proposed trip. The sheet gives neither truck IDs nor stop order. Ask dispatch what they can see in Samsara after the drop and how they check remaining commitments and free space. Who can reassign the pickup and tell Driver E? Sourcing still needs the donor's ready time and quantity, the pantry's agreement to receive a delivery and its latest receiving time. Ask staff how they approve, weigh and record food that skips the dock.

**3, partner ordering** is the other food operations candidate. A staff-reviewed notice could tell a pantry what the warehouse cut from its order before the truck arrives. Ask Programs when staff can export those changes and whether partners still have time to adjust. [Partner ordering](problems/3-partner-ordering.md)

**4A, monthly reporting**, is an operations option if Programs identifies report reconciliation as its larger bottleneck. It has fixed deadlines and seeded errors for evaluation. **2, donor outreach**, becomes more attractive if Development can identify gifts its existing reminders routinely fail to recover, such as lapsed recurring donations. [Monthly reporting](problems/4-sensitive-records.md) · [Donor outreach](problems/2-donors-to-call.md)

Run this from the repository root with Python 3 to compare the two food operations samples. It counts pallets with zero to two estimated days left, orders with a recorded reduction, removal or shortage, and drivers listed for both deliveries and store pickups on the same day. All records are synthetic. [Column definitions](data/README.md)

```sh
python3 scripts/inspect_operations.py
```

## Start here

1. **Before Saturday:** [get set up](setup/README.md). It takes 10 to 20 minutes and saves you the first hour of the day.
2. **Read the four problems** below and think about which one you'd like to work on.
3. **New to this?** Read [First time at something like this?](FIRST-HACKATHON.md)
4. **On the day:** find a team after the kickoff, pick a problem, and build.

**Claim your $100 in API credits:** https://platform.claude.com/offers/72f1a261-40c0-464b-9eb5-0e6b8a5245f9

Sign in with the email you registered with on Luma. The steps are in the [setup guide](setup/README.md).

## The four problems

The food bank chose these from its daily work. Each team works on one.

| | Problem | In one line |
|---|---|---|
| 1 | [Near-date food](problems/1-near-date-food.md) | Get food that's close to its date to the right place while it's still good |
| 2 | [Donors to call](problems/2-donors-to-call.md) | Help a small team see which donors to call next, and why |
| 3 | [Partner ordering](problems/3-partner-ordering.md) | Make it easier for partner agencies to order, beside the system they use today |
| 4 | [Sensitive records](problems/4-sensitive-records.md) | Put AI to work on monthly partner reports or mailed checks without putting people at risk |

Each brief lists several places to start, so teams working on the same problem don't all build the same thing. Sample data for each problem is in [`data/`](data/README.md), prepared by the food bank. Everything in it is invented.

## A good-looking demo isn't enough. Make it plug in.

These rules come from the food bank and from how it runs today. A build that follows them is one staff could actually try.

1. **Start from an export that exists.** The sample files mirror what staff can pull today. There's no live feed from the warehouse or donor systems.
2. **Hand back something usable on Monday.** A spreadsheet, an email draft, a printed sheet, a file another system already accepts.
3. **Acknowledge the constraints.** Every problem comes with hard limits the food bank set, listed under "What you can't change" in its brief. You can't build just anything: read them first and build inside them. For example, nothing writes into Primarius, Raiser's Edge, Airtable or Link2Feed. A person makes every change.
4. **A person checks before anything goes out.** Nothing reaches a partner, donor or neighbor without staff approving it.
5. **Know who runs it.** Most office staff have Claude. Warehouse staff and drivers don't, so their part has to be paper, email or a screen they already use.
6. **Use IDs, not names.** Work on record IDs and totals. The food bank is still setting its rules for donor data in AI, and records about neighbors stay out entirely.
7. **Name the owner.** At the food bank, a tool counts as done only when a named staff member owns it. Say whose job it would help.
8. **Show input and output.** Demo on these files: what went in, what came out, and what a person still decides.

## The day

| Time | What |
|---|---|
| 8:30 AM | Check-in and breakfast |
| 9:00 AM | Welcome, and the food bank introduces the problems |
| 9:30 AM | Getting started with Claude, led by a technical architect from Anthropic |
| 10:15 AM | Teams form and start building |
| 12:30 PM | Lunch |
| 3:30 PM | Submissions close |
| 4:00 PM | Finalist demos |
| 5:30 PM | Winners announced |
| 6:00 PM | Done |

The program starts at 9:00 sharp, so please check in by then. Times may shift a little on the day. Please plan to stay through demos.

## Teams

Teams form on the day, right after the kickoff.

- **Already have a team?** Sit together and you're set.
- **Don't have one?** You'll find one in the room. Plenty of people are coming on their own.
- **Rather build solo?** That's fine too.

You don't need to write code to be useful. The best teams mix people who build software with people who know design, operations, and the problem. When teams form, we'll call out five roles so you can see where you fit:

- **Builder:** you'll make it work with Claude
- **Idea person:** you know the problem or the people it affects
- **Designer:** you shape what people see and use
- **Presenter:** you'll tell the story and run the demo
- **Organizer:** you keep a team on time and on scope

## Ground rules

- **Sample and made-up data only.** Never real personal records. If you need more data, generate it.
- **Build beside the food bank's systems, not in place of them.** They can't replace their core systems, so the useful thing is something that sits next to what they have.
- **Build for the people who'll use it.** Food bank staff are in the room all day. Ask them questions, and show them what you're making early.
- **A working prototype beats a big plan.** Six hours is short. Pick a small piece and make it work.
- **Your work goes to the food bank.** Every team's project is handed over at the end of the day so their team can build on it.

## Getting help

- **Food bank staff** are in the room to answer questions about how the work is done today.
- **Anthropic's team and your hosts** are floating all day. Wave one of us over.
- **Stuck on setup?** See the [setup guide](setup/README.md), or ask in the first hour.

## Submitting your project

One submission per team: a short form, a link to your project, and a demo video of about 90 seconds. Submissions close at 3:30 PM. Judges watch the videos and choose finalists to demo live.

- [How to submit](SUBMITTING.md)
- [How projects are judged](JUDGING.md)
- [README template for your project](TEAM-README-TEMPLATE.md)

## What you get

- $100 in Claude API credits
- Breakfast and lunch
- Claude swag

## Where

University of Houston, CBB room 328, third floor. Park in the Elgin Street Garage and bring your ticket to check-in so we can validate it.

Thank you to the Wolff Center for Entrepreneurship at the Bauer College of Business for helping us with the space.

## Photos and video

We'll be taking photos and short videos on our phones during the day. If you'd rather not be in them, tell us at check-in.

## Your hosts

Kelsey Ruger and Reme Ekoh, Houston Claude Community Ambassadors.

Registration: https://luma.com/claude-anex
