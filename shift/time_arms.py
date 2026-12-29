"""Score the time arms offline against the plan in experiments/CLOCK.md.

    python -B shift/time_arms.py prices            # check the stored summary
    python -B shift/time_arms.py prices --write    # rebuild it
    python -B shift/time_arms.py --collect run.jsonl   # reduce a new run to the two CSVs

`prices` holds FR.csv, NP.csv, BE.csv and PJM.csv as for shift/hourly.py.
Standard library only. No model call.
"""

import argparse
import csv
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "experiments"))
from paired import prices  # noqa: E402

VALUES = (0, 20, 40, 60, 80, 100, 120, 150)
NEW = ("S+clock", "T+time", "T+clock")
MARGIN = 0.01
FORECASTS = HERE / "data" / "time_forecasts.csv"
METER = HERE / "data" / "time_meter.csv"
SUMMARY = HERE / "data" / "time.csv"
FIELDS = ["market", "arm", "rmse", "tokens", "seconds", "fee",
          *(f"net_{v}" for v in VALUES)]


def collect(path):
    """Reduce the runner's JSONL to hourly forecasts and one meter row per call."""
    hourly, meter = {}, []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        e = json.loads(line)
        meter.append([e["market"], e["arm"], e["stage"], e["week"], repr(e["seconds"]),
                      e["tokens"], e.get("server_fit_s") or "", int(e["meter_ok"])])
        for stamp, _, forecast in e.get("hourly", ()):
            hourly.setdefault((e["market"], stamp), {})[e["arm"]] = forecast
    with FORECASTS.open("w", encoding="ascii", newline="") as out:
        w = csv.writer(out, lineterminator="\n")
        w.writerow(["market", "stamp", *NEW])
        for (market, stamp), row in hourly.items():
            w.writerow([market, stamp, *(repr(row[a]) if a in row else "" for a in NEW)])
    with METER.open("w", encoding="ascii", newline="") as out:
        w = csv.writer(out, lineterminator="\n")
        w.writerow(["market", "arm", "stage", "week", "seconds", "tokens", "server_fit_s",
                    "meter_ok"])
        w.writerows(meter)
    print(len(hourly), "hours and", len(meter), "calls written")


def table(path):
    with Path(path).open(encoding="ascii", newline="") as src:
        return list(csv.DictReader(src))


def rmse(pairs):
    return math.sqrt(sum((f - y) ** 2 for f, y in pairs) / len(pairs))


def gross(pairs, v):
    """Run when the forecast is strictly below the order value. Earn v minus the price."""
    return sum(v - y for f, y in pairs if f < v)


def score(folder):
    old = {}
    for r in table(HERE / "forecasts.csv"):
        old.setdefault(r["market"], {})[r["stamp"]] = r
    new = {}
    for r in table(FORECASTS):
        new.setdefault(r["market"], {})[r["stamp"]] = r
    bills = {}
    for r in table(METER):
        key = (r["market"], r["arm"])
        tokens, seconds, calls = bills.get(key, (0, 0.0, 0))
        bills[key] = (tokens + int(r["tokens"]), seconds + float(r["seconds"]), calls + 1)
    native = {(r["market"], int(float(r["v"]))): r for r in table(HERE / "data" / "native.csv")}
    weeks = json.loads((HERE / "data" / "weeks.json").read_text(encoding="utf-8"))["direct"]

    rows, verdicts = [], {}
    for market, hours in new.items():
        actual = {t.isoformat(timespec="hours"): y for t, y in prices(market, folder / f"{market}.csv")}
        if len(hours) != 2184:
            raise ValueError(f"{market}: expected 2,184 forecast hours")
        error, net = {}, {}
        for arm in ("standard", "micro"):
            pairs = [(float(old[market][s][arm]), actual[s]) for s in hours]
            error[arm] = rmse(pairs)
            net[arm] = {v: float(native[market, v][arm]) for v in VALUES}
            calls = [weeks[market]["bills"][arm]["fit"], *weeks[market]["bills"][arm]["predict"]]
            tokens = sum(c["tokens"] for c in calls)
            seconds = sum(c["seconds"] for c in calls)
            fee = 10 * (tokens / 1e6 + seconds / 3600)
            # The recorded income must equal our gross income minus the recorded bill.
            if any(abs(gross(pairs, v) - fee - net[arm][v]) > 1e-6 for v in VALUES):
                raise ValueError(f"{market} {arm}: recorded income does not match these prices")
            rows.append([market, arm, error[arm], tokens, seconds, fee, *net[arm].values()])
        for arm in NEW:
            if (market, arm) not in bills:
                continue
            tokens, seconds, calls = bills[market, arm]
            if calls != 14:
                raise ValueError(f"{market} {arm}: expected one fit and 13 predictions")
            pairs = [(float(hours[s][arm]), actual[s]) for s in hours]
            fee = 10 * (tokens / 1e6 + seconds / 3600)
            error[arm] = rmse(pairs)
            net[arm] = {v: gross(pairs, v) - fee for v in VALUES}
            rows.append([market, arm, error[arm], tokens, seconds, fee, *net[arm].values()])
        verdicts[market] = verdict(error, net)
    return rows, verdicts


