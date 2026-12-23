"""Guard against accidental in-sample evaluation in both ITCH CLIs."""
import csv
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from itch_open_check import BEGIN, END, load_windows
from replay import LATENCY


def fixture():
    # Distinct resting orders at the same price make this a tradeable
    # calibration sample, not merely an empty-file rejection test.
    def row(ts, typ, oid, qty, price, side, bid_qty):
        depth = [10200, 100, 10000, bid_qty] + [9999999999, 0, -9999999999, 0] * 9
        return [ts, typ, oid, qty, price, side, *depth]
    return [
        row(BEGIN - 2, 1, 1, 100, 10000, 1, 100),
        row(BEGIN - 1, 1, 2, 100, 10200, -1, 100),
        row(BEGIN, 1, 3, 100, 10000, 1, 200),
        row(BEGIN + LATENCY, 1, 4, 100, 10000, 1, 300),
        row(BEGIN + LATENCY + 1, 4, 1, 100, 10000, 1, 200),
        row(BEGIN + LATENCY + 2, 4, 3, 100, 10000, 1, 100),
        row(BEGIN + LATENCY + 3, 1, 5, 100, 10000, 1, 200),
        row(BEGIN + LATENCY + 4, 4, 4, 100, 10000, 1, 100),
        row(END - 1, 1, 6, 100, 10000, 1, 200),
    ]


class WindowTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.train = Path(tmp.name) / "train.csv"
        self.test = Path(tmp.name) / "holdout.csv"
        self.data = fixture()
        self.write(self.train, self.data)

    @staticmethod
    def write(path, data, **kwargs):
        with path.open("w", newline="") as f:
            csv.writer(f, **kwargs).writerows(data)

    def test_alias_rejected(self):
        with self.assertRaisesRegex(ValueError, "different sessions"):
            load_windows(self.train, self.train)

    def test_reformatted_copy_rejected_by_both_clis(self):
        self.write(self.test, self.data, quoting=csv.QUOTE_ALL)
        self.assertFalse(self.train.samefile(self.test))
        self.assertNotEqual(self.train.read_bytes(), self.test.read_bytes())
        for script in ("itch_open_check.py", "itch_persistent_check.py"):
            with self.subTest(script=script):
                cli = Path(__file__).with_name(script)
                result = subprocess.run([sys.executable, str(cli), str(self.train),
                                         str(self.test)], capture_output=True, text=True)
                self.assertEqual(result.returncode, 2)
                self.assertIn("identical event rows", result.stderr)
                self.assertNotIn("Holdout:", result.stdout)

    def test_distinct_rows_accepted_by_both_clis(self):
        self.data[-1][2] = 7
        self.write(self.test, self.data)
        train, holdout = load_windows(self.train, self.test)
        self.assertNotEqual(train, holdout)
        for script in ("itch_open_check.py", "itch_persistent_check.py"):
            with self.subTest(script=script):
                cli = Path(__file__).with_name(script)
                result = subprocess.run([sys.executable, str(cli), str(self.train),
                                         str(self.test)], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("Holdout:", result.stdout)


if __name__ == "__main__":
    unittest.main()
