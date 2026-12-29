"""Rebuild the historical results from archived forecasts and local source CSVs."""
import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import re
from statistics import mean
import sys

from aggregate import ARMS, MARKETS, ZONES, correction, folds, require, summarize
from targets import panels
from value import ValueCurve
from verify import checked, usage

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "experiments"))
from paired import prices

HASHES = {
    "forecasts.csv": "618b2371df76c96ff3f7f4a402f357bc4824e1abd55078014784692304bef49e",
    "spring.csv": "bdb5298edfbda42544dc3e75fe9ce691785a0de6c183dcf8860e43b97d17cafe",
}


def load(name, folder=HERE):
    raw = (folder / name).read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(raw).hexdigest() == HASHES[name], f"Changed input: {name}")
    result = {}
    for row in csv.DictReader(io.StringIO(raw.decode("ascii"))):
        result.setdefault(row["market"], []).append(row)
    return result


def match(rows, stamps, arms):
    require([r["stamp"] for r in rows] == stamps, "Hourly forecasts out of order")
    signal = {k: [float(r[k]) for r in rows] for k in arms}
    require(all(math.isfinite(x) for seq in signal.values() for x in seq), "Invalid forecast")
    return signal


def one_extra_hour(s, t, y):
    """Exactly one micro decision changed. Standard stayed off in that hour."""
    crossings = [(j, mode) for mode, series in (("standard", s), ("micro", t))
                 for j, p in enumerate(series) if 65.80 <= p < 65.81]
    require(len(crossings) == 1, "Expected exactly one mode to switch once")
    j, mode = crossings[0]
    require(mode == "micro" and s[j] >= 65.81 and y[j] == 874.01, "Unexpected switching hour")
    return j


def grid(name, profile, bills, s, t, y):
    charges = usage(bills)
    cost = charges["micro"]["charge"] - charges["standard"]["charge"]
    curve = ValueCurve(zip(s, t, y, strict=True), cost)
    require(abs(curve.area()-profile["area"]) < 1e-6 and
            abs(curve.half_sse_difference-profile["area"]) < 1e-6, "Area mismatch")
    runs, wins, last = [], 0, None
    biggest = (0, 0)
    for i, (v, n, _, delta) in enumerate(curve.evaluate(k/100 for k in range(15001))):
        if last is None or (delta > 0) != (last > 0):
            runs.append(i)
        if last is not None:
            biggest = max(biggest, (abs(delta-last), i))
        require(delta != 0, "Unexpected tie")
        wins += delta > 0
        if i % 100 == 0:
            count, net = profile["points"][i//100]
            require(n == count and abs(delta-net) < 1e-7, f"Wrong chart at {name} {v}")
        if name == "fit-FR" and i in (6580, 6581):
            example = profile["example"][i-6580]
            balance = [math.fsum(v-a for p,a in zip(seq,y,strict=True) if p < v)
                       - charges[arm]["charge"] for seq,arm in [(s,"standard"),(t,"micro")]]
            require(n == example["n"] and abs(delta-example["net"]) < 1e-7 and
                    all(abs(x-z) < 1e-7 for x,z in zip(balance,example["balance"],strict=True)),
                    "French balance mismatch")
            print(f"  France {v:.2f}  Standard {balance[0]:.2f}  micro {balance[1]:.2f}"
                  f"  change {delta:+.2f}  different actions {n}")
        last = delta
    require(runs == profile["runs"] and wins == profile["wins"], f"Grid mismatch: {name}")
    if name == "fit-FR":
        require(biggest[1] == 6581, "Largest change moved")
        require(all(not 60 <= p < 60.01 for seq in (s,t) for p in seq), "Unexpected switch at 60")
        gains = [round(net, 2) for *_, net in curve.evaluate([60,60.01])]
        require(gains == [174.77,174.65], "French comparison at 60 changed")
        print("  No switch from 60 to 60.01. Micro's leads:", *gains)
        changed = one_extra_hour(s, t, y)
        print(f"  One new operating hour. Its bill was {y[changed]:.2f} EUR.")
    print(f"{name:15}  micro wins {wins:5} of 15001 values, {len(runs)-1} changes of winner")


def replay(folder, markets, transfer):
    evidence = json.loads(checked("weeks.json"))
    html = (HERE.parent/"docs/Value.html").read_text(encoding="utf-8")
    profiles = json.loads(re.search(r'id="profiles">([^<]+)</script>', html)[1])
    forecasts = load("forecasts.csv")
    curves = 0
    for market in markets:
        panel = prices(market, folder / (market+".csv"))
        test = panel[57*168:]
        y = [a for _,a in test]
        signal = match(forecasts[market], [d.strftime("%Y-%m-%dT%H") for d,_ in test], ARMS)
        train = [a for _,a in panel[4*168:56*168]]
        signal["clock"] = [mean(train[h::24]) for h in range(24)] * 91
        expected = evidence["direct"][market]
        bills = expected["bills"]
        require({"bills": bills, **summarize(signal, y)} == expected, market+" weekly mismatch")
        name = "fit-"+market
        grid(name, profiles[name], bills, signal["standard"], signal["micro"], y)
        curves += 1
    if transfer:
        spring, summer = panels(folder)
        references = load("spring.csv")
        early = [r["utc"] for r in spring]
        later = [r["utc"] for r in summer]
        for ref, rows in references.items():
            require([r["utc"] for r in rows] == early, "Spring timestamps differ")
            x = [float(r["eur_per_mwh"]) for r in rows]
            prior = match(forecasts[ref][:len(early)], early, ARMS[:2])
            raw = match(forecasts[ref][len(early):], later, ARMS[:2])
            for zone in (m for m in ZONES if ZONES[m] == ref):
                local = [float(r[zone]) for r in spring]
                y = [float(r[zone]) for r in summer]
                adjusted = correction(x, local, raw)
                rebuilt = {"folds": folds(x, local, prior), **summarize(raw | adjusted, y)}
                require(rebuilt == evidence["sites"][zone], zone+" weekly mismatch")
                name = "local-"+zone
                grid(name, profiles[name], evidence["reference"][ref],
                     adjusted["cal_s"], adjusted["cal_t"], y)
                curves += 1
    require(curves == len(markets) + 8*transfer, "Missing market")
    print(f"Matched {curves*8} scenarios and checked {curves*15001:,} grid points.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path, help="Local directory containing the source CSV files")
    cli.add_argument("--only", choices=[*MARKETS, "transfer"], help="Check a subset")
    args = cli.parse_args()
    markets = MARKETS if not args.only else ([args.only] if args.only in MARKETS else [])
    replay(args.folder, markets, args.only in (None, "transfer"))
