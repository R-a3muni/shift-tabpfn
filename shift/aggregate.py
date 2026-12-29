"""Optional, offline reduction of private v4 receipts and local price panels.

The public audit begins at the weekly statistics produced by this file.
No HTTP, model calls, raw prices or individual predictions in the output.
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

VALUES = (0, 20, 40, 60, 80, 100, 120, 150)
ARMS = ("standard", "micro", "mini", "medium")
ZONES = dict.fromkeys(("FR", "ES", "IT_NORD", "PL"), "DE-LU")
ZONES.update(dict.fromkeys(("EE", "FI", "LT", "LV"), "DK2"))
MARKETS = ("FR", "NP", "BE", "PJM")
PRICE_SHA = {
    "spring8": "653f5a8dd0696a43e952e4c34b82c62a6d7df69662efafe552c99edd062d6f22",
    "summer8": "b89386df71210ab696f071daf77655a9c1e9d4f19bda21c4286598d1c13c44ae",
    "FR": "5e1f29f799e00726373b727a0de15dca54ac450751f41dcceea24a01e28d3c63",
    "NP": "58af55724f8bc0884c28f90a3e055d8d76f6da296c736d26244be6f614686fd0",
    "BE": "e48fe78e26a3d28dd4c71ecbb8650de788a57859cc79d7aeb9b3f490f52c6a59",
    "PJM": "54298fb1ccf497f4e35d6a1b35a7d05db1b24dc7143c42f1cce29058b78d3c2e",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def prices(directory, name):
    raw = (directory / (name + ".csv")).read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(raw).hexdigest() == PRICE_SHA[name], f"Price archive changed: {name}")
    return list(csv.DictReader(raw.decode("ascii").splitlines()))


def meter(receipt):
    t, s = receipt["tokens"], receipt["seconds"]
    require(t == receipt["daily_delta"] == receipt["monthly_delta"] and
            type(t) is int and t >= 0 and math.isfinite(s) and s > 0, "Invalid receipt")
    return {"tokens": t, "seconds": s}


def batches(folder, market, arms, season):
    """Pair original batches by market, input hashes, fit identity and timestamps."""
    prediction = {a: [] for a in arms}
    bills = {a: {"predict": []} for a in arms}
    truth, times, fits, fingerprint = [], [], {}, None
    for w in range(1, 13 if season == "spring" else 14):
        x_hash = None
        for arm in arms:
            file_arm = "thinking" if arm == "micro" and season != "direct" else arm
            path = folder / f"{market}-{file_arm}-w{w:02d}.json"
            row = json.loads(path.read_bytes())
            mode = "standard" if arm == "standard" else "thinking"
            meta = row["metadata"]
            require(row["model"] == "v4_default" and meta["billing_model_version"] == "v4"
                    and meta["execution_mode"] == mode, "Wrong model")
            if season == "spring":
                require((row["dataset"], row["split"], row["mode"]) ==
                        (market, f"w{w:02d}", mode), "Wrong pilot")
            elif season == "summer":
                require((row["zone"], row["week"], row["mode"]) ==
                        (market, w, mode), "Wrong service")
            else:
                require((row["market"], row["week"], row["arm"]) ==
                        (market, w, arm), "Wrong direct run")
            fingerprint = fingerprint or row["train_sha256"]
            x_hash = x_hash or row["x_sha256"]
            require(fingerprint == row["train_sha256"] and x_hash == row["x_sha256"],
                    "Unpaired feature tables")
            bills[arm]["predict"].append(meter(row["predict_receipt"]))
            if season == "summer":
                stamp, forecast = row["fit_utc"], row["p"]
            else:
                expected = None if arm == "standard" else {"effort": arm, "metric": "rmse"}
                require(row["config"] == expected, "Wrong effort")
                fit = row["fit_receipt"]
                stamp = fit["utc"]
                fit_meter = meter(fit)
                require(bills[arm].setdefault("fit", fit_meter) == fit_meter, "Fit bill drift")
                if season == "direct":
                    bills[arm]["worker_s"] = fit["timings"]["fit_s"]
                forecast = [r["p"] for r in row["rows"]]
                actual = [r["y"] for r in row["rows"]]
                ids = [r["id"] for r in row["rows"]]
                if arm == arms[0]:
                    truth.extend(actual)
                    times.extend(ids)
                require(actual == truth[-168:] and ids == times[-168:], "Unpaired observations")
            require(fits.setdefault(arm, stamp) == stamp, "Fit changed")
            require(len(forecast) == 168 and all(map(math.isfinite, forecast)), "Bad week")
            prediction[arm].extend(forecast)
    return prediction, bills, times, truth, (fits, fingerprint)


def weekly(values):
    values = list(values)
    require(len(values) == 2184, "Expected 13 complete weeks")
    return [math.fsum(values[i:i+168]) for i in range(0, 2184, 168)]


def summarize(signal, actual):
    squared = {k: weekly((p-y)**2 for p, y in zip(series, actual, strict=True))
               for k, series in signal.items()}
    scenarios = {}
    for v in VALUES:
        run = {k: [p < v for p in series] for k, series in signal.items()}
        margin = [v-y for y in actual]
        gross = {k: weekly(m*g for m, g in zip(actions, margin, strict=True))
                 for k, actions in run.items()}
        gross["on"] = weekly(margin)
        item = {"gross": gross}
        base = run["standard"]
        item["changed"] = sum(s != t for s, t in zip(base, run["micro"], strict=True))
        if "cal_s" in run:
            corrected = run["cal_s"]
            item["changed_cal"] = sum(s != t for s, t in zip(corrected, run["cal_t"], strict=True))
            for name, a, b in (("oracle", "standard", "micro"), ("cal_oracle", "cal_s", "cal_t")):
                gross[name] = weekly(max(s*g, t*g) for s, t, g in
                                     zip(run[a], run[b], margin, strict=True))
            # Decompose corrected Standard minus the free raw hourly chooser.
            parts = [[], [], []]
            for s, t, c, g in zip(base, run["micro"], corrected, margin, strict=True):
                delta = c*g - max(s*g, t*g)
                parts[2 if s != t else 0 if delta > 0 else 1].append(abs(delta))
            item["recovery_loss_disagreement"] = list(map(math.fsum, parts))
        else:
            item["same"] = all(actions == base for actions in run.values())
        scenarios[str(v)] = item
    return {"squared_error": squared, "values": scenarios}


def direct(root, market):
    folder = root / ("results" if market in ("FR", "NP") else "transfer")
    forecasts, bills, ids, y, _ = batches(folder, market, ARMS, "direct")
    data = prices(root / "data", market)
    require(ids == [r["stamp"] for r in data[57*168:]] and
            y == [float(r["price"]) for r in data[57*168:]], "Direct outcomes differ")
    train = [float(r["price"]) for r in data[4*168:56*168]]
    forecasts["clock"] = [mean(train[h::24]) for h in range(24)] * 91
    return {"bills": bills, **summarize(forecasts, y)}


def correction(x, y, forecast):
    """Fit 24 local regressions, each using only completed spring observations."""
    require(len(x) == len(y) and len(x) >= 48 and len(x) % 24 == 0, "Invalid calibration")
    fits = []
    for h in range(24):
        a, b = x[h::24], y[h::24]
        mx, my = math.fsum(a)/len(a), math.fsum(b)/len(b)
        var = math.fsum((p-mx)**2 for p in a)
        slope = (math.fsum((p-mx)*(q-my) for p, q in zip(a, b, strict=True))/var
                 if max(a) != min(a) else 0)
        fits.append((my-slope*mx, slope, my))
    result = {}
    for arm, key in zip(ARMS[:2], ("cal_s", "cal_t"), strict=True):
        result[key] = [fits[i%24][0] + fits[i%24][1]*p for i, p in enumerate(forecast[arm])]
    result["local"] = [r[2] for r in fits] * (len(result["cal_s"])//24)
    return result


def folds(x, y, prior):
    gains = {str(v): [] for v in VALUES}
    for first in (0, 672, 1344):
        last = first + 672
        hold = {arm: p[first:last] for arm, p in prior.items()}
        fold = correction(x[:first]+x[last:], y[:first]+y[last:], hold)
        for v in VALUES:
            s, t = (math.fsum(v-q for p, q in zip(fold[k], y[first:last], strict=True) if p < v)
                    for k in ("cal_s", "cal_t"))
            gains[str(v)].append(round(t-s, 8))
    return gains


def build(panel, receipts, four):
    spring, summer = prices(panel, "spring8"), prices(panel, "summer8")
    reference, sites = {}, {}
    for ref in dict.fromkeys(ZONES.values()):
        prior, bills, ids, x, identity = batches(receipts, ref, ARMS[:2], "spring")
        forecast, usage, _, _, reused = batches(receipts / "season", ref, ARMS[:2], "summer")
        require(identity == reused and ids == [r["utc"] for r in spring], "Reference mismatch")
        for arm, meter_set in bills.items():
            meter_set["pilot"] = meter_set.pop("predict")
            meter_set["predict"] = usage[arm]["predict"]
        reference[ref] = bills
        for zone, source in ZONES.items():
            if source != ref:
                continue
            y = [float(r[zone]) for r in spring]
            gains = folds(x, y, prior)
            corrected = correction(x, y, forecast)
            result = summarize(forecast | corrected, [float(r[zone]) for r in summer])
            sites[zone] = {"folds": gains, **result}
    return {"reference": reference, "sites": sites,
            "direct": {m: direct(four, m) for m in MARKETS}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("panel", "receipts", "four", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    result = build(args.panel, args.receipts, args.four)
    with args.output.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(result, out, sort_keys=True, allow_nan=False, separators=(",", ":"))
        out.write("\n")
