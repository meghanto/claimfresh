# Adaptive reply windows for Same-Day Rescue

**Proposed implementation · Problem 1 · Retail Sourcing Coordinator**

A coordinator offering 40 cases of bread at 8:00 should be able to tell the partner exactly how long the offer is open. If nobody answers, the coordinator should see the next feasible offer while there is still time to load it. No one should have to watch a countdown to release the cases.

## What staff and partners see

Suppose A must reply before 8:50 and B before 8:35. Both can take the bread. Allow five minutes to review and send a second offer and at least ten minutes for B to respond.

| Local time | What happens |
|---|---|
| 8:00 | Staff open A's offer and send the link. The screen explains “20 minutes to reply. Leave time to ask B before 8:35.” The partner sees only their own offer. |
| 8:20 | No answer. A's link closes. All 40 cases return to the plan. Staff see B's proposal if it still fits. Nothing goes out automatically. |
| 8:25 | Staff open and send B's offer. B has until 8:35. A's old link cannot reclaim the cases. |
| 8:31 | B accepts 25. Hold 25 for staff verification and immediately replan the other 15. |
| 8:35 | B's answer becomes final even if staff have yet to confirm it. The warehouse receives only quantities staff have verified in Primarius. |

The alternative is a planning opportunity. B's capacity is never reserved while A is deciding. If B declines, becomes unavailable, or misses the trip, show the next feasible proposal or the remaining cases under **No home yet**, with the limiting reason.

## Scope and assumptions

