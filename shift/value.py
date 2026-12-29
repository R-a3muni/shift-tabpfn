"""Reprice an hourly on/off policy at many thresholds without a model call."""
import argparse
import csv
from itertools import groupby
import math
from pathlib import Path
import sys


class ValueCurve:
    """Paired forecasts for one flexible 1 MW load. Values are per hour."""

    def __init__(self, rows, extra_cost=0.0):
        if not math.isfinite(extra_cost):
            raise ValueError("Expected a finite incremental deployment cost")
        self.extra_cost = extra_cost
        events, errors = [], []
        for standard, thinking, actual in rows:
            if not all(math.isfinite(x) for x in (standard, thinking, actual)):
                raise ValueError("Expected finite forecasts and prices")
            errors.append(((standard-actual)**2 - (thinking-actual)**2) / 2)
            if standard != thinking:
                # Each disagreement contributes a line over (lower, upper].
                sign = 1 if thinking < standard else -1
                events.append((min(standard, thinking), sign, -sign * actual, 1))
                events.append((max(standard, thinking), -sign, sign * actual, -1))
        if not errors:
            raise ValueError("No paired observations")
        self.hours = len(errors)
        self.half_sse_difference = math.fsum(errors)
        self.knots = []
        slope = count = 0
        intercept = 0.0
        for price, group in groupby(sorted(events), key=lambda r: r[0]):
            batch = list(group)
            slope += sum(r[1] for r in batch)
            count += sum(r[3] for r in batch)
            intercept = math.fsum([intercept] + [r[2] for r in batch]) if count else 0.0
            self.knots.append((price, slope, intercept, count))

    def area(self):
        """Integral of gross Thinking advantage over all real production values."""
        return math.fsum((b-a) * (slope*(a+b)/2 + intercept)
                         for (a, slope, intercept, _), (b, *_) in zip(self.knots, self.knots[1:]))

    def evaluate(self, prices):
        """Yield value, changed hours, gross and net for ordered production values."""
        i = slope = count = 0
        intercept, last = 0.0, -math.inf
        for value in prices:
            if not math.isfinite(value) or value < last:
                raise ValueError("Use finite production values in increasing order")
            last = value
            while i < len(self.knots) and self.knots[i][0] < value:
                _, slope, intercept, count = self.knots[i]
                i += 1
            gross = slope*value + intercept
            yield value, count, gross, gross - self.extra_cost


def read_forecasts(path):
    with path.open(newline="", encoding="utf-8-sig") as src:
        rows = csv.DictReader(src)
        if rows.fieldnames != ["standard", "thinking", "actual"]:
            raise ValueError("Expected exactly standard,thinking,actual in this order")
        for r in rows:
            if None in r or not all(r.values()):
                raise ValueError(f"Malformed row {rows.line_num}")
            yield tuple(float(r[k]) for k in rows.fieldnames)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("csv", type=Path)
    cli.add_argument("--extra-cost", type=float, required=True, help="Thinking bill minus Standard bill")
    cli.add_argument("--values", type=float, nargs="+", required=True)
    args = cli.parse_args()
    curve = ValueCurve(read_forecasts(args.csv), args.extra_cost)
    if not math.isclose(curve.area(), curve.half_sse_difference, abs_tol=1e-6, rel_tol=1e-9):
        raise ArithmeticError("Squared-error cross-check failed")
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["value", "changed_hours", "gross_change", "net_change"])
    for v, n, gross, net in curve.evaluate(sorted(args.values)):
        writer.writerow([v, n, round(gross, 8), round(net, 8)])
