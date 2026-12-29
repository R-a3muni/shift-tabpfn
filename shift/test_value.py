"""Reconcile thresholds, accounting and the integral with independent calculations."""
import json
import math
import random
import re
import unittest
from pathlib import Path

from aggregate import VALUES
from value import ValueCurve
from verify import checked


class ThresholdTests(unittest.TestCase):
    def test_colliding_forecasts_at_a_shared_endpoint(self):
        trial = ValueCurve([(4, 1, 2), (1, 4, 5), (6, 4, 7)])
        self.assertEqual(list(trial.evaluate([1, 4, 6, 7])),
                         [(1, 0, 0, 0), (4, 2, 3, 3), (6, 1, -1, -1), (7, 0, 0, 0)])
        self.assertEqual(trial.area(), 5)

    def test_strict_tie_and_negative_prices(self):
        trial = ValueCurve([(4, 1, -3), (2, 2, 0)], 2)
        self.assertEqual(list(trial.evaluate([1, 4, 5])),
                         [(1, 0, 0, -2), (4, 1, 7, 5), (5, 0, 0, -2)])
        self.assertEqual(trial.area(), 16.5)

    def test_many_prices_against_hourly_replay(self):
        rng = random.Random(812)
        for _ in range(24):
            batch = [[rng.randrange(-50, 80) / 4 for _ in range(3)] for _ in range(104)]
            curve = ValueCurve(batch, 1.5)
            self.assertAlmostEqual(curve.area(), curve.half_sse_difference)
            for v, n, gain, net in curve.evaluate(i / 8 for i in range(-105, 166)):
                changed = [(v-y) * ((t < v)-(s < v)) for s,t,y in batch if (s < v)!=(t < v)]
                self.assertEqual((n,gain,net), (len(changed),sum(changed),sum(changed)-1.5))

    def test_invalid_inputs(self):
        for rows in ([], [(1,2,math.inf)], [(math.nan,0,1)]):
            with self.assertRaises(ValueError):
                ValueCurve(rows)
        with self.assertRaises(ValueError):
            list(ValueCurve([(0,0,0)]).evaluate([1,0]))

    def test_all_twelve_profiles(self):
        html = (Path(__file__).resolve().parents[1]/"docs/Value.html").read_text(encoding="utf-8")
        profiles = json.loads(re.search(r'id="profiles">([^<]+)</script>', html)[1])
        evidence = json.loads(checked("weeks.json"))
        self.assertEqual(len(profiles),12)
        for name, profile in profiles.items():
            kind, market = name.split("-")
            fit = kind=="fit"
            group, names = ("direct", ("standard","micro")) if fit else ("sites", ("cal_s","cal_t"))
            series = evidence[group][market]
            s,t = (math.fsum(series["squared_error"][k]) for k in names)
            self.assertAlmostEqual((s-t)/2,profile["area"],delta=1e-6)
            starts = profile["runs"]
            self.assertEqual(starts[0],0)
            bounds = starts+[15001]
            self.assertEqual(sorted(set(bounds)),bounds)
            self.assertEqual(len(starts)-1,profile["switches"])
            self.assertEqual(len(profile["points"]),151)
            self.assertEqual(profile["wins"],sum(b-a for i,(a,b) in enumerate(zip(bounds,bounds[1:]))
                                                  if (-1)**i * profile["first"]>0))
            for v,(_,delta) in enumerate(profile["points"]):
                self.assertEqual(delta>0, profile["first"]*(-1)**sum(x<=100*v for x in starts[1:])>0)
            for v in VALUES:
                row=series["values"][str(v)]
                gross=[math.fsum(row["gross"][k]) for k in names]
                count,delta=profile["points"][v]
                self.assertAlmostEqual(gross[1]-gross[0]-profile["extra"],delta)
                self.assertEqual(count,row["changed" if fit else "changed_cal"])
        low, high = profiles["fit-FR"]["example"][:2]
        self.assertAlmostEqual(high["net"]-low["net"],-808.32)
        self.assertEqual((low["n"],high["n"]),(14,15))
        for point in (low,high):
            self.assertAlmostEqual(point["balance"][1]-point["balance"][0],point["net"])


if __name__ == "__main__":
    unittest.main()