def verdict(error, net):
    """The rule from experiments/CLOCK.md. Lower error is better."""
    if "T+time" not in error or "S+clock" not in error:
        return "NOT RUN"
    below = lambda a, b: error[a] <= error[b] * (1 - MARGIN)
    wins = sum(net["T+time"][v] > net["standard"][v] for v in VALUES)
    if all(below("T+time", b) for b in ("standard", "micro", "S+clock")) and wins >= 5:
        return "TIME PAYS"
    if below("S+clock", "standard") and not below("T+time", "S+clock"):
        return "THE COLUMN EXPLAINS IT"
    if abs(error["T+time"] / error["micro"] - 1) < MARGIN:
        return "NO CHANGE"
    if error["T+time"] >= error["micro"] * (1 + MARGIN):
        return "HURTS"
    return "CAN'T TELL"


LOOK = {"standard": ("Standard", "#511929", "circle"),
        "S+clock": ("Standard + hour counter", "#511929", "ring"),
        "micro": ("Thinking micro", "#B8860B", "circle"),
        "T+clock": ("Thinking + hour counter", "#B8860B", "ring"),
        "T+time": ("Thinking, told the time", "#C0392B", "diamond")}


def chart(path):
    """Draw error against total request time from the stored summary. No prices needed."""
    data = {}
    for r in table(SUMMARY):
        data.setdefault(r["market"], {})[r["arm"]] = (float(r["seconds"]), float(r["rmse"]))
    width, top, left, panel, gap, height = 1440, 150, 70, 300, 46, 330
    change = lambda m, a: 100 * (data[m][a][1] / data[m]["standard"][1] - 1)
    x = lambda s: (math.log10(max(s, 1)) / 3) * panel
    font = 'font-family="Segoe UI, Arial, sans-serif"'
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 640" width="{width}" '
           'height="640" role="img">',
           '<title>Forecast error against total request time when Thinking is told the time</title>',
           '<desc>Each panel is one electricity market. Lower is better. The dashed line marks '
           'the one percent margin named before the runs.</desc>',
           f'<rect width="{width}" height="640" fill="#f8f6ee" />',
           f'<text x="{left}" y="62" font-size="34" font-weight="700" fill="#511929" {font}>'
           'One extra column or ten times the wait?</text>',
           f'<text x="{left}" y="100" font-size="20" fill="#3b3b3b" {font}>Change in forecast '
           'error against Standard (up is better) and seconds for one fit plus 13 weekly '
           'forecasts. Each panel has its own scale.</text>']
    for i, market in enumerate(data):
        ox = left + i * (panel + gap)
        reach = max(2.0, *(abs(change(market, a)) for a in data[market])) * 1.25
        y = lambda c, reach=reach: height / 2 + c / reach * height / 2
        out.append(f'<g transform="translate({ox} {top})">')
        out.append(f'<rect width="{panel}" height="{height}" fill="#ffffff" stroke="#d8d2c2" />')
        out.append(f'<line x1="0" x2="{panel}" y1="{y(0):.1f}" y2="{y(0):.1f}" stroke="#511929" />')
        out.append(f'<line x1="0" x2="{panel}" y1="{y(-1):.1f}" y2="{y(-1):.1f}" stroke="#888" '
                   'stroke-dasharray="6 6" />')
        out.append(f'<text x="8" y="{y(-1) - 6:.1f}" font-size="13" fill="#666" '
                   f'{font}>1% better</text>')
        out.append(f'<text x="0" y="-12" font-size="22" font-weight="700" fill="#511929" {font}>'
                   f'{market}</text>')
        for tick in (1, 10, 100, 1000):
            out.append(f'<text x="{x(tick):.1f}" y="{height + 22}" font-size="14" fill="#666" '
                       f'text-anchor="middle" {font}>{tick} s</text>')
        labels = []
        for arm, (seconds, _) in data[market].items():
            _, colour, shape = LOOK[arm]
            cx, cy = x(seconds), y(change(market, arm))
            if shape == "diamond":
                out.append(f'<path d="M{cx:.1f} {cy - 11:.1f}l11 11l-11 11l-11-11z" fill="{colour}" />')
            else:
                fill = colour if shape == "circle" else "#ffffff"
                out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="8" fill="{fill}" '
                           f'stroke="{colour}" stroke-width="3" />')
            if arm != "standard":
                labels.append((cy + 5, cx, colour, arm.startswith("T") or arm == "micro",
                               f"{change(market, arm):+.1f}%"))
        # Slow arms are labelled on the right, the fast one on the left. Keep labels apart.
        last = {}
        for ly, cx, colour, right, text in sorted(labels):
            ly = max(ly, last.get(right, -99) + 18)
            last[right] = ly
            out.append(f'<text x="{cx + (15 if right else -15):.1f}" y="{ly:.1f}" font-size="15" '
                       f'font-weight="700" fill="{colour}" '
                       f'text-anchor="{"start" if right else "end"}" {font}>{text}</text>')
        out.append('</g>')
    lx = left
    for arm, (label, colour, shape) in LOOK.items():
        if not any(arm in arms for arms in data.values()):
            continue
        if shape == "diamond":
            out.append(f'<path d="M{lx + 9} 549l11 11l-11 11l-11-11z" fill="{colour}" />')
        else:
            fill = colour if shape == "circle" else "#ffffff"
            out.append(f'<circle cx="{lx + 9}" cy="560" r="8" fill="{fill}" stroke="{colour}" '
                       'stroke-width="3" />')
        out.append(f'<text x="{lx + 28}" y="566" font-size="18" fill="#3b3b3b" {font}>{label}</text>')
        lx += 46 + 10.5 * len(label)
    out.append(f'<text x="{left}" y="612" font-size="15" fill="#666" {font}>Root mean squared '
               'error over 2,184 forecast hours per market. One fit per point. Request times include the network. '
               'PJM is priced in dollars.</text>')
    out.append('</svg>')
    Path(path).write_text("\n".join(out) + "\n", encoding="utf-8")


