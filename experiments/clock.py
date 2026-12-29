"""Run the missing time arms. Needs tabpfn-client, pandas and an authorized token.

    python -B clock.py KEYFILE PRICES_DIR OUT.jsonl [--third] [--markets FR NP BE PJM]

Every finished event is appended to OUT.jsonl. Finished arms are skipped on restart.
"""

import argparse
import json
import math
import sys
import time
from datetime import datetime
from pathlib import Path
from statistics import mean

from paired import COLUMNS, START, prepare

ARMS = {
    "S+clock": dict(thinking_mode=False),
    "T+time": dict(thinking_mode=True, thinking_effort="micro", thinking_metric="rmse",
                   time_col="clock"),
    "T+clock": dict(thinking_mode=True, thinking_effort="micro", thinking_metric="rmse"),
}
NEED = {"S+clock": 170_000, "T+time": 270_000, "T+clock": 270_000}


def clock(market, stamp):
    first = datetime.fromisoformat(START[market])
    return int((datetime.fromisoformat(stamp) - first).total_seconds() // 3600)


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("keyfile", type=Path)
    cli.add_argument("prices", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--third", action="store_true")
    cli.add_argument("--markets", nargs="+", default=["FR", "NP", "BE", "PJM"])
    args = cli.parse_args()

    import pandas as pd
    import tabpfn_client
    from tabpfn_client import TabPFNRegressor
    from tabpfn_client.client import ServiceClient

    token = args.keyfile.read_text(encoding="utf-8-sig").strip()
    tabpfn_client.set_access_token(token)

    def meter():
        u = ServiceClient.get_api_usage(token)
        return u["daily_tokens_used"], u["monthly_tokens_used"], u["daily_token_limit"]

    done = {}
    if args.out.exists():
        for line in args.out.read_text(encoding="utf-8").splitlines():
            e = json.loads(line)
            done[(e["market"], e["arm"])] = done.get((e["market"], e["arm"]), 0) + 1

    def measured(call):
        before = meter()
        start = time.perf_counter()
        value = call()
        elapsed = time.perf_counter() - start
        after = meter()
        tokens = after[0] - before[0]
        return value, {"seconds": elapsed, "tokens": tokens,
                       "meter_ok": tokens >= 0 and after[1] - before[1] == tokens}

    def frame(market, rows):
        x = pd.DataFrame([x for _, x, _ in rows], columns=COLUMNS)
        x["clock"] = [clock(market, stamp) for stamp, _, _ in rows]
        return x

    arms = ["S+clock", "T+time"] + (["T+clock"] if args.third else [])
    passes = [arms[:2], arms[2:]] if args.third else [arms]
    for wave in passes:
        for market in args.markets:
            train, batches = prepare(market, args.prices / f"{market}.csv")
            for arm in wave:
                if done.get((market, arm), 0) == 14:
                    print("skip", market, arm, flush=True)
                    continue
                if done.get((market, arm), 0):
                    sys.exit(f"{market} {arm}: partial record. Inspect before retrying.")
                used, _, limit = meter()
                if limit - used < NEED[arm]:
                    sys.exit(f"stopped before {market} {arm}: {limit - used:,} tokens left today")
                model = TabPFNRegressor(model_path="v4_default", **ARMS[arm])
                x = frame(market, train)
                y = pd.Series([r[2] for r in train], name="target")
                _, bill = measured(lambda: model.fit(x, y))
                fit = getattr(model, "fit_timings_", None) or {}
                events = [dict(market=market, arm=arm, stage="fit", week=0, **bill,
                               server_fit_s=fit.get("fit_s"),
                               when=time.strftime("%Y-%m-%dT%H:%M:%S%z"))]
                print(market, arm, "fit", round(bill["seconds"], 1), bill["tokens"], flush=True)
                for index, batch in enumerate(batches, 1):
                    xb = frame(market, batch)
                    pred, bill = measured(lambda: model.predict(xb, output_type="mean"))
                    hourly = [(stamp, actual, float(p)) for (stamp, _, actual), p
                              in zip(batch, pred, strict=True)]
                    if not all(math.isfinite(p) for _, _, p in hourly):
                        sys.exit("Non-finite prediction")
                    errors = [p - actual for _, actual, p in hourly]
                    events.append(dict(market=market, arm=arm, stage="predict", week=index,
                                       **bill, rmse=math.sqrt(mean(e * e for e in errors)),
                                       hourly=hourly))
                with args.out.open("a", encoding="utf-8") as out:
                    for e in events:
                        out.write(json.dumps(e, allow_nan=False) + "\n")
                sq = [(p - a) ** 2 for e in events[1:] for _, a, p in e["hourly"]]
                print(market, arm, "RMSE", round(math.sqrt(mean(sq)), 3),
                      "tokens", sum(e["tokens"] for e in events),
                      "seconds", round(sum(e["seconds"] for e in events), 1), flush=True)


if __name__ == "__main__":
    main()
