"""Rebuild both ledgers from weekly measurements. No network or credentials."""
import csv
import hashlib
import io
import json
import math
import random
from pathlib import Path
from statistics import mean

from aggregate import ARMS, MARKETS, VALUES, ZONES, require
from before_budget import budget, grouped_budget

DATA = Path(__file__).resolve().parent / "data"
SHA = {
    "contracts.csv": "1c78e8c422f2ad27c88d919fe469d22af17edc4f5e606d59626b51efb0bf2994",
    "native.csv": "cd039ed483814c5ff77de5f68a483ba33f58837b9b3bb0c045afa5091827554e",
    "weeks.json": "57c745d025128137a03892887f5e789f95908f2d733f5a63d163a1a454b8f47b",
}
EFFORT = {"micro": 300, "mini": 900, "medium": 3600}
MODE = {"standard": "standard", "micro": "micro", "cal_s": "standard", "cal_t": "micro"}
BASELINES = (*MODE, "on", "off", "local")


def checked(name, folder=DATA):
    payload = (folder / name).read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(payload).hexdigest() == SHA[name], f"SHA-256 mismatch: {name}")
    return payload.decode("utf-8")


def check_table(text, computed, group, value):
    expected = {(r[group], str(r[value])): r for r in computed}
    require(len(expected) == len(computed), "Duplicate scenario")
    reader = csv.DictReader(io.StringIO(text))
    require(len(reader.fieldnames) == len(set(reader.fieldnames)), "Duplicate header")
    for row in reader:
        key = row[group], row[value]
        require(key in expected, f"Unexpected or duplicate row {key}")
        values = expected.pop(key)
        require(values.keys() == row.keys(), "CSV schema changed")
        for field, result in values.items():
            ok = (str(result) == row[field] if isinstance(result, (str, bool))
                  else abs(float(row[field])-result) <= 1e-6)
            require(ok, f"Mismatch at {key}, {field}")
    require(not expected, "Missing rows")


def fee(meter):
    seconds, tokens = meter["seconds"], meter["tokens"]
    require(math.isfinite(seconds) and seconds >= 0 and type(tokens) is int and tokens >= 0,
            "Invalid time or token count")
    return 10 * (seconds/3600 + tokens/1_000_000)


def usage(bills):
    totals = {}
    for arm, b in bills.items():
        require(len(b["predict"]) == 13, "Missing forecast bill")
        fit = b["fit"]
        row = dict(fit_seconds=fit["seconds"], fit_tokens=fit["tokens"],
                   predict_seconds=math.fsum(t["seconds"] for t in b["predict"]),
                   predict_tokens=sum(t["tokens"] for t in b["predict"]),
                   charge=fee(fit) + math.fsum(map(fee, b["predict"])))
        if "pilot" in b:
            require(len(b["pilot"]) == 12, "Missing pilot bill")
            row["pilot"] = fee(fit) + math.fsum(map(fee, b["pilot"]))
        if "worker_s" in b and arm in EFFORT:
            row["worker_seconds"] = b["worker_s"]
            row["budget_seconds"] = EFFORT[arm]
            row["fraction"] = b["worker_s"] / EFFORT[arm]
        totals[arm] = row
    return totals


def rmse(site):
    result = {}
    for name, squared in site["squared_error"].items():
        require(len(squared) == 13 and all(math.isfinite(v) and v >= 0 for v in squared),
                "Incomplete squared errors")
        result[name] = math.sqrt(math.fsum(squared) / 2184)
    return result


def choose(gains, extra):
    require(len(gains) == 3 and all(map(math.isfinite, [*gains, extra])), "Invalid pilot")
    return "micro" if sum(x > 0 for x in gains) >= 2 and math.fsum(gains) > extra else "standard"


def subtract(series, costs):
    require(len(series) == 13 and all(map(math.isfinite, series)), "Incomplete weeks")
    return [v-fee(m) for v, m in zip(series, costs, strict=True)]


def transfer_row(zone, v, site, bills, totals):
    entry = site["values"][str(v)]
    pick = choose(site["folds"][str(v)], totals["micro"]["pilot"]-totals["standard"]["pilot"])
    pilot = math.fsum(a["pilot"] for a in totals.values())
    weekly = dict(entry["gross"], off=[0.0]*13)
    net = {k: math.fsum(seq) for k, seq in weekly.items()}
    for k, arm in MODE.items():
        weekly[k] = subtract(weekly[k], bills[arm]["predict"])
        net[k] = math.fsum(weekly[k])-fee(bills[arm]["fit"])
    weekly["rule"] = weekly["cal_s" if pick == "standard" else "cal_t"]
    net["rule"] = math.fsum(weekly["rule"])-pilot
    plus, loss, gap = entry["recovery_loss_disagreement"]
    require(abs(plus-loss-gap-totals["standard"]["charge"]-net["cal_s"]+net["oracle"]) < 1e-6,
            "Action breakdown failed")
    row = dict(zone=zone, value=v, standard_net=net["cal_s"], thinking_net=net["cal_t"],
               advance_choice=pick, rule_net=net["rule"], pilot_both=pilot,
               raw_standard_net=net["standard"], raw_micro_net=net["micro"],
               free_raw_hourly_max=net["oracle"], free_corrected_hourly_max=net["cal_oracle"],
               local_hour_mean_net=net["local"], raw_changed_hours=entry["changed"],
               corrected_changed_hours=entry["changed_cal"])
    return row, net, weekly


