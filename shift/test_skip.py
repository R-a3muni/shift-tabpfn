"""Offline tests for the pre-call screen. Run from the repository root."""
import math
import unittest

from skip import _batches, _controls, _plan, _scores, max_saving, replay, should_buy, update_radius


class PurchaseTest(unittest.TestCase):
    def test_saving_ceiling(self):
        self.assertAlmostEqual(max_saving(2, [0.8, 1.1]), -0.1)
        self.assertAlmostEqual(max_saving(0, [0.8, 1.1]), 1.9)
        self.assertEqual(max_saving(2, []), -2)
        for costs in ([-1], [math.nan], [math.inf]):
            with self.assertRaises(ValueError):
                max_saving(0, costs)

    def test_first_purchase_and_boundary(self):
        self.assertTrue(should_buy([10, 30], 200))
        radius = update_radius(None, [10, 30], [8, 31])
        self.assertEqual(radius, 2)
        self.assertTrue(should_buy([3, 10], 8, radius))
        self.assertFalse(should_buy([3, 10], 7.99, radius))
        self.assertEqual(update_radius(radius, [4.1], [4.1]), 2)
        self.assertTrue(should_buy([-5], -5, 0))

    def test_invalid_inputs(self):
        for series, value, radius in [([], 2, None), ([3], math.inf, 1),
                                      ([math.nan], 4, 1), ([0], 1, -2), ([0], 1, math.nan)]:
            with self.assertRaises(ValueError):
                should_buy(series, value, radius)
        for s, t in [([], []), ([2, 4], [3]), ([1], [math.inf])]:
            with self.assertRaises(ValueError):
                update_radius(None, s, t)

    def test_skipped_week_cannot_update_later_decisions(self):
        # A skipped, unobserved outlier would otherwise trigger the third week.
        batches = [([8], [9]), ([6], [60]), ([12], [13]), ([9], [6]), ([13], [14])]
        self.assertEqual([x[0] for x in _plan(batches, [10])], [True, False, False, True, True])
        batches[1] = ([6], None)  # unavailable in a real deployment
        self.assertEqual([x[0] for x in _plan(batches, [10])], [True, False, False, True, True])

    def test_optimized_replay_matches_public_rule(self):
        s = [14, 3, 0, 7]*42 + [6]*168 + [0, 15, 3]*56
        t = [16, 5, 0, 4]*42 + [19]*168 + [7, 4, 8]*56
        for value in range(-5, 23):
            radius, expected = None, []
            for i in range(0, len(s), 168):
                batch = s[i:i+168]
                buy = should_buy(batch, value, radius)
                expected.append(buy)
                if buy:
                    radius = update_radius(radius, batch, t[i:i+168])
            self.assertEqual([x[0] for x in _plan(_batches(s, t), [value])], expected)

    def test_grid_scores_equal_direct_accounting(self):
        s = [8, 4, 0]*112
        t = [4, 8, 0]*112
        y = [10, 1, 7]*112
        values = [0, 4, 4.01, 7, 8, 8.01]
        for v, scores in zip(values, _scores({}, "micro", s, t, values, y), strict=True):
            for week, (changes, gross) in enumerate(scores):
                indices = range(168*week, 168*(week+1))
                self.assertEqual(changes, sum((s[i] < v) != (t[i] < v) for i in indices))
                self.assertAlmostEqual(gross, math.fsum(((t[i]<v)-(s[i]<v))*(v-y[i])
                                                       for i in indices))
        for v, (base, control) in zip(values, _controls({}, s, values, y, t), strict=True):
            std = sum(v-a for p, a in zip(s, y) if p < v)
            clock = sum(v-a for p, a in zip(t, y) if p < v)
            self.assertAlmostEqual(base, std)
            self.assertAlmostEqual(control, max(clock, 0, sum(v-a for a in y)))

    def test_replay_and_full_billing(self):
        result = replay()
        meters = [r["meter"] for group in result.values() for r in group["markets"].values()]
        self.assertEqual(sum(m["fewer_tokens_and_slower"] for m in meters), 156)
        self.assertEqual(min(m["min_extra_tokens_with_standard"] for m in meters), 18096)
        self.assertEqual(min(m["prediction_tokens_saved"][0] for m in meters), 508)
        self.assertEqual(max(m["prediction_tokens_saved"][1] for m in meters), 523)
        for arm, expected in (("micro", 305), ("mini", 307), ("medium", 306)):
            totals = result[arm]["totals"]
            self.assertEqual(totals["changed_hours"], expected)
            self.assertEqual(totals["missed_hours"], 0)
            self.assertEqual(totals["skipped_thinking"], 278)
            self.assertEqual(totals["total_calls"], 618)
            self.assertEqual(totals["solo_calls"], 448)
            self.assertEqual(totals["shared_thinking_predictions"], 52)
            self.assertEqual(totals["beats_both"], 0)
            for market in result[arm]["markets"].values():
                means = market["mean_per_order"]
                self.assertAlmostEqual(means["combined_bill"] - market["standard_bill"],
                                       means["thinking_part"])
                self.assertAlmostEqual(means["net_vs_thinking_if_standard_required"],
                                       means["net_vs_thinking"] + market["standard_bill"])
                self.assertAlmostEqual(means["net_vs_thinking"],
                                       market["thinking_bill"] - means["combined_bill"])
                self.assertLessEqual(means["net_vs_thinking"],
                                     market["max_saving_if_actions_unchanged"] + 1e-8)


if __name__ == "__main__":
    unittest.main()
