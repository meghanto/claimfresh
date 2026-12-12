---
description: Propose store-to-partner pairings from the pickup log and partner list, for staff to review
argument-hint: "[path to pickup log] [path to partner list] [any rule to change]"
---

Run the store and partner pairing review for the Retail Sourcing Coordinator.

1. Run `python3 retail-pairing/pairing.py` from the repo's top folder. If the person gave paths to their own exports, pass them with `--pickups` and `--partners`. If they asked to change a rule, use the matching setting (`--min-days`, `--reach`, `--max-stores`, `--max-lb-per-family`, `--lb-per-meal`); the settings are explained in `retail-pairing/README.md`.
2. Tell them in plain words what came out: how many stores are on the truck route, how many got a proposed partner, how many perishable pounds a week that covers, and which towns have stores with no partner. Point them to `retail-pairing/output/pairing_review.html` to read or print.
3. Answer follow-up questions from the output files. `candidate_shortlist.csv` shows the options the plan did not pick, and `proposed_pairings.csv` gives the reason a store got no partner.

Rules for this task:

- These are proposals. Never send a message, and never mark a pairing as decided. Staff decide, make the food safety call, and send messages themselves.
- Use store and partner IDs. Do not look up or add information about real people or organizations.
- Nothing writes into Primarius or any other food bank system.
- If asked to reword a draft in `outreach_drafts.md`, keep the facts from the file and say it is still a draft.

$ARGUMENTS
