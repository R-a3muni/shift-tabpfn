"""Numerical, exhaustive and adversarial checks for the offline audit."""
import csv
import io
import json
import math
import re
import unittest
from datetime import datetime, timedelta, timezone
from itertools import product
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from aggregate import VALUES, correction, summarize
from before_budget import budget, grouped_budget, read_pairs
from hourly import forward_folds, load, match, one_extra_hour
from targets import panels
from verify import check_table, checked, choose, direct_row, fee, rmse, verify


class AuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(checked("weeks.json"))
        cls.report = verify()

    def test_complete_ledgers_and_failed_pilot(self):
        self.assertEqual(self.report["verified_rows"], [64, 32])
        r = self.report["transfer"]
        self.assertFalse(r["passed"])
        self.assertEqual((r["bought"], r["correct"], r["selected_wins"], r["missed"]), (19, 35, 7, 17))
        self.assertAlmostEqual(r["rule_minus"]["cal_s"]["mean"], -18.68934279184)
        self.assertAlmostEqual(r["rule_minus"]["cal_t"]["mean"], -3.74951356406)
        self.assertEqual([round(x, 2) for x in r["rule_minus"]["cal_s"]["sensitivity_95"]], [-65, 21.61])
        rotations = r["rotation_minus_standard"]
        self.assertTrue(all(x > rotations[0] for x in rotations[1:]))
        self.assertEqual(r["above_raw"], 49)
        self.assertAlmostEqual(r["corrected_standard_vs_free_raw"]["mean"], 2719.98831148472)

    def test_exhaustive_256_assignments(self):
        # Independent check of both optima. Select a whole market, then count
        # actual winners and sum earnings directly for each possible plan.
        rows = list(csv.DictReader(io.StringIO(checked("contracts.csv"))))
        zones = sorted({r["zone"] for r in rows})
        outcomes = []
        for choices in product(("standard_net", "thinking_net"), repeat=len(zones)):
            plan = dict(zip(zones, choices, strict=True))
            won = gain = 0
            for r in rows:
                taken = float(r[plan[r["zone"]]])
                s, t = float(r["standard_net"]), float(r["thinking_net"])
                won += taken == max(s, t)
                gain += taken-s
            outcomes.append((won, gain/len(rows)))
        result = self.report["transfer"]["grouped"]
        self.assertEqual(len(outcomes), 256)
        self.assertEqual(max(w for w, _ in outcomes), result["max_correct"])
        self.assertAlmostEqual(max(g for _, g in outcomes), result["grouped_over_standard"])

    def test_direct_outcomes_keep_currencies_separate(self):
        d = self.report["direct"]
        self.assertEqual(d["winners"], dict(standard=26, micro=1, mini=1, medium=4))
        self.assertEqual(d["beats_controls"], [["FR", 60]])
        self.assertEqual((d["clock_net_wins"], d["same"], d["clock_gross_wins"]), (28, 18, 9))
        self.assertEqual(d["gross_reversals"], ["FR"])
        self.assertAlmostEqual(d["markets"]["FR"]["rmse"]["micro"], 37.02586554169)
        row = direct_row("PJM", self.data["direct"]["PJM"], 100)
        self.assertEqual(row["currency"], "USD")

    def test_transfer_median_and_french_prediction_times(self):
        cases = list(csv.DictReader(io.StringIO(checked("contracts.csv"))))
        gains = [float(r["thinking_net"])-float(r["standard_net"]) for r in cases]
        self.assertEqual(round(median(gains),2), -1.70)
        self.assertEqual(sum(r["corrected_changed_hours"]=="0" for r in cases), 12)
        bills = self.data["direct"]["FR"]["bills"]
        micro, medium = ([r["seconds"] for r in bills[k]["predict"]] for k in ("micro","medium"))
        self.assertEqual([round(median(x),2) for x in (micro,medium)], [6.48,6.81])
        slow = sorted(range(13), key=micro.__getitem__)[-4:]
        self.assertEqual(round(sum(micro[i] for i in slow),2),90.10)
        self.assertEqual(round(sum(micro[i]-medium[i] for i in slow),2),62.45)
        self.assertEqual(round(sum(micro)-sum(medium),2),61.43)

    def test_budget_and_ties(self):
        self.assertEqual(grouped_budget([("a",0,10), ("b",2,0)])["grouped_over_best_fixed"], 1)
        self.assertEqual(budget([(5, 5), (1, 3), (6, 2)], 1)["ties"], 1)
        self.assertAlmostEqual(budget([(2, 8), (9, 5)], 1)["max_after_selection_cost_vs_best_fixed"], 1)
        self.assertEqual(grouped_budget([("a", 1, 1), ("a", 2, 1)])["max_correct"], 2)
        for pairs, cost in [([], 0), ([(1, math.nan)], 0), ([(1, 1)], -0.5)]:
            with self.assertRaises(ValueError):
                budget(pairs, cost)

    def test_hourly_forecasts_and_reference_shapes(self):
        forecasts = load("forecasts.csv")
        for market, rows in forecasts.items():
            ref = market in {"DK2", "DE-LU"}
            self.assertEqual(len(rows), 4200 if ref else 2184)
            stamps = [r["stamp"] for r in rows]
            self.assertEqual(stamps, sorted(set(stamps)))
            for mode in ("standard", "micro", "mini", "medium"):
                if ref and mode in {"mini", "medium"}:
                    self.assertTrue(all(r[mode] == "" for r in rows))
                else:
                    self.assertTrue(all(math.isfinite(float(r[mode])) for r in rows))
            with self.assertRaisesRegex(ValueError, "out of order"):
                match(rows, stamps[::-1], ["standard"])
        self.assertEqual(set(forecasts), {"DK2","DE-LU","FR","NP","BE","PJM"})
        for market, history in load("reference.csv").items():
            rows = [r for r in history if "2025-03-31" <= r["utc"] < "2025-06-23"]
            self.assertEqual([r["utc"] for r in rows],
                             [r["stamp"] for r in forecasts[market][:2016]])

    def test_forward_first_vote_ignores_later_spring_prices(self):
        x = [float(i%90) for i in range(2016)]
        predictions = {"standard": [50]*2016, "micro": [70]*2016}
        changed = x[:1008] + [10_000.0]*1008
        first = forward_folds(x, x, predictions)["60"]
        second = forward_folds(x, changed, predictions)["60"]
        self.assertNotEqual(first[0],0)
        self.assertEqual(first[0],second[0])
        self.assertNotEqual(first[1],second[1])

    def test_only_micro_starts_an_extra_hour(self):
        self.assertEqual(one_extra_hour([65.81], [65.80], [874.01]), 0)
        for s,t in [(65.80,65.80), (65.80,66), (64,65.80), (66,65.81)]:
            with self.assertRaises(ValueError):
                one_extra_hour([s], [t], [874.01])

    def test_edited_forecast_and_duplicate_source_hour(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder/"forecasts.csv").write_bytes(b"market,stamp,standard,micro,mini,medium\n")
            with self.assertRaisesRegex(ValueError, "Changed input"):
                load("forecasts.csv", folder)
            source = folder/"q3_forecast_2025_hourly.csv"
            source.write_text("zone,hour_utc,price\nPL,2025-03-31T00:00Z,1\n"
                              "PL,2025-03-31T02:00+02:00,1\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "repeated"):
                panels(folder)
            source.write_text("zone,hour_utc,price\n,2025-03-31T00:00Z,1\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "malformed"):
                panels(folder)

    def test_cost_and_gate_boundaries(self):
        self.assertEqual(fee(dict(tokens=500_000, seconds=1800)), 10)
        self.assertEqual(choose([8, 0, 0], 1), "standard")
        self.assertEqual(choose([1, 1, -1], 1), "standard")
        self.assertEqual(choose([1, 1, -1], 0.99), "micro")
        with self.assertRaises(ValueError):
            choose([5, 5], 0)
        with self.assertRaises(ValueError):
            rmse({"squared_error": {"micro": [1]*12}})

    def test_ols_and_constant_fallback(self):
        prices = [1]*24 + [3]*24
        local = [2*x+1 for x in prices]
        signals = {"standard": [4]*24, "micro": [5]*24}
        self.assertEqual(correction(prices, local, signals)["cal_s"], [9]*24)
        self.assertEqual(correction([2]*48, local, signals)["cal_t"], [5]*24)

    def test_strict_threshold_negative_price_and_forced_run(self):
        signals = {k: [0, -1]+[1]*2182 for k in ("standard", "micro", "cal_s", "cal_t")}
        signals["cal_s"][:2] = [-1, 0]
        result = summarize(signals, [-5, 8]+[0]*2182)["values"]["0"]
        self.assertEqual(result["gross"]["oracle"][0], -8)
        self.assertEqual(result["gross"]["cal_s"][0], 5)
        self.assertEqual(result["recovery_loss_disagreement"], [13, 0, 0])

    def test_corruption_and_bad_columns(self):
        with TemporaryDirectory() as tmp:
            file = Path(tmp) / "contracts.csv"
            file.write_text("standard_net,standard_net,thinking_net\n2,2,7\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                checked(file.name, file.parent)
            with self.assertRaises(ValueError):
                list(read_pairs(file))
        for rows in ("", "ZA,20,1\nZA,20,1\n", "ZA,20,2\n", "ZA,20,nan\n"):
            with self.assertRaises(ValueError):
                check_table("zone,value,net\n"+rows, [dict(zone="ZA", value=20, net=1)], "zone", "value")

    def page(self, name, block):
        root = Path(__file__).resolve().parents[1]
        page = (root / "docs" / name).read_text(encoding="utf-8")
        links = set(re.findall(r'<a\b[^>]*\bhref="([^"]+)"', page))
        credits = {"https://www.smard.de/home/datennutzung",
                   "https://creativecommons.org/licenses/by/4.0/"}
        if name in {"Start.html", "Start-DE.html", "Value.html"}:
            self.assertTrue(credits <= links, name)
        for href in links - credits:
            target = (root / "docs" / href.split("#")[0]).resolve()
            self.assertTrue(target.is_relative_to(root) and target.is_file(), (name, href))
        fragments = re.findall(rf'<script type="application/json" id="{block}">(.*?)</script>',
                               page, flags=re.DOTALL)
        self.assertEqual(len(fragments), 1)
        return page, links, json.loads(fragments[0])

    def test_bilingual_pages_and_grid(self):
        rows = list(csv.DictReader(io.StringIO(checked("contracts.csv"))))
        expected = {(r["zone"], int(r["value"])): float(r["thinking_net"])-float(r["standard_net"])
                    for r in rows}
        for name, lang in (("Start.html", "en"), ("Start-DE.html", "de")):
            page, links, data = self.page(name, "data")
            self.assertIn(f'<html lang="{lang}"', page)
            self.assertEqual('data-start="de"' in page, lang == "de")
            self.assertTrue({"Jury.html", "SHIFT.mp4", "Value.html", "../shift/data/native.csv", "../shift/data/contracts.csv",
                             "../shift/README.md", "tradeoff.svg"} <= links)
            for control in ("v80", "v100", "en", "de", "next", "prev"):
                self.assertIn(f'<button id="{control}"', page)
            # The reader pairs market labels and values by their display order.
            self.assertEqual(list(data["table"]), ["PL", "FR", "ES", "IT_NORD", "EE", "FI", "LT", "LV"])
            for z, changes in data["table"].items():
                self.assertTrue(min(changes) < 0 < max(changes))
                for v, change in zip(VALUES, changes, strict=True):
                    self.assertAlmostEqual(change, expected[z, v], delta=0.00000051)
            self.assertEqual(data, self.page("Start.html", "data")[2])

    def test_all_54_hourly_decisions_and_weekly_balances(self):
        data = self.page("Start.html", "data")[2]
        start = datetime(2025, 6, 30, tzinfo=timezone.utc)
        self.assertEqual(set(data["cases"]), {"80", "100"})
        self.assertIn(data["example"], data["cases"]["80"]["events"])
        rows = list(csv.DictReader(io.StringIO(checked("contracts.csv"))))
        costs = self.report["transfer"]["usage"]["DE-LU"]
        for value, case in data["cases"].items():
            v = int(value)
            r = next(r for r in rows if r["zone"] == "PL" and r["value"] == value)
            self.assertEqual(len(case["events"]), int(r["corrected_changed_hours"]))
            by_week = [0.0]*13
            previous = start-timedelta(hours=1)
            for event in case["events"]:
                date = datetime.fromisoformat(event["date"])
                self.assertTrue(date.utcoffset() == timedelta(0) and previous < date)
                self.assertEqual((date.minute, date.second, date.microsecond), (0, 0, 0))
                previous = date
                index = (date-start).days // 7
                self.assertIn(index, range(13))
                s, t = event["s"] < v, event["t"] < v
                self.assertNotEqual(s, t)
                gain = (t-s)*(v-event["price"])
                self.assertAlmostEqual(gain, event["gain"])
                by_week[index] += gain
            g = self.data["sites"]["PL"]["values"][value]["gross"]
            for actual, s, t in zip(by_week, g["cal_s"], g["cal_t"], strict=True):
                self.assertAlmostEqual(actual, t-s)
            self.assertAlmostEqual(math.fsum(by_week), case["gross"])
            self.assertAlmostEqual(costs["micro"]["charge"]-costs["standard"]["charge"], case["fee"])
            self.assertAlmostEqual(case["gross"]-case["fee"], case["net"])
            self.assertAlmostEqual(float(r["thinking_net"])-float(r["standard_net"]), case["net"])
            self.assertAlmostEqual(float(r["rule_net"])-float(r["standard_net"]), case["paid"])
        self.assertEqual(sum(len(c["events"]) for c in data["cases"].values()), 54)

    def test_detail_view(self):
        _, links, data = self.page("Jury.html", "study")
        self.assertTrue({"Start.html", "Start-DE.html"} <= links)
        expected = {(r["zone"], int(r["value"])): r
                    for r in csv.DictReader(io.StringIO(checked("contracts.csv")))}
        for item in data["rows"]:
            r = expected.pop((item["zone"], item["v"]))
            for key, column in (("cal_s", "standard_net"), ("cal_t", "thinking_net"),
                                ("rule", "rule_net"), ("pilot", "pilot_both"),
                                ("oracle", "free_raw_hourly_max"), ("cal_oracle", "free_corrected_hourly_max")):
                self.assertAlmostEqual(item[key], float(r[column]))
            self.assertEqual(item["gains"], self.data["sites"][item["zone"]]["folds"][str(item["v"])])
            self.assertEqual(choose(item["gains"], item["extra"]), r["advance_choice"])
        self.assertFalse(expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