The first release covers exclusive offers, automatic expiry, replanning and an explicit staff handoff. Use the current exports, manual updates, partner link and staff-sent messages. A hold prevents competing offers **inside this app**. It cannot reserve food in Primarius. Staff retain food safety, transport, availability and final placement decisions. See the [brief](../problems/1-near-date-food.md) and [current operating assumptions](README.md#rules-from-food-bank-staff-december-12).

The current [planner](engine.py) uses a 90-minute allowance both to test extra pickups and to display a deadline. The [server](app.py) marks approval as sent, requires manual expiry and checks the deadline for edits but misses initial replies. Replace these behaviors together. Changing the displayed timer alone leaves the wrong trips in the plan.

These are proposed pilot settings, in minutes. Confirm them with Sourcing and Transportation before deployment.

| Setting | Default | Purpose |
|---|---:|---|
| Maximum reply window | 30 | Upper bound for a new offer, replacing the fixed 90 minutes |
| Minimum reply window | 10 | Shortest practical time to open the message and respond |
| Staff review after acceptance | 5 | Time to check the order and coordinate with the dock before the trip cutoff |
| Handoff between offers | 5 | Time to review and send the next proposal after silence |

Validate positive windows, minimum ≤ maximum and nonnegative buffers. Keep the existing load time, travel estimate, one-hour distribution lead, date rules and transport switches. Never extend a food cutoff to accommodate a reply.

## Compute the deadline

Use one server-side calculation for planning, previews and opening offers. Work with dated times in America/Chicago. Persist the resulting instants with offsets. Round proposed deadlines down to a whole minute and check the minimum against the actual opening instant, including seconds. Render the date as well as the time when it could be ambiguous. Tell the partner “Please reply before 8:20 AM.”

### 1. Find the latest feasible reply for each trip

Apply the existing pallet, storage, partner, distribution and date checks. For each eligible trip let `D` be distribution start, `L` the required distribution lead, `T` one-way travel, `M` loading time, `R` staff review and `A` the earliest time the pallet can be at the dock. All times must be on the same timeline.

| Trip | Latest reply and feasibility |
|---|---|
| Scheduled partner pickup, delivery or mobile market | Use `via.leaves − R`. The engine's `leaves` is the dock readiness cutoff. For deliveries and mobile markets it already includes loading. Require `A ≤ leaves` and `arrives ≤ D − L`. |
| Partner makes an extra trip today | Latest dock arrival is `K = D − L − M − T`. Require `A ≤ K`. Latest reply is `K − T − R`, allowing travel to the dock and back. When rendering an actual trip, arrival at the site is `max(A, deadline + R + T) + M + T`. |
| Partner collects on a later morning | Use the planned dock opening on the pickup date as the pickup time. Require the pallet to be ready then and the load plus drive to finish by `D − L`. Latest reply is the pickup time minus `R`. The 30-minute cap still applies today. |

For example, a 1 PM distribution with a 60-minute lead, 15-minute load, 20 minutes each way and five minutes of review gives an extra-trip reply cutoff of **11:00 AM** and latest dock arrival of **11:25 AM**. At 10:45 an offer can still get 15 minutes. The old 90-minute feasibility check would discard it.

Reject a trip with less than the minimum reply time **before** ranking trips. Try the next feasible trip. Preserve the selected trip and distribution on each line. A single offer must have one coherent collection or delivery instruction. If lines require incompatible trips, propose the most urgent compatible group first and return the other lines to planning. Use the earliest line cutoff for the group.

### 2. Preserve one realistic second chance

Let `now` be the proposed opening time. Compute a fresh window whenever staff open an offer. Start with the smaller of the maximum window and the time to the group's earliest reply cutoff.

For each pallet, look for another eligible partner using the same trip checks and residual capacity after existing holds and other proposed allocations. Exclude the current recipient, blocked pairs and partners ineligible for another request today. Require room for at least one whole case. Compute these alternatives from trip cutoffs directly, without calling the adaptive window calculation recursively.

For each pallet, use the **latest** alternative reply cutoff that leaves room for two minimum windows and one handoff. This preserves one fallback without shortening the first offer for every less useful candidate. If several pallets have such a fallback, take the earliest of their resulting limits.

```text
deadline = min(now + maximum, earliest_group_cutoff)
for each pallet in the offer:
    viable = [b for b in alternate_cutoffs[pallet]
              if b >= now + minimum + handoff + minimum]
    if viable:
        deadline = min(deadline, max(viable) - handoff - minimum)
deadline = floor_to_minute(deadline)
if deadline < now + minimum:
    do not open this offer
```

Show which constraint set the deadline and how many cases the backup could take. A backup may cover only part of an offer. If no second attempt fits, keep the feasible first offer and distinguish **No eligible backup** from **No time for a second offer**. If even the first attempt cannot fit, try another route or recipient, then flag for staff. Never present an already elapsed deadline.

Recompute proposals after replies, expiry, stock or schedule changes and clock advances. An open offer keeps its promised deadline. If a new export, corrected date or lost trip makes a promise infeasible, suspend the affected offer for staff review, block new replies and quarantine the disputed cases from fresh offers. Staff can withdraw and replan or verify an accepted quantity. Never silently move a promised deadline or reassign accepted food.

## Offer lifecycle

1. **Review.** Display the proposed quantity, trip, deadline and reason. An unsent draft has no active link or inventory hold. Bulk review cannot start a queue of timers.
2. **Open and share.** Staff choose **Approve and copy offer** when ready to send. Under the server lock, recheck the exact reviewed lines, trip, available cases and time. If terms changed, return a refreshed preview for approval. On success, create one active link and hold the offered cases. Store the absolute deadline in both the message and the offer. Staff send through their chosen channel. Copying again never resets the timer.
3. **Record delivery status honestly.** Staff mark **Sent** after sharing. A reply also proves the link was reached. A copy failure offers retry or withdrawal. An unacknowledged, unanswered link still expires on time, but count it as **Send unverified** separately from partner silence. A confirmed send records dispatch, not proof the partner read it.
4. **Reply.** Before the deadline, accept all, accept fewer, or decline. Hold only accepted quantities and immediately release the rest. Preserve the existing rule for edits before confirmation and before the deadline. An increase must fit current free inventory, partner capacity and the original offer. Reject conflicting edits with refreshed availability.
5. **Expire.** At or after the deadline, close unanswered offers exactly once. Release the app hold, apply the existing same-day exclusion and replan. Any separate stock conflict stays quarantined until reviewed. Distinguish no reply, decline and staff withdrawal. Do not infer permanent unwillingness from silence. Keep accepted quantities held and close editing. Confirmed quantities remain final.
6. **Confirm.** Staff check Primarius, food and transport before releasing the order to the warehouse. Every replacement offer requires new staff approval. Early closure is a staff withdrawal with a reason, never a no-reply event.

On an expired partner page, show “This offer closed at 8:20 AM. Please don't travel to the warehouse for this offer.” Use matching English and Spanish messages. Do not claim someone else took the food. A late reply cannot reopen the link, including a reply pasted by staff. Staff can review any exceptional placement separately.

## Implementation contract

| Location | Change |
|---|---|
| [engine.py](engine.py) | Factor trip feasibility and latest reply into one pure helper used by `fit` and `plan`. Carry each line's timing through allocation. Keep joint allocation and the comparison baseline on the same eligibility rules. Explain the selected window in the proposal. |
| [app.py](app.py) | Add one clock provider and a locked expiry sweep. Use the same transition logic for staff, partner links and pasted replies. Persist changes atomically, invalidate the cached plan once per batch and recompute from remaining holds. |
| [Staff page](static/index.html) | Show time left, limiting reason, active hold, sent acknowledgement, and next proposal or unplaced reason. Preserve the message-copy workflow. Display accepted quantities separately from quantities awaiting a reply. |
| [Partner page](static/partner.html) | Show the absolute deadline, refresh on focus and on expiry, disable closed actions and handle a stale submission in both languages. |
| [Tests](test_rescue.py) | Inject a controllable clock, use temporary state and synthetic fixtures, and exercise the same server operations as both pages. |

**Clock and consistency.** In demo mode use the sample date and the staff-controlled clock. In live-clock mode use a dated server clock in Central time. Never use a browser timestamp to authorize a reply. Sweep on startup, before every state or offer read and mutation, immediately after clock changes, and at least once per minute while following the clock. No open browser is required. An elapsed link is invalid even between sweeps. Moving the demo clock backwards cannot reopen a closed offer.

**Concurrency.** Under the existing lock, refresh inputs, sample the clock, expire due offers, validate and commit the requested transition. The cutoff is exclusive. At exactly 8:20:00 the 8:20 link is closed. Recheck after slow text parsing. Reject stale replies or approvals with HTTP 409 and current state. Give repeated submissions an idempotency key and require the reviewed version for changes. Only one of competing transitions can consume the same cases.

**Persistence.** Keep the existing offer ID, token, line quantities and statuses. Store `opened_at`, `sent_at` if acknowledged, `expires_at`, `answered_at`, `closed_at`, `close_reason`, `review_required`, per-line trip cutoffs, the policy used and a revision. Keep `respond_by` for display. Log transitions by offer and partner ID without exposing tokens. For legacy open offers, migrate the displayed time only when the original date is known. Otherwise hold for staff review. Never grant a fresh window on restart.

## Acceptance checks

| Synthetic test | Required result |
|---|---|
| Open at 8:00, primary cutoff 8:50, backup cutoff 8:35 | Deadline 8:20. Without a backup the deadline is 8:30. A backup cutoff of 8:24 cannot fit both attempts. |
| 9:00 truck departure with a 15-minute load and five-minute review | Latest reply 8:40. At 8:30 allow ten minutes. At 8:31 seek another trip. |
| Extra trip for the 1 PM example | Accept the 10:45 opening. Reject dock readiness after 11:25. A mixed offer cannot outlive its earliest line. |
| No staff page open, server restart or repeated clock sweep | Release each unanswered hold once, create no automatic outgoing messages and exclude the silent recipient for the day. |
| First reply at 8:19:59 versus 8:20:00 | First can succeed. Second fails on both reply paths. A stale browser cannot override this. |
| Accept 25 of 40, then advance time | Keep 25 held, replan 15 exactly once, refuse further edits. Prior staff confirmation also locks edits. |
| Export reduces availability during an offer | Show a review conflict. Do not double-allocate or silently decrease a partner's accepted amount. |
| Staff open but never confirm sending | Release at expiry, report send unverified, exclude from partner response-rate calculations. |
| No remaining feasible partner | Show cases and reason. A declined or expired offer never counts as rescued food. |

For the pilot, compare adaptive windows against a fixed 30-minute policy on the same arrivals, trips and scripted replies. Record response time, expired offers, cases accepted on a second attempt, staff approvals and **cases verified before cutoff**. Track actual handoffs separately. Recheck the current sample totals because changing extra-trip feasibility can change the candidate set. No projected quantity establishes waste reduction.

## Later extension when two attempts cannot fit

If at least two partners are eligible but sequential offers would miss the cutoff, staff could ask several partners **“Could you take up to 20 cases? Please wait for confirmation before travelling.”** These availability requests create no inventory holds or promises. Collect quantities until a common deadline that leaves staff time to confirm. Run allocation once over interested partners, capped by their replies. Staff approve each final placement and notify anyone who did not receive food. Keep these responses separate from exclusive offer acceptances.

Defer automatic reminders and partner-specific response estimates until the team has reliable send and reply timestamps. The synthetic willingness field does not measure reply speed.