def main():
    cli = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    cli.add_argument("folder", type=Path, nargs="?")
    cli.add_argument("--write", action="store_true")
    cli.add_argument("--collect", type=Path)
    cli.add_argument("--chart", type=Path)
    args = cli.parse_args()
    if args.collect:
        collect(args.collect)
    if args.chart and not args.folder:
        chart(args.chart)
    if not args.folder:
        return
    rows, verdicts = score(args.folder)
    text = [[m, a, *(repr(x) if isinstance(x, float) else x for x in rest)] for m, a, *rest in rows]
    if args.write:
        with SUMMARY.open("w", encoding="ascii", newline="") as out:
            w = csv.writer(out, lineterminator="\n")
            w.writerow(FIELDS)
            w.writerows(text)
    else:
        stored = [[r[f] for f in FIELDS] for r in table(SUMMARY)]
        same = len(stored) == len(text) and all(
            a[:2] == b[:2] and all(
                (x == "" and y == "") or abs(float(x) - float(y)) <= 1e-6
                for x, y in zip(a[2:], map(str, b[2:])))
            for a, b in zip(stored, text))
        if not same:
            sys.exit("time.csv does not match these prices and forecasts")
    for market, arm, error, tokens, seconds, fee, *net in rows:
        wins = ""
        if arm != "standard":
            base = next(r for r in rows if r[0] == market and r[1] == "standard")[6:]
            wins = f"  beats Standard in {sum(a > b for a, b in zip(net, base))} of 8 orders"
        print(f"{market:4} {arm:9} RMSE {error:8.3f}  fee {fee:6.2f}{wins}")
    print(json.dumps({"verdicts": verdicts, "checked_rows": len(rows)}))
    if args.chart:
        chart(args.chart)


if __name__ == "__main__":
    main()
