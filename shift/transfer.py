"""Reproduce the five-market test in experiments/TRANSFER.md."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import http.client
import io
import json
import math
from pathlib import Path
from statistics import mean
import time

from aggregate import VALUES, correction, require
from hourly import checked, load, match
from skip import should_buy, update_radius
from verify import fee, usage

MARKETS = {"AT":4170, "CH":259, "CZ":261, "HU":262, "SI":260}
LEDGER = Path(__file__).parent / "data" / "transfer.csv"
BASES = ("standard", "micro", "mixed", "clock", "on", "off")


def prices(folder, code, stamps, download):
    """Only public SMARD weekly responses. Never send local data or follow redirects."""
    data = {}
    for week in range(27):
        name = f"{code}_DE_hour_{1743372000000 + 604800000*week}.json"
        path = folder / name
        if download and not path.exists():
            conn = http.client.HTTPSConnection("www.smard.de", timeout=30)
            try:
                conn.request("GET", f"/app/chart_data/{code}/DE/{name}")
                response = conn.getresponse()
                require(response.status == 200, f"HTTP {response.status} for {name}")
                body = response.read(100000)
                require("series" in json.loads(body), f"Invalid file {name}")
                with path.open("xb") as f:
                    f.write(body)
            finally:
                conn.close()
            time.sleep(.25)
        for ms, y in json.loads(path.read_bytes())["series"]:
            dt = datetime.fromtimestamp(ms/1000, timezone.utc)
            stamp = dt.strftime("%Y-%m-%dT%HZ")
            require(ms % 3600000 == 0 and stamp not in data, f"Unexpected hour {stamp}")
            data[stamp] = y
    require(all(t in data and data[t] is not None and math.isfinite(data[t]) for t in stamps),
            f"Incomplete price panel {code}")
    return [float(data[t]) for t in stamps]


def purchase(s, t, values, mixed=False):
    radius = None
    buys = []
    for week in range(13):
        start = week*168
        batch = s[start:start+168]
        if mixed:
            buy = week == 0 or any(min(batch) < v <= max(batch) for v in values)
        else:
            buy = any(should_buy(batch, v, radius) for v in values)
        buys.append(buy)
        if buy and not mixed:
            radius = update_radius(radius, batch, t[start:start+168])
    return buys


def compute(folder, download):
    rows = []
    refs = load("reference.csv")["DE-LU"]
    predictions = load("forecasts.csv")["DE-LU"]
    dates = [r["stamp"] for r in predictions]
    expected = [r["utc"] for r in refs if "2025-03-31T00Z" <= r["utc"] < "2025-06-23T00Z"
                or "2025-06-30T00Z" <= r["utc"] < "2025-09-29T00Z"]
    require(dates == expected and len(dates) == 4200, "Wrong calendar")
    history = {r["utc"]: float(r["eur_per_mwh"]) for r in refs}
    fit = [history[t] for t in dates[:2016]]
    signal = match(predictions[2016:], dates[2016:], ("standard", "micro"))
    bills = json.loads(checked("weeks.json"))["reference"]["DE-LU"]
    cost = usage(bills)
    m = bills["micro"]
    standard = cost["standard"]["charge"]
    for market, code in MARKETS.items():
        panel = prices(folder, code, dates, download)
        fingerprint = hashlib.sha256("".join(f"{d},{p:.2f}\n" for d,p in
                                              zip(dates,panel,strict=True)).encode()).hexdigest()
        local = correction(fit, panel[:2016], signal)
        s, t = local["cal_s"], local["cal_t"]
        common = sum(purchase(s,t,VALUES))
        for v in VALUES:
            plans = {k: purchase(s,t,[v], k == "mixed") for k in ("screen","mixed")}
            actual = panel[2016:]
            margin = [v-y for y in actual]
            def income(forecasts):
                return math.fsum(g for p,g in zip(forecasts,margin,strict=True) if p < v)
            row = dict(market=market, value=v, shared_calls=common,
                       standard=income(s)-standard, micro=income(t)-cost["micro"]["charge"],
                       clock=income(local["local"]), on=math.fsum(margin), off=0)
            changes = [i for i in range(len(t)) if (s[i]<v) != (t[i]<v)]
            row["changes"] = len(changes)
            for name, buys in plans.items():
                applied = [b if buys[i//168] else a for i,(a,b) in enumerate(zip(s,t,strict=True))]
                charge = fee(m["fit"]) + math.fsum(fee(x) for x,b in zip(m["predict"],buys,strict=True) if b)
                missed = [dates[2016+i] for i in changes if not buys[i//168]]
                row.update({name:income(applied)-standard-charge, name+"_calls":sum(buys),
                            name+"_weeks":"".join("T" if b else "S" for b in buys),
                            name+"_misses":len(missed), name+"_utc":" ".join(missed)})
            rows.append(dict(row, source_sha256=fingerprint))
    return rows, standard


def report(rows, standard):
    require(len(rows) == 40, "Incomplete orders")
    count = lambda key: sum(r[key] for r in rows)
    for k in ("screen","mixed"):
        print(k, "skipped",520-count(k+"_calls"),"of 520, misses",count(k+"_misses"),
              "of",count("changes"))
    print("Shared micro requests", count("shared_calls")//8, "of 65")
    print("Action test", count("screen_calls") <= 260 and count("screen_misses") == 0)
    for sunk in (False,True):
        passed = True
        for other in BASES:
            extra = standard if sunk and other not in ("standard","mixed") else 0
            gains = [mean(r["screen"]-r[other]+extra for r in rows if r["market"] != drop)
                     for drop in (None,*MARKETS)]
            passed &= min(gains) > 0
            print(f"{other:10} mean {gains[0]:+.4f} EUR, worst omission {min(gains[1:]):+.4f}")
        print("Economics", "Standard already required" if sunk else "full cost", passed)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--download", action="store_true", help="Fetch missing weekly JSONs from SMARD")
    cli.add_argument("--export", type=Path, help="Write a new CSV instead of verifying the published one")
    args = cli.parse_args()
    if args.download:
        args.folder.mkdir(parents=True, exist_ok=True)
    results, bill = compute(args.folder, args.download)
    output = io.StringIO()
    writer = csv.DictWriter(output,fieldnames=list(results[0]),lineterminator="\n")
    writer.writeheader()
    for r in results:
        writer.writerow({k:f"{x:.6f}" if isinstance(x,float) else x for k,x in r.items()})
    if args.export:
        with args.export.open("x", encoding="ascii", newline="") as file:
            file.write(output.getvalue())
    else:
        require(output.getvalue() == LEDGER.read_text(encoding="ascii"), "Ledger differs")
    report(results,bill)
