"""Replay a weekly decision made after Standard and before requesting Thinking.

Run skip.py for the eight original values. Pass a directory containing the four
benchmark CSVs to also check every cent from 0 to 150 for micro. No network.
"""
import argparse
from bisect import bisect_left
import json
import math
from pathlib import Path
from statistics import mean


def max_saving(standard_cost, avoidable_thinking_costs):
    """Best possible saving vs always Thinking when actions stay unchanged.

    Enter the additional cost of Standard and all removable Thinking charges.
    Exclude the Thinking fit and first prediction here because both are required.
    A nonpositive result rules out savings from skipping alone at these rates.
    A forecast of future costs makes this a scenario, not a guarantee.
    """
    costs = tuple(avoidable_thinking_costs)
    if any(not math.isfinite(x) or x < 0 for x in (standard_cost, *costs)):
        raise ValueError("Expected finite nonnegative costs in one currency")
    return math.fsum(costs) - standard_cost


def _check_radius(radius):
    if radius is not None and (not math.isfinite(radius) or radius < 0):
        raise ValueError("Use None or a nonnegative finite radius")


def _near(distance, radius):
    return radius is None or distance <= radius


def should_buy(standard, value, radius=None):
    """Request Thinking for a first batch or near the run/stop threshold.

    Start each model pair and independent order with radius=None. Keep the
    old radius when skipping. Earlier differences are no guarantee for a
    new batch. This tests whether actions may change, not which earns more.
    """
    _check_radius(radius)
    batch = list(standard)
    if not batch or not math.isfinite(value) or not all(map(math.isfinite, batch)):
        raise ValueError("Expected finite Standard forecasts and a finite value")
    return _near(min(abs(x-value) for x in batch), radius)


def update_radius(radius, standard, thinking):
    """Use only the two aligned forecast vectors from a purchased batch."""
    _check_radius(radius)
    gaps = [abs(a-b) for a, b in zip(standard, thinking, strict=True)]
    if not gaps or not all(map(math.isfinite, gaps)):
        raise ValueError("Missing or non-finite forecast differences")
    return max(radius or 0.0, max(gaps))


def _distance(ordered, value):
    """Minimum distance to the threshold, using only Standard forecasts."""
    i = bisect_left(ordered, value)
    return min(abs(x-value) for x in ordered[max(0, i-1):i+1])


def _plan(batches, values):
    """One purchase per batch if any order needs it. Return purchase decisions.

    The historical Thinking vector is accessed only after the decision to buy.
    Supply a single value to simulate an independent order.
    """
    values = tuple(values)
    if not values or not all(map(math.isfinite, values)):
        raise ValueError("Missing or invalid production value")
    radius = None
    for standard, thinking in batches:
        distance = min(_distance(standard, v) for v in values)
        buy = _near(distance, radius)
        yield buy, distance, radius
        if buy:
            radius = update_radius(radius, standard, thinking)


def _batches(s, t):
    # Keep the pairing when sorting. The same Standard order works at all values.
    for i in range(0, len(s), 168):
        pairs = sorted(zip(s[i:i+168], t[i:i+168], strict=True), key=lambda pair: pair[0])
        yield tuple(zip(*pairs))


def _scores(site, arm, s, t, values, actual):
    """Yield weekly differences for scoring only, outside the purchase rule."""
    if actual is not None:
        from value import ValueCurve
        triples = list(zip(s, t, actual, strict=True))
        curves = [ValueCurve(triples[i:i+168]).evaluate(values)
                  for i in range(0, len(triples), 168)]
        for weeks in zip(*curves, strict=True):
            yield [(changes, gain) for _, changes, gain, _ in weeks]
    else:
        for v in values:
            gross = site["values"][str(v)]["gross"]
            yield [(sum((s[j] < v) != (t[j] < v) for j in range(i*168, (i+1)*168)),
                    b-a) for i, (a, b) in enumerate(zip(gross["standard"], gross[arm], strict=True))]


