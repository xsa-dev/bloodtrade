"""Linux offline batch comparison. Run with the project's Python environment."""

import argparse
import csv
import json
import math
import os
import platform
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BIN = ROOT / "benchmarks/bin"


def freqtrade_worker():
    from compare import PAIR, make_engine, pd

    batch = json.load(sys.stdin)
    df = pd.DataFrame(batch["input"]["bars"], dtype=float)
    df["date"] = pd.date_range("2025-01-01", periods=len(df), freq="5min", tz="UTC")
    df["high"] = df[["open", "close"]].max(axis=1) + 1
    df["low"] = df[["open", "close"]].min(axis=1) - 1
    df["volume"] = 1000.0
    engine = make_engine(batch["input"]["fee"])
    summaries = []
    for threshold in batch["thresholds"]:
        engine.strategy.threshold = threshold
        result = engine.backtest({PAIR: df.copy()}, df.date.iloc[0], df.date.iloc[-1])
        rows = result["results"]
        fees = (
            rows.amount
            * (rows.open_rate * rows.fee_open + rows.close_rate * rows.fee_close)
        ).sum()
        summaries.append(
            {
                "count": len(rows),
                "fees": float(fees),
                "balance": result["final_balance"],
            }
        )
        if len(summaries) % 5000 == 0:
            print(
                f"Freqtrade {len(summaries)}/{len(batch['thresholds'])}",
                file=sys.stderr,
                flush=True,
            )
    print(json.dumps(summaries))


def thresholds(n):
    if n <= 100:
        return [(i + 0.5) / 100 for i in range(n)]
    # Interleave the 100 signal buckets. Avoid exact price boundaries.
    groups = (n + 99) // 100
    return [(i % 100 + (i // 100 + 0.5) / groups) / 100 for i in range(n)]


def workload(n):
    # Each block has one candidate entry, one exit and eight neutral bars.
    bars = []
    for i in range(100):
        price = [80.0, 100.0, 125.0][i % 3]
        sell = price + [1.0, -1.0, 0.0, 2.0][i % 4]
        change = ((i * 37) % 100 + 1) / 100
        bars.extend(
            [
                {"open": price, "close": price + change},
                {"open": price, "close": price - 1},
            ]
        )
        bars.extend([{"open": sell, "close": sell}] * 8)
    return json.dumps(
        {
            "input": {"bars": bars, "fee": 0.001},
            "thresholds": thresholds(n),
        }
    ).encode()


def measure(cmd, payload):
    stdout = subprocess.check_output([BIN / "measure", *cmd], input=payload)
    data, stats = stdout.rstrip().rsplit(b"\n", 1)
    wall, cpu, rss = map(float, stats.split())
    return json.loads(data), {
        "rss_mib": rss / 1024,
        "cpu_s": cpu,
        "wall_s": wall,
        "cpu_pct": cpu * 100 / wall,
    }


def run(repeats, output, sizes):
    if sys.platform != "linux" or repeats < 1:
        raise SystemExit("Requires Linux and --repeats >= 1")
    os.chdir(ROOT)
    os.environ.update(
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
        NUMEXPR_NUM_THREADS="1",
        PYTHONHASHSEED="0",
    )
    BIN.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "cc",
            "-O2",
            "-Wall",
            "-Wextra",
            "benchmarks/measure.c",
            "-o",
            BIN / "measure",
        ],
        check=True,
    )
    subprocess.run(
        [
            "blood",
            "build",
            "bloodtrade.benchmark.main",
            "--opt",
            "1",
            "-o",
            BIN / "blood-bench",
        ],
        check=True,
    )
    commands = {
        "BloodTrade": [BIN / "blood-bench"],
        "Freqtrade": [sys.executable, __file__, "--worker"],
    }
    records = []
    for n in sizes:
        payload = workload(n)
        for trial in range(repeats):
            reports = {}
            for name in list(commands)[:: 1 if trial % 2 == 0 else -1]:
                reports[name], stats = measure(commands[name], payload)
                if n >= 1000:
                    print(n, name, stats, flush=True)
                records.append(
                    {"strategies": n, "engine": name, "trial": trial + 1, **stats}
                )
            if any(len(rows) != n for rows in reports.values()):
                raise AssertionError("missing strategy")
            for i, (a, b) in enumerate(zip(*reports.values())):
                if (
                    a["count"] != 100 - i % 100
                    or b["count"] != 100 - i % 100
                    or not all(
                        math.isclose(a[k], b[k], abs_tol=1e-8, rel_tol=0)
                        for k in ("fees", "balance")
                    )
                ):
                    raise AssertionError(f"variant {i}: {a} != {b}")
        for name in commands:
            samples = [
                r for r in records if r["strategies"] == n and r["engine"] == name
            ]
            print(
                n,
                name,
                " ".join(
                    f"{k}={statistics.median(r[k] for r in samples):.6f}" for k in stats
                ),
                flush=True,
            )
        with output.open("w", newline="") as f:
            writer = csv.DictWriter(
                f, fieldnames=records[0].keys(), lineterminator="\n"
            )
            writer.writeheader()
            writer.writerows(records)
    print(platform.machine(), platform.release(), platform.python_version(), output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--output", type=Path, default=BIN / "results.csv")
    parser.add_argument("--sizes", nargs="+", type=int, default=[1, 10, 100])
    args = parser.parse_args()
    if len(set(args.sizes)) != len(args.sizes) or not all(
        1 <= n <= 100000 for n in args.sizes
    ):
        parser.error("sizes must be distinct and between 1 and 100000")
    if args.worker:
        freqtrade_worker()
    else:
        run(args.repeats, args.output.resolve(), args.sizes)