def contrast(records, a, b, resample=False):
    # Keep one-time costs fixed when deleting or resampling entire calendar weeks.
    diff = [net[a]-net[b] for _, net, _ in records]
    weeks = [mean(w[a][i]-w[b][i] for _, _, w in records) for i in range(13)]
    zones = [mean(d for d, (row, _, _) in zip(diff, records) if row["zone"] != z) for z in ZONES]
    result = dict(mean=mean(diff), worst_drop_zone=min(zones), worst_drop_week=mean(diff)-max(weeks))
    if resample:
        rng = random.Random(81229)
        draws = []
        fixed = math.fsum(weeks)-mean(diff)
        for _ in range(10_000):
            starts = [rng.randrange(13) for _ in range(5)]
            sample = [weeks[(s+j) % 13] for s in starts for j in range(3)]
            draws.append(math.fsum(sample[:13])-fixed)
        draws.sort()
        result["sensitivity_95"] = [draws[249], draws[9749]]
    return result


def transfer(data):
    sites, ref = data["sites"], data["reference"]
    require(sites.keys() == ZONES.keys() and set(ref) == set(ZONES.values()), "Missing markets")
    costs = {k: usage(b) for k, b in ref.items()}
    records = [transfer_row(z, v, sites[z], ref[r], costs[r]) for z, r in ZONES.items() for v in VALUES]
    rows = [r for r, _, _ in records]
    pairs = [(r["zone"], r["standard_net"], r["thinking_net"]) for r in rows]
    bought = [r for r in rows if r["advance_choice"] == "micro"]
    stats = budget((s, t) for _, s, t in pairs)
    selected_wins = sum(r["thinking_net"] > r["standard_net"] for r in bought)
    missed = stats["thinking_wins"] - selected_wins
    correct = sum((r["thinking_net"] > r["standard_net"]) == (r["advance_choice"] == "micro")
                  for r in rows)
    checks = {k: contrast(records, "rule", k, k in ("cal_s", "cal_t")) for k in BASELINES}
    passed = (0 < len(bought) < len(rows) and all(min(c["mean"], c["worst_drop_zone"],
              c["worst_drop_week"], c.get("sensitivity_95", [math.inf])[0]) > 0 for c in checks.values()))
    rotation = []
    for step in range(8):
        diff = []
        for i, (row, net, weekly) in enumerate(records):
            k = i - i%8 + (i+step)%8
            pick = rows[k]["advance_choice"]
            income = math.fsum(weekly["cal_s" if pick == "standard" else "cal_t"])
            diff.append(income-row["pilot_both"]-net["cal_s"])
        rotation.append(mean(diff))
    return rows, dict(passed=passed, bought=len(bought), selected_wins=selected_wins,
                      wins_after_pilot=sum(r["rule_net"] > r["standard_net"] for r in bought),
                      missed=missed, correct=correct, budget=stats, grouped=grouped_budget(pairs),
                      rule_minus=checks, rotation_minus_standard=rotation,
                      corrected_standard_vs_free_raw=contrast(records, "cal_s", "oracle"),
                      above_raw=sum(n["cal_s"] > n["oracle"] for _, n, _ in records),
                      means={k: mean(n[k] for _, n, _ in records) for k in records[0][1]},
                      usage=costs, rmse={z: rmse(site) for z, site in sites.items()})


def direct_row(market, site, v):
    entry = site["values"][str(v)]
    energy = {k: math.fsum(seq) for k, seq in entry["gross"].items()}
    net, weekly = {}, {}
    for arm in ARMS:
        meter = site["bills"][arm]
        weekly[arm] = subtract(entry["gross"][arm], meter["predict"])
        net[arm] = math.fsum(weekly[arm])-fee(meter["fit"])
    diff = net["micro"]-net["standard"]
    drops = [diff-t+s for t, s in zip(weekly["micro"], weekly["standard"], strict=True)]
    first, second, *_ = sorted(ARMS, key=net.get, reverse=True)
    control = max(net["standard"], energy["clock"], energy["on"], 0)
    return dict(market=market, currency="USD" if market == "PJM" else "EUR", v=v,
                **net, clock=energy["clock"], gross_delta=energy["micro"]-energy["standard"],
                net_delta=diff, changed=entry["changed"], drop_min=min(drops), drop_max=max(drops),
                best=first, lead=net[first]-net[second], all_same=entry["same"],
                always_on=energy["on"], off=0, micro_vs_controls=net["micro"]-control,
                any_thinking_vs_controls=max(net[k] for k in ARMS[1:])-control,
                clock_gross_win=energy["clock"] > max(energy[k] for k in ARMS))


def direct(data):
    require(set(data) == set(MARKETS), "Unexpected direct markets")
    rows = [direct_row(m, data[m], v) for m in MARKETS for v in VALUES]
    def reversals(key):
        return [m for m in MARKETS if {1, -1} <=
                {(r[key] > 0)-(r[key] < 0) for r in rows if r["market"] == m}]
    return rows, dict(winners={a: sum(r["best"] == a for r in rows) for a in ARMS},
                      narrow_thinking_wins=sum(r["best"] != "standard" and r["lead"] < 1 for r in rows),
                      clock_net_wins=sum(r["clock"] > r[r["best"]] for r in rows),
                      same=sum(r["all_same"] for r in rows),
                      clock_gross_wins=sum(r["clock_gross_win"] for r in rows),
                      net_reversals=reversals("net_delta"), gross_reversals=reversals("gross_delta"),
                      beats_controls=[[r["market"], r["v"]] for r in rows if r["any_thinking_vs_controls"] > 0],
                      markets={m: dict(usage=usage(s["bills"]), rmse=rmse(s)) for m, s in data.items()})


def verify():
    evidence = json.loads(checked("weeks.json"))
    first, pilot = transfer(evidence)
    second, local = direct(evidence["direct"])
    check_table(checked("contracts.csv"), first, "zone", "value")
    check_table(checked("native.csv"), second, "market", "v")
    return {"verified_rows": [len(first), len(second)], "transfer": pilot, "direct": local}


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2, allow_nan=False))