def _payouts(forecasts, actual, values):
    """Gross earnings in ascending value order, with the strict run threshold."""
    events = sorted(zip(forecasts, actual, strict=True))
    count, bill = 0, 0.0
    for v in values:
        while count < len(events) and events[count][0] < v:
            bill += events[count][1]
            count += 1
        yield count*v - bill


def _controls(site, s, values, actual, clock):
    if actual is None:
        for v in values:
            gross = site["values"][str(v)]["gross"]
            yield math.fsum(gross["standard"]), max(0, math.fsum(gross["on"]), math.fsum(gross["clock"]))
    else:
        bill = math.fsum(actual)
        for v, base, schedule in zip(values, _payouts(s, actual, values),
                                     _payouts(clock, actual, values), strict=True):
            yield base, max(0, schedule, len(actual)*v-bill)


def _market(name, site, arm, s, t, values, actual=None, clock=None):
    from verify import fee, usage
    costs = usage(site["bills"])
    standard = costs["standard"]["charge"]
    thinking = costs[arm]["charge"]
    meter = site["bills"][arm]
    fit = fee(meter["fit"])
    prices = list(map(fee, meter["predict"]))
    batches = list(_batches(s, t))
    summary = dict(orders=len(values), thinking_predictions=0, changed_hours=0,
                   missed_hours=0, deviating_orders=0, better_gross=0, worse_gross=0,
                   beats_standard=0, beats_thinking=0, beats_both=0,
                   beats_both_but_loses_to_off=0, beats_both_and_controls=0,
                   beats_thinking_if_standard_required=0,
                   beats_both_if_standard_required=0,
                   beats_both_and_controls_if_standard_required=0)
    decisions = (_plan(batches, [v]) for v in values)
    marks = _scores(site, arm, s, t, values, actual)
    baselines = _controls(site, s, values, actual, clock)
    amounts = []
    examples = {}
    for v, weekly, policy, (base, control) in zip(values, marks, decisions, baselines, strict=True):
        paid, chosen, skipped = [], [], []
        misses = []
        for w, ((buy, distance, radius), (changes, gain), charge) in enumerate(
                zip(policy, weekly, prices, strict=True), 1):
            summary["changed_hours"] += changes
            if buy:
                paid.append(charge)
                chosen.append(gain)
            elif changes:
                summary["missed_hours"] += changes
                skipped.append(gain)
                misses.append(dict(week=w, distance=distance, earlier_max=radius))
        # Always buy week one. Reuse that fit. Charge Standard for every week.
        bill = fit + math.fsum(paid)
        vs_s = math.fsum(chosen) - bill
        gross = -math.fsum(skipped)
        vs_t_shared = gross + (thinking - bill)
        vs_t = vs_t_shared - standard
        summary["thinking_predictions"] += len(paid)
        summary["deviating_orders"] += bool(misses)
        summary["better_gross"] += gross > 0
        summary["worse_gross"] += gross < 0
        summary["beats_standard"] += vs_s > 0
        summary["beats_thinking"] += vs_t > 0
        if min(vs_s, vs_t) > 0:
            net = base - standard + vs_s
            summary["beats_both"] += 1
            summary["beats_both_but_loses_to_off"] += net < 0
            summary["beats_both_and_controls"] += net > control
            examples["max_edge_over_thinking_when_beating_both"] = max(
                vs_t, examples.get("max_edge_over_thinking_when_beating_both", 0))
        summary["beats_thinking_if_standard_required"] += vs_t_shared > 0
        if min(vs_s, vs_t_shared) > 0:
            # Standard is paid under every alternative, even when stopping.
            summary["beats_both_if_standard_required"] += 1
            summary["beats_both_and_controls_if_standard_required"] += base + vs_s > control
        amounts.append((standard+bill, bill, vs_s, vs_t, vs_t_shared))
        if misses and gross:
            key = "largest_gross_loss" if gross < 0 else "largest_gross_gain"
            if key not in examples or abs(gross) > abs(examples[key]["gross_vs_thinking"]):
                examples[key] = dict(value=v, missed=misses, gross_vs_thinking=gross,
                                     net_vs_standard=vs_s, net_vs_thinking=vs_t)
    metrics = ("combined_bill", "thinking_part", "net_vs_standard",
               "net_vs_thinking", "net_vs_thinking_if_standard_required")
    means = {k: math.fsum(col)/len(values) for k, col in zip(metrics, zip(*amounts), strict=True)}
    details = dict(currency="USD" if name == "PJM" else "EUR", standard_bill=standard,
                   max_saving_if_actions_unchanged=max_saving(standard, prices[1:]),
                   thinking_bill=thinking, mean_per_order=means, **examples)
    if actual is None:
        summary["shared_thinking_predictions"] = sum(buy for buy, _, _ in _plan(batches, values))
    return summary, details


