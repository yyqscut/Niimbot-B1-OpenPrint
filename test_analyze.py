"""Offline checks for the published samples and CSV reader."""

import io
import subprocess
import sys
import unittest
from pathlib import Path

from analyze import SAMPLES, analyze


HEADER = "run,elapsed_s,print_pct,feed_pct,pages_done,job_s\n"


class AnalysisTests(unittest.TestCase):
    def test_recorded_runs(self):
        # CSV timestamps were rounded to milliseconds before publication.
        with SAMPLES.open(encoding="ascii", newline="") as stream:
            results = analyze(stream)
        expected = {"A": (5, 39.65, 2.305), "B": (25, 7.68, 4.416), "C": (9, 22.97, 2.668)}
        self.assertEqual(results.keys(), expected.keys())
        for run, (count, speed, job) in expected.items():
            with self.subTest(run=run):
                n, estimate, duration = results[run]
                self.assertEqual(n, count)
                self.assertAlmostEqual(estimate, speed, delta=0.01)
                self.assertEqual(duration, job)

    def test_inclusive_limits_and_independent_feed(self):
        data = HEADER + (
            "X,0,4,0,0,10\n"
            "X,1,5,0,0,10\n"
            "X,2,50,0,0,10\n"
            "X,3,95,0,0,10\n"
            "X,4,96,0,0,10\n"
            "X,9,100,100,1,10\n"
        )
        self.assertEqual(analyze(io.StringIO(data)), {"X": (3, 9.0, 10.0)})

    def test_bad_input(self):
        first = HEADER + "X,1,5,0,0,10\n"
        for data, message in [
            ("bad,header\n", "header"),
            (HEADER, "no samples"),
            (first, "distinct"),
            (first + "X,2,5,0,0,10\n", "distinct"),
            (first + "X,2,50\n", "line 3"),
            (first + "X,2,oops,0,0,10\n", "invalid number"),
            (first + "X,nan,50,0,0,10\n", "elapsed_s"),
            (first + "X,2,101,0,0,10\n", "percentages"),
            (first + "X,1,50,0,0,10\n", "increasing"),
            (first + "X,2,50,0,0,11\n", "constant"),
            (first + "X,2,4,0,0,10\n", "decreasing"),
        ]:
            with self.subTest(data=data), self.assertRaisesRegex(ValueError, message):
                analyze(io.StringIO(data))

    def test_cli(self):
        command = [sys.executable, "-B", str(Path(__file__).with_name("analyze.py"))]
        # Check ASCII markers as bytes, since paths in stderr may use a
        # different encoding than the parent process on Windows.
        result = subprocess.run(command + [str(SAMPLES)], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"Print mm/s", result.stdout)
        self.assertIn(b"2.668", result.stdout)
        missing = subprocess.run(command + [str(SAMPLES / "missing.csv")],
                                 capture_output=True)
        self.assertEqual(missing.returncode, 2)
        self.assertNotIn(b"Traceback", missing.stderr)


if __name__ == "__main__":
    unittest.main()
