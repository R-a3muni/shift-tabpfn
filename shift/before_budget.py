"""How much can a rule that buys one mode possibly earn on paired past jobs?"""
import argparse
import csv
import json
import math
from pathlib import Path
from typing import Iterable


def budget(net_pairs: Iterable[tuple[float, float]], extra_cost: float = 0) -> dict:
    """Equal weights. Each pair is net Standard, net Thinking, in the same units.

    Both include their respective deployment costs. Extra cost is a uniform
    charge per decision to identify a mode, on top of those costs. This
    hindsight calculation needs historical outcomes for both alternatives.
    """
    if not math.isfinite(extra_cost) or extra_cost < 0:
        raise ValueError("Invalid selection fee")
    deltas = []
    for s, t in net_pairs:
        diff = t-s
        if not math.isfinite(diff):
            raise ValueError("Both net values must be finite")
        deltas.append(diff)
    if not deltas:
        raise ValueError("No paired outcomes")
    n = len(deltas)
    avg = math.fsum(deltas)/n
    best = math.fsum(max(0, d) for d in deltas)/n
    room = best-max(0, avg)
    return {"jobs": n, "thinking_wins": sum(d > 0 for d in deltas),
            "ties": deltas.count(0), "thinking_minus_standard": avg,
            "best_fixed": "micro" if avg > 0 else "standard" if avg < 0 else "tie",
            "max_gain_over_standard": best, "max_gain_over_best_fixed": room,
            "max_after_selection_cost_vs_best_fixed": room-extra_cost}


def grouped_budget(jobs: Iterable[tuple[str, float, float]]) -> dict:
    """Best possible results if all cases with the same key get one mode.

    The revenue and accuracy ceilings are separate optima. A tie counts as
    correct either way. Evaluate on a fixed set of alternative uses with
    separate bills, never on a pooled contract with shared fees.
    """
    groups = {}
    for key, s, t in jobs:
        if not key.strip() or not math.isfinite(t-s):
            raise ValueError("Missing group or invalid net earnings")
        groups.setdefault(key, []).append(t-s)
    if not groups:
        raise ValueError("No contracts")
    gains = []
    correct = flips = n = 0
    for values in groups.values():
        n += len(values)
        plus = sum(x > 0 for x in values)
        minus = sum(x < 0 for x in values)
        correct += len(values)-min(plus, minus)
        flips += int(plus > 0 and minus > 0)
        gains.append(max(0, math.fsum(values)))
    free = math.fsum(max(0, d) for values in groups.values() for d in values)/n
    best_fixed = max(0, math.fsum(d for values in groups.values() for d in values)/n)
    limited = math.fsum(gains)/n
    return {"groups": len(groups), "groups_with_both_winners": flips,
            "jobs": n, "max_correct": correct, "grouped_over_standard": limited,
            "grouped_over_best_fixed": limited-best_fixed,
            "unrestricted_over_standard": free, "lost_opportunity": free-limited}


def read_pairs(path: Path, group: str | None = None):
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if not reader.fieldnames or any(reader.fieldnames.count(k) != 1
                                        for k in ("standard_net", "thinking_net")):
            raise ValueError("Expected standard_net,thinking_net columns")
        if group is not None and (reader.fieldnames.count(group) != 1 or
                                  group in ("standard_net", "thinking_net")):
            raise ValueError("Expected one separate group column")
        for i, row in enumerate(reader, 2):
            if None in row or not row["standard_net"] or not row["thinking_net"]:
                raise ValueError(f"Malformed pair at line {i}")
            pair = float(row["standard_net"]), float(row["thinking_net"])
            if group is not None and not row[group]:
                raise ValueError(f"Missing group at line {i}")
            yield pair if group is None else (row[group], *pair)


if __name__ == "__main__":
    root = Path(__file__).resolve().parent / "data"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pairs", type=Path, nargs="?", default=root / "contracts.csv")
    parser.add_argument("--selection-cost", type=float, default=0.0)
    parser.add_argument("--group", help="Column for cases that must receive the same mode")
    args = parser.parse_args()
    result = budget(read_pairs(args.pairs), args.selection_cost)
    if args.group:
        result["grouped_before_selection_cost"] = grouped_budget(read_pairs(args.pairs, args.group))
    print(json.dumps(result, indent=2, allow_nan=False))
