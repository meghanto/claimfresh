# Near-date score, Fri Dec 11, 2026 snapshot

Pounds of near-date food (free cases, not already on an order) placed before their estimated date.

| Days left | Pallets | Free lb at risk | Post to portal and wait | rescue/ plan | Plan lb the portal would lose |
|---|---|---|---|---|---|
| 0-1 days left | 10 | 6,577 | 0 | 5,276 | 5,276 |
| 2-3 days left | 24 | 15,704 | 5,609 | 10,784 | 5,175 |
| 4-7 days left | 34 | 29,214 | 23,686 | 12,474 | 3,898 |
| All near-date | 68 | 51,496 | 29,296 | 28,535 | 14,349 |

- Earliest portal delivery if posted this morning: Mon Dec 14 (3 days out).
- rescue/engine.py plan(), horizon=7; its joint plan places 28,540 lb, one-pallet-at-a-time 26,950 lb.
- Date problem: 19 pallets (15,516 free lb) near their date sit behind a fresher pallet of the same item when picked oldest-received-first. See date_flags.csv.
- 127 portal orders are not yet released and could carry near-date food. See addon_orders.csv.

## How the baseline is counted (generous to the portal)
- A posted pallet counts as fully placed if it is still good on the earliest portal delivery day, as if someone orders all of it.
- Unposted pallets, and pallets that expire before that day, count as lost.
- The plan side counts only pounds rescue/ actually offers; offers still need a partner's yes, so it is an upper bound too.

## Assumptions (ours, not MCFB rules)
- Near-date means 0 to 7 days left, using the export's est_days_left.
- Orders are processed 48 h before delivery, and deliveries run Mon-Fri (as in the delivery sheets).
- Orders with status Entered, Reviewed can still take an added line.
