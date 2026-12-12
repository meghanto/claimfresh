"""Joint plan vs one-pallet-at-a-time, from rescue/engine.py (read only), by days left.
Also checks whether either plan books more cold food than a partner's cooler/freezer holds.
Run from the project root: python3 p1-extras/compare_plans.py [horizon]"""
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "rescue"))
import engine  # noqa: E402

BANDS = [("0", 0, 0), ("1", 1, 1), ("2", 2, 2), ("3-4", 3, 4), ("5-7", 5, 7)]


def main():
    horizon = int(sys.argv[1]) if len(sys.argv) > 1 else 7
    world = engine.load(ROOT / "data")
    s = dict(engine.DEFAULTS, horizon=horizon)
    move, _ = engine.urgent(world, s)
    view = engine.partner_view(world, s)
    by_id = {p["id"]: p for p in move}
    out = ["# Joint plan vs one pallet at a time",
           f"Dec 11 snapshot, rescue/engine.py, horizon {horizon} days.", "",
           "| Days left | Free lb | Joint lb | One-at-a-time lb | Joint minus one-at-a-time |", "|---|---|---|---|---|"]
    res = {}
    for joint in (True, False):
        lines, _ = engine.allocate(move, view, world["today"], s, joint=joint)
        res[joint] = lines
    tot = [0, 0, 0]
    for name, lo, hi in BANDS:
        if lo > horizon:
            continue
        free = sum(p["free"] * p["lb_case"] for p in move if lo <= p["days_left"] <= hi)
        j = sum(l["lbs"] for l in res[True] if lo <= by_id[l["pallet_id"]]["days_left"] <= hi)
        o = sum(l["lbs"] for l in res[False] if lo <= by_id[l["pallet_id"]]["days_left"] <= hi)
        tot = [tot[0] + free, tot[1] + j, tot[2] + o]
        out.append(f"| {name} | {free:,.0f} | {j:,} | {o:,} | {j - o:+,} |")
    out.append(f"| All | {tot[0]:,.0f} | {tot[1]:,} | {tot[2]:,} | {tot[1] - tot[2]:+,} |")
    out += ["", "## Storage check (cold food booked vs cooler/freezer room; household limit)"]
    for joint in (True, False):
        cold, allf = defaultdict(float), defaultdict(float)
        for l in res[joint]:
            allf[l["partner_id"]] += l["lbs"]
            if by_id[l["pallet_id"]]["storage"] in engine.COLD:
                cold[l["partner_id"]] += l["lbs"]
        over_c = [(pid, c, view[pid]["cap_cold"]) for pid, c in cold.items()
                  if view[pid]["cap_cold"] is not None and c > view[pid]["cap_cold"] + 1]
        over_h = [(pid, a, view[pid]["cap_all"]) for pid, a in allf.items() if a > view[pid]["cap_all"] + 1]
        lines_n = len(res[joint])
        small = sum(1 for l in res[joint] if l["cases"] < engine.MIN_LINE)
        out.append(f"- {'Joint' if joint else 'One at a time'}: {len(over_c)} partners over cold room"
                   + ("" if not over_c else " (" + ", ".join(f"{p} {c:,.0f}/{k:,.0f} lb" for p, c, k in over_c) + ")")
                   + f"; {len(over_h)} over the per-household limit"
                   + ("" if not over_h else " (" + ", ".join(f"{p} {a:,.0f}/{k:,.0f} lb" for p, a, k in over_h[:6]) + ")")
                   + f"; {lines_n} pick lines, {small} under {engine.MIN_LINE} cases.")
    text = "\n".join(out)
    (Path(__file__).resolve().parent / "output" / "compare_plans.md").write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
