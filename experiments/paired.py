"""Rebuild one price panel offline. Pass an authorized estimator to run() for a new study."""

import argparse
import csv
import hashlib
import math
import time
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean, median, pstdev


MODES = ("standard", "micro", "mini", "medium")
ORDER = {"FR": MODES, "NP": MODES[::-1],
         "BE": ("medium", "standard", "micro", "mini"),
         "PJM": ("medium", "standard", "micro", "mini"),
         "DE-LU": MODES[:2], "DK2": MODES[:2]}
REFERENCE = {
    "DE-LU": "6a35561f046ea82fc49d638c8ce3346d2e849ab2cf38039faafbeba264c4e804",
    "DK2": "b306a9de4cf555b89c8240e63db274670d39a6d5f4f26c507d36cf52be015785",
}
START = {"FR": "2015-08-24", "NP": "2017-08-21", "BE": "2013-08-26", "PJM": "2014-08-25"}
COLUMNS = ("hour dow month weekend sin_hour cos_hour sin_year cos_year "
           "p14 p21 p28 median profile level spread").split()
# SHA-256 of the extracted panel, then SHA-256 of the joined training and batch digests.
CHECKS = {
    "FR": ("5e1f29f799e00726373b727a0de15dca54ac450751f41dcceea24a01e28d3c63",
           "4a22c9296f2f69c1b7d39e8162f2f6667c3aafaff891f536708a0363207d489b"),
    "NP": ("58af55724f8bc0884c28f90a3e055d8d76f6da296c736d26244be6f614686fd0",
           "198d24081318857a85b11c599137d6ec4b96490fc4b3b08747346d3bd052b053"),
    "BE": ("e48fe78e26a3d28dd4c71ecbb8650de788a57859cc79d7aeb9b3f490f52c6a59",
           "d7169908f570c03efc10aca9a14f23e886be0343adc527615d6ab2cb680817c7"),
    "PJM": ("54298fb1ccf497f4e35d6a1b35a7d05db1b24dc7143c42f1cce29058b78d3c2e",
            "7fa4e77157c0874e6444835bc237a60f1af37ab8729450156b2ea339ce5c400d"),
}


def digest(text):
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def prices(market, path):
    """Read the first two source columns. Timestamps denote benchmark positions."""
    first = datetime.fromisoformat(START[market])
    panel = []
    with Path(path).open(encoding="utf-8-sig", newline="") as src:
        rows = csv.reader(src)
        next(rows)
        for row in rows:
            stamp = datetime.fromisoformat(row[0])
            if first <= stamp < first + timedelta(weeks=70):
                if stamp != first + timedelta(hours=len(panel)):
                    raise ValueError(f"Missing, duplicate or unordered hour at {stamp}")
                panel.append((stamp, float(row[1])))
    text = "stamp,price\n" + "".join(f"{t:%Y-%m-%dT%H},{y}\n" for t, y in panel)
    if len(panel) != 11760 or digest(text) != CHECKS[market][0]:
        raise ValueError(f"{market}: unexpected hourly price panel")
    return panel


def week(panel, number):
    """Build 168 hourly rows using only prices known before Saturday 00:00."""
    monday = number * 168
    lock = monday - 48
    recent = [y for _, y in panel[lock - 168:lock]]
    level, spread = mean(recent), pstdev(recent)
    profile = [mean(recent[h::24]) for h in range(24)]
    for i in range(monday, monday + 168):
        t, y = panel[i]
        day = math.tau * t.hour / 24
        year = math.tau * (t.timetuple().tm_yday - 1) / 365.25
        lag = [panel[i - d * 24][1] for d in (14, 21, 28)]
        x = [t.hour, t.weekday(), t.month, int(t.weekday() >= 5), math.sin(day),
             math.cos(day), math.sin(year), math.cos(year), *lag, median(lag),
             profile[t.hour], level, spread]
        yield t.isoformat(timespec="hours"), tuple(round(a, 7) for a in x), y


