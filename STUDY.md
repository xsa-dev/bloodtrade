# What scales when one process tests 100,000 parameter settings?

Engineering note · 30 December 2026 · [benchmark source](benchmark.py)

In this offline test, increasing the number of sequential Freqtrade backtests from 1,000 to 10,000 added **1.84 MiB of peak process memory**, while elapsed time rose from **35.12 to 359.03 seconds**. If the task is parameter search, try reusing the engine before allocating a process per configuration. We did not measure a fleet of bots.

## Observations

One run per cell, one fresh process per engine and batch size. Each process reuses its input across the batch. All batches completed.

| Settings | Engine | Peak RSS (MiB) | CPU (s) | Wall (s) | Trades |
|---:|:---|---:|---:|---:|---:|
| 1,000 | BloodTrade | 1.08 | 0.003150 | 0.003481 | 50,500 |
| 1,000 | Freqtrade | 291.73 | 34.272619 | 35.121246 | 50,500 |
| 10,000 | BloodTrade | 2.05 | 0.027858 | 0.028556 | 505,000 |
| 10,000 | Freqtrade | 293.58 | 344.302534 | 359.025348 | 505,000 |
| 100,000 | BloodTrade | 10.58 | 0.272331 | 0.283115 | 5,050,000 |
| 100,000 | Freqtrade | 296.55 | 3308.773726 | 3407.138482 | 5,050,000 |

For every setting, trade counts matched the expected count and both engines agreed on aggregate fees and closing balance within 1e-8 USDT. This does not establish fill-by-fill equivalence on arbitrary data. See `compare.py` for separate small per-trade checks.

## What the numbers mean

- The same 1,000 synthetic five-minute bars drive a single long-only rule. Buy at the next open after a rise above the threshold, exit at the next open after a decline. Initial balance 1,000 USDT, stake 100, fee 0.1% each side.
- Thresholds are distinct but only **100 different signal patterns** exist. Every configuration runs independently without result caching. The workload is not 10,000 unique trading algorithms.
- Linux `wait4` reports peak RSS and user plus system CPU time. Monotonic wall time includes process startup, imports, input parsing, preparation, simulation and summary output. Building, input generation and comparison are excluded. Both processes retain summaries, not all trade histories.
- BloodTrade is a specialized loop. Freqtrade builds a pandas OHLCV frame and runs its general backtester including order and wallet logic. The difference is not a language benchmark or a prediction of live trading performance. There is no exchange traffic, and no evidence here about investment returns.
- One observation per large batch cannot quantify noise. Before generalizing, repeat with real market histories, separate startup from steady-state time, and test more execution rules.

## Reproduction

Apple M1 Max, Linux aarch64 7.3.0-11-1-ARCH, Blood 0.0.26 (`--opt 1`), CPython 3.12.16, Freqtrade 2026.11. Requires `cc`, Blood and `uv`. Run from the extracted directory:

```sh
uv venv --python 3.12.16
uv pip install -r benchmarks/requirements.lock
.venv/bin/python benchmark.py --sizes 1000 10000 100000 --repeats 1
.venv/bin/python export_variants.py
```

Compare `benchmarks/bin/results.csv` against `benchmarks/scale.csv`. The smaller `benchmarks/sample.csv` contains three trials for 1, 10 and 100 settings. See `README.md` for the extended test.

## Data provenance

`benchmarks/scale.csv` stores six measured batch summaries. The timed process checked every one of the 100,000 individual results against Freqtrade before saving the last two rows. It did not persist individual results. `benchmarks/variants.csv` is a separate deterministic replay, not the original raw output. BloodTrade ran all thresholds again, and the `ft_reference_*` columns use one additional Freqtrade run per distinct signal pattern (100 total). `ft_reference_threshold` identifies the representative used. No replay timings enter the table. The short reference replay ran on the same host during the final timed batch.
