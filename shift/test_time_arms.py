"""Check the run rule, the bill and every branch of the verdict with small invented cases."""
import unittest

from time_arms import VALUES, gross, rmse, verdict


def nets(standard, time):
    return {"standard": dict.fromkeys(VALUES, standard), "T+time": dict.fromkeys(VALUES, time)}


class TimeArmTests(unittest.TestCase):
    def test_strict_run_rule_and_negative_prices(self):
        pairs = [(59.99, 70.0), (60.0, 10.0), (-5.0, -20.0)]
        self.assertAlmostEqual(gross(pairs, 60), (60 - 70) + (60 + 20))
        self.assertEqual(gross(pairs, -5), 0)

    def test_pooled_error(self):
        self.assertAlmostEqual(rmse([(3, 0), (0, 4)]), (25 / 2) ** .5)

    def test_time_pays_needs_all_three_margins_and_five_orders(self):
        error = {"standard": 100, "micro": 100, "S+clock": 100, "T+time": 99}
        self.assertEqual(verdict(error, nets(0, 1)), "TIME PAYS")
        mixed = nets(0, 1)
        for v in VALUES[:4]:
            mixed["T+time"][v] = -1
        self.assertEqual(verdict(error, mixed), "CAN'T TELL")
        error["S+clock"] = 99.5
        self.assertEqual(verdict(error, nets(0, 1)), "CAN'T TELL")

    def test_the_column_explains_it(self):
        error = {"standard": 100, "micro": 100, "S+clock": 98, "T+time": 97.5}
        self.assertEqual(verdict(error, nets(0, 1)), "THE COLUMN EXPLAINS IT")

    def test_no_change_and_hurts(self):
        error = {"standard": 100, "micro": 100, "S+clock": 100, "T+time": 100.5}
        self.assertEqual(verdict(error, nets(0, 1)), "NO CHANGE")
        error["T+time"] = 101
        self.assertEqual(verdict(error, nets(0, 1)), "HURTS")

    def test_missing_arm(self):
        self.assertEqual(verdict({"standard": 1, "micro": 1}, nets(0, 0)), "NOT RUN")


if __name__ == "__main__":
    unittest.main()
