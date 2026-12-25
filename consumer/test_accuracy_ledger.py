import unittest

from accuracy_ledger import score


class LedgerTests(unittest.TestCase):
    def test_errors_and_bias(self):
        result = score([("MID", 5.0, 90, 2.0, 7, 90), ("DEF", 4.0, 60, 3.0, 1, 0)])
        self.assertEqual(result["points_mae"], 2.5)
        self.assertEqual(result["baseline_points_mae"], 3.5)
        self.assertEqual(result["minutes_mae"], 30)
        self.assertEqual(result["position_bias"], {"DEF": 3.0, "MID": -2.0})


if __name__ == "__main__":
    unittest.main()
