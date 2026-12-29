"""Exercise the estimator contract offline, without a client or credentials."""

import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, call, patch

import paired


class ReferenceTests(unittest.TestCase):
    def test_reference_features_against_recorded_training_and_prediction_hashes(self):
        source = Path(__file__).resolve().parents[1] / "shift" / "reference.csv"
        for market in ("DE-LU", "DK2"):
            train, test = paired.prepare(market, source)
            self.assertEqual(len(train), 10872)
            self.assertEqual(train[-1][0], "2025-03-28T23")
            self.assertEqual(len(test), 25)
            self.assertEqual(test[0][0][0], "2025-03-31T00")
            self.assertEqual(test[12][0][0], "2025-06-30T00")
            self.assertEqual(test[-1][-1][0], "2025-09-28T23")


class Study(unittest.TestCase):
    def setUp(self):
        self.train = [("training", (7,) * 15, 123)]
        self.batch = [("a", (0,) * 15, 1), ("b", (1,) * 15, -3)]
        prep = patch.object(paired, "prepare", return_value=(self.train, [self.batch] * 13))
        prep.start()
        self.addCleanup(prep.stop)
        self.model = Mock(fit_timings_={"fit_s": 0.6})
        self.model.predict.return_value = [0, 0]
        self.factory = Mock(return_value=self.model)

    def events(self, meter=None):
        return paired.run("FR", None, self.factory, lambda x, columns: x,
                          lambda y, name: y, meter)

    def test_paired_estimator_calls(self):
        meter = Mock(side_effect=[(n, n + 500) for n in range(0, 11200, 100)])
        with patch.object(paired.time, "perf_counter", side_effect=range(112)):
            records = list(self.events(meter))
        self.assertEqual(self.factory.call_args_list, [
            call(model_path="v4_default", thinking_mode=False),
            *(call(model_path="v4_default", thinking_mode=True,
                   thinking_effort=m, thinking_metric="rmse") for m in ("micro", "mini", "medium"))
        ])
        self.assertEqual(self.model.method_calls, [
            call.fit([(7,) * 15], [123]),
            *[call.predict([(0,) * 15, (1,) * 15], output_type="mean")] * 13
        ] * 4)
        self.assertEqual([r["week"] for r in records], list(range(14)) * 4)
        self.assertEqual(records[0]["server_fit_s"], 0.6)
        self.assertEqual(records[1]["hourly"], [("a", 1, 0), ("b", -3, 0)])
        self.assertEqual(records[1]["mae"], 2)
        self.assertAlmostEqual(records[1]["rmse"], 5 ** 0.5)
        for r in records:
            self.assertEqual((r["tokens"], r["seconds"]), (100, 1))
            self.assertAlmostEqual(r["fee"], 0.001 + 10 / 3600)

    def test_unavailable_and_inconsistent_usage(self):
        self.assertEqual(paired.counters({"daily_tokens_used": 3, "monthly_tokens_used": 89}), (3,89))
        for response in ("7 credits", {}, {"daily_tokens_used": -1, "monthly_tokens_used": 9}):
            with self.assertRaises(ValueError):
                paired.counters(response)
        record = next(self.events())
        self.assertIsNone(record["tokens"])
        self.assertIsNone(record["fee"])
        for after in [(7, 9), (1, 1)]:
            with self.assertRaises(ValueError):
                next(self.events(Mock(side_effect=[(2, 2), after])))

    def test_bad_predictions_stop_before_the_next_week(self):
        for invalid in ([0], [1, float("nan")], [0, 0, 0]):
            self.model.predict.return_value = invalid
            records = self.events()
            next(records)
            with self.assertRaises(ValueError):
                next(records)

    def test_saturday_cutoff(self):
        first = datetime(2015, 8, 24)
        panel = [(first + timedelta(hours=i), float(i)) for i in range(5 * 168)]
        lock = 4 * 168 - 48
        revised = panel[:lock] + [(t, 0.0) for t, _ in panel[lock:]]
        old, new = (list(paired.week(rows, 4)) for rows in (panel, revised))
        self.assertEqual(len(old), 168)
        self.assertNotEqual(old[0][2], new[0][2])
        self.assertEqual([x for _, x, _ in old], [x for _, x, _ in new])
        self.assertEqual(old[0][1][8:11], (336, 168, 0))


if __name__ == "__main__":
    unittest.main()
