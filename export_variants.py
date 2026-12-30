"""Reproduce per-setting results separately from the timed benchmark."""

import csv
import json
import math
import subprocess
import sys

from benchmark import BIN, ROOT, workload

N = 100_000
OUT = ROOT / "benchmarks/variants.csv"


def export():
    payload = workload(N)
    batch = json.loads(payload)
    thresholds = batch["thresholds"]
    blood = json.loads(subprocess.check_output([BIN / "blood-bench"], input=payload))
    # The only threshold-dependent decision is close > open + threshold.
    # Index by the exact entry signal vector, not rounded floating point thresholds.
    bars = batch["input"]["bars"]
    changes = sorted({(b["open"], b["close"]) for b in bars if b["close"] > b["open"]})

    def pattern(t):
        return bytes(c > o + t for o, c in changes)

    representatives = {}
    for t in thresholds:
        representatives.setdefault(pattern(t), t)
    if len(representatives) != 100 or len(blood) != N:
        raise ValueError("unexpected signal or result count")
    batch["thresholds"] = list(representatives.values())
    ft = json.loads(
        subprocess.check_output(
            [sys.executable, ROOT / "benchmark.py", "--worker"],
            input=json.dumps(batch).encode(),
        )
    )
    refs = dict(zip(representatives, ft, strict=True))
    tmp = OUT.with_suffix(".tmp")
    with tmp.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            [
                "variant_id",
                "threshold",
                "blood_trades",
                "blood_fees",
                "blood_balance",
                "ft_reference_threshold",
                "ft_reference_trades",
                "ft_reference_fees",
                "ft_reference_balance",
            ]
        )
        for i, (t, b) in enumerate(zip(thresholds, blood, strict=True)):
            key = pattern(t)
            ref = refs[key]
            if (
                b["count"] != 100 - i % 100
                or ref["count"] != b["count"]
                or not all(
                    math.isclose(b[k], ref[k], rel_tol=0, abs_tol=1e-8)
                    for k in ("fees", "balance")
                )
            ):
                raise ValueError(f"variant {i + 1} mismatch")
            w.writerow(
                [
                    i + 1,
                    t,
                    b["count"],
                    b["fees"],
                    b["balance"],
                    representatives[key],
                    ref["count"],
                    ref["fees"],
                    ref["balance"],
                ]
            )
    verify(tmp, thresholds)
    tmp.replace(OUT)


def verify(path, thresholds):
    if len(set(thresholds)) != N:
        raise ValueError("duplicate or missing threshold")
    total = 0
    with path.open(newline="") as f:
        for i, (row, t) in enumerate(
            zip(csv.DictReader(f), thresholds, strict=True), 1
        ):
            if int(row["variant_id"]) != i or float(row["threshold"]) != t:
                raise ValueError(f"bad row {i}")
            total += int(row["blood_trades"])
    if total != 5_050_000:
        raise ValueError("trade count mismatch")
    print(f"Checked {N} distinct settings, {total} trades")


if __name__ == "__main__":
    export()