def compare_requests(bills, arm):
    """Positive token differences mean that Standard used more tokens."""
    normal = bills["standard"]
    extra = bills[arm]
    paired = list(zip(normal["predict"], extra["predict"], strict=True))
    if len(paired) != 13:
        raise ValueError("Expected 13 paired weeks")
    tokens = [s["tokens"]-t["tokens"] for s,t in paired]
    seconds = [t["seconds"]-s["seconds"] for s,t in paired]
    least_extra = normal["fit"]["tokens"] + sum(s["tokens"] for s,_ in paired)
    least_extra -= sum(t["tokens"] for _,t in paired[1:])
    return dict(pairs=len(paired), fewer_tokens_and_slower=sum(
        x > 0 and y > 0 for x,y in zip(tokens, seconds, strict=True)),
        prediction_tokens_saved=[min(tokens),max(tokens)],
        prediction_seconds_added=[min(seconds),max(seconds)],
        min_extra_tokens_with_standard=least_extra)


def replay(folder=None):
    """CLI replay. Monetary results are kept separate for every market."""
    from hourly import ARMS, MARKETS, VALUES, checked, load, match, prices
    archive = load("forecasts.csv")
    direct = json.loads(checked("weeks.json"))["direct"]
    reports = {}
    studies = list(ARMS[1:])
    if folder is not None:
        studies.append("micro_grid")
    for arm in studies:
        grid = arm == "micro_grid"
        mode = "micro" if grid else arm
        values = [i/100 for i in range(15001)] if grid else VALUES
        totals, markets = {}, {}
        for name in MARKETS:
            rows = archive[name]
            actual = clock = None
            stamps = [r["stamp"] for r in rows]
            if len(stamps) != 2184 or sorted(set(stamps)) != stamps:
                raise ValueError(f"{name} requires 13 ordered forecast weeks")
            if grid:
                panel = prices(name, folder / (name+".csv"))
                train = [p for _, p in panel[4*168:56*168]]
                clock = [mean(train[h::24]) for h in range(24)] * 91
                actual = [p for _, p in panel[57*168:]]
                stamps = [dt.strftime("%Y-%m-%dT%H") for dt, _ in panel[57*168:]]
            signal = match(rows, stamps, ("standard", mode))
            counts, details = _market(name, direct[name], mode, signal["standard"],
                                      signal[mode], values, actual, clock)
            markets[name] = dict(**counts, **details, meter=compare_requests(direct[name]["bills"], mode))
            for key, count in counts.items():
                totals[key] = totals.get(key, 0) + count
        n = totals["orders"]
        totals.update(standard_predictions=13*n, total_predictions=13*n+totals["thinking_predictions"],
                      fits=2*n, solo_predictions=13*n, solo_fits=n,
                      total_calls=15*n+totals["thinking_predictions"], solo_calls=14*n,
                      skipped_thinking=13*n-totals["thinking_predictions"])
        if not grid:
            totals.update(shared_standard_predictions=13*len(MARKETS),
                          shared_fits=2*len(MARKETS))
        reports[arm] = dict(totals=totals, markets=markets)
    return reports


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("prices", type=Path, nargs="?")
    args = cli.parse_args()
    print(json.dumps(replay(args.prices), indent=2, allow_nan=False))