def reference_panel(market, path):
    """Keep 28 days of lags before the first training Monday, in UTC."""
    first = datetime(2023, 12, 4)
    panel = []
    with Path(path).open(encoding="ascii", newline="") as src:
        for row in csv.DictReader(src):
            if row["market"] != market:
                continue
            stamp = datetime.strptime(row["utc"], "%Y-%m-%dT%HZ")
            if stamp >= first:
                if stamp != first + timedelta(hours=len(panel)):
                    raise ValueError(f"{market}: unexpected reference timestamp")
                panel.append((stamp, float(row["eur_per_mwh"])))
    if len(panel) != 95*168:
        raise ValueError("Incomplete reference source")
    return panel


def fingerprint(rows, labels=False):
    text = ",".join(COLUMNS) + "\n"
    text += "".join(",".join(map(str, x)) + "\n" for _, x, _ in rows)
    if labels:
        text += "target\n" + "".join(f"{y}\n" for _, _, y in rows)
    return digest(text)


def prepare(market, path):
    if market in REFERENCE:
        panel = reference_panel(market, path)
        # Stop on Friday, March 28. Leave a week between the two study windows.
        train = [r for w in range(4, 69) for r in week(panel, w)][:-48]
        batches = [list(week(panel, w)) for w in (*range(69,81), *range(82,95))]
        expected = REFERENCE[market]
    else:
        panel = prices(market, path)
        train = [r for w in range(4, 56) for r in week(panel, w)]
        batches = [list(week(panel, w)) for w in range(57, 70)]
        expected = CHECKS[market][1]

    hashes = [fingerprint(train, True), *(fingerprint(b) for b in batches)]
    if digest("|".join(hashes)) != expected:
        raise ValueError("Training or forecast inputs differ from the original study")
    return train, batches


def counters(usage):
    """Extract consistent integer counters from a client usage response."""
    names = ("daily_tokens_used", "monthly_tokens_used")
    if not isinstance(usage, dict) or any(type(usage.get(k)) is not int or usage[k] < 0
                                          for k in names):
        raise ValueError("This account does not expose daily and monthly token counters")
    return tuple(usage[k] for k in names)


def measured(call, meter):
    before = meter() if meter else None
    start = time.perf_counter()
    value = call()
    elapsed = time.perf_counter() - start
    tokens = None
    if meter:
        daily, monthly = meter()
        tokens = daily - before[0]
        if (any(type(x) is not int or x < 0 for x in (*before, daily, monthly))
                or tokens < 0 or monthly - before[1] != tokens):
            raise ValueError("Usage counters disagree or reset. Inspect this call before retrying.")
    fee = None if tokens is None else 10 * (tokens / 1e6 + elapsed / 3600)
    return value, {"seconds": elapsed, "tokens": tokens, "fee": fee}


def run(market, path, regressor, frame, series, meter=None):
    """Yield one fit and 13 direct or 25 reference predictions per mode."""
    train, batches = prepare(market, path)

    def features(rows):
        return frame([x for _, x, _ in rows], columns=COLUMNS)

    for arm in ORDER[market]:
        options = {"model_path": "v4_default", "thinking_mode": arm != "standard"}
        if arm != "standard":
            options.update(thinking_effort=arm, thinking_metric="rmse")
        model = regressor(**options)
        x, y = features(train), series([r[2] for r in train], name="target")
        _, bill = measured(lambda: model.fit(x, y), meter)
        fit = getattr(model, "fit_timings_", None) or {}
        yield dict(market=market, arm=arm, stage="fit", week=0, **bill,
                   server_fit_s=fit.get("fit_s"))
        for index, batch in enumerate(batches, 1):
            x = features(batch)
            pred, bill = measured(lambda: model.predict(x, output_type="mean"), meter)
            hourly = [(stamp, actual, float(p)) for (stamp, _, actual), p
                      in zip(batch, pred, strict=True)]
            if not all(math.isfinite(p) for _, _, p in hourly):
                raise ValueError("Non-finite prediction")
            errors = [p - actual for _, actual, p in hourly]
            yield dict(market=market, arm=arm, stage="predict", week=index, **bill,
                       mae=mean(map(abs, errors)), rmse=math.sqrt(mean(e*e for e in errors)),
                       hourly=hourly)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="Verify a local market CSV without any model calls.")
    cli.add_argument("market", choices=ORDER)
    cli.add_argument("csv", type=Path)
    args = cli.parse_args()
    training, test = prepare(args.market, args.csv)
    print(args.market, len(training), "training rows,", len(test), "weeks,",
          test[0][0][0], "through", test[-1][-1][0])
