"""Estimate B1 print speed from a CSV of single-page progress samples."""

import argparse
import csv
import math
from pathlib import Path
from statistics import linear_regression
from typing import NamedTuple, TextIO


SAMPLES = Path(__file__).with_name("samples.csv")
HEADER = ["run", "elapsed_s", "print_pct", "feed_pct", "pages_done", "job_s"]
HEIGHT_MM = 160 / 8  # 160 raster rows at 8 rows per millimetre


class Sample(NamedTuple):
    elapsed: float
    printed: float
    fed: float
    pages: int
    job: float


def analyze(stream: TextIO) -> dict[str, tuple[int, float, float]]:
    """Return the fit sample count, estimated mm/s and recorded job seconds per run."""
    reader = csv.reader(stream, strict=True)
    if next(reader, None) != HEADER:
        raise ValueError("expected CSV header " + ",".join(HEADER))

    runs: dict[str, list[Sample]] = {}
    for row in reader:
        if not row:
            continue
        where = f"line {reader.line_num}"
        if len(row) != len(HEADER) or not row[0].strip():
            raise ValueError(f"{where} needs a run name and five numbers")
        try:
            s = Sample(float(row[1]), float(row[2]), float(row[3]), int(row[4]), float(row[5]))
        except ValueError as exc:
            raise ValueError(f"{where} has an invalid number") from exc
        if not (math.isfinite(s.job) and s.job > 0 and 0 <= s.elapsed <= s.job):
            raise ValueError(f"{where} requires 0 <= elapsed_s <= job_s and positive finite job_s")
        if not (0 <= s.printed <= 100 and 0 <= s.fed <= 100 and s.pages in (0, 1)):
            raise ValueError(f"{where} requires percentages in 0..100 and pages_done of 0 or 1")
        samples = runs.setdefault(row[0].strip(), [])
        if samples:
            prev = samples[-1]
            if s.job != prev.job or s.elapsed <= prev.elapsed:
                raise ValueError(f"{where} needs constant job_s and increasing elapsed_s per run")
            if s.printed < prev.printed or s.fed < prev.fed or s.pages < prev.pages:
                raise ValueError(f"{where} has decreasing progress within a run")
        samples.append(s)

    if not runs:
        raise ValueError("no samples in CSV")
    results = {}
    for run, samples in runs.items():
        points = [s for s in samples if 5 <= s.printed <= 95]
        if len(points) < 2 or points[0].printed == points[-1].printed:
            raise ValueError(f"run {run!r} needs two distinct print percentages in 5..95")
        fit = linear_regression([s.elapsed for s in points], [s.printed for s in points])
        results[run] = len(points), fit.slope * HEIGHT_MM / 100, samples[0].job
    return results


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fit print progress from 5% through 95% for 160 rows at 8 rows/mm.",
        epilog="CSV header " + ",".join(HEADER),
    )
    parser.add_argument("csv", nargs="?", type=Path, default=SAMPLES,
                        help="input CSV (default is samples.csv next to this script)")
    args = parser.parse_args()
    try:
        with args.csv.open(encoding="utf-8-sig", newline="") as stream:
            results = analyze(stream)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))

    width = max(3, max(map(len, results)))
    print(f"{'Run':<{width}}  {'Fit points':>10}  {'Print mm/s':>10}  {'Job s':>7}")
    for run, (count, speed, job) in results.items():
        print(f"{run:<{width}}  {count:>10}  {speed:>10.2f}  {job:>7.3f}")
    print("Job time runs from print start to end confirmation, including paper feed.")
    print("Only print progress enters the fit.")
    if args.csv.resolve() == SAMPLES.resolve():
        print("Millisecond rounding can shift the original estimates by 0.01 mm/s.")


if __name__ == "__main__":
    main()
