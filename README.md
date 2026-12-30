# BloodTrade

A minimal spot backtester written in Blood and a reproducible offline comparison with Freqtrade. **Research only. No live trading.**

[Read the study](STUDY.md) · [Batch measurements](benchmarks/scale.csv) · [Per-setting replay](benchmarks/variants.csv)

We tested 100,000 thresholds on 1,000 synthetic candles. All settings matched on trade count, total fees and closing balance within 1e-8 USDT. The thresholds produce 100 distinct signal patterns. This compares a specialized loop with a general backtesting engine, not two languages or a fleet of live bots.

## Quick start (Linux, Blood 0.0.26, cc, uv)

```sh
uv venv --python 3.12.16
uv pip install -r benchmarks/requirements.lock
.venv/bin/python benchmark.py --sizes 1 10 100 --repeats 3
```

See [reproduction instructions](STUDY.md#reproduction) for the full run.

## Check the simulator against Freqtrade

After the quick start, run these commands from the project root:

```sh
blood test && blood check && blood lint && blood build -o bloodtrade
.venv/bin/python compare.py
```

The executable reads JSON from standard input and writes a JSON report. Bar indices start at zero. Returns are fractions, not percentages.

```sh
echo '{"bars":[{"open":100,"close":102},{"open":102,"close":101},{"open":101,"close":100}],"fee":0.001}' | ./bloodtrade
```

The simulator starts with 1,000 USDT and holds at most one 100 USDT spot long. A rising candle signals entry and a falling candle signals exit. Orders fill at the next open. The final open only allows exits. The simulator rounds quantities down to eight decimal places and charges fees on both sides.

`compare.py` builds five-minute OHLCV bars from synthetic open and close prices in `candles.csv`. It sets BTC/USDT market metadata locally and calls Freqtrade's `Backtesting.backtest`. Reference fees come from Freqtrade's rates, quantities and fill prices. The five cases cover the baseline, zero fees, forced exit, no signals and fractional quantities. The absolute tolerance is `1e-8`. The simulator does not model stops, slippage, partial fills or exchange limits. These tests do not establish profitability.

## Batch benchmark

The quick start builds a C measurement helper and compiles Blood with `--opt 1` to avoid a Clang 23.1.5 vectorization warning. Raw measurements go to `benchmarks/bin/results.csv` unless you specify `--output`.

[Sample measurements](benchmarks/sample.csv) on Apple M1 Max, Linux aarch64 7.3.0-11-1-ARCH, Python 3.12.16 and Freqtrade 2026.11. Each column shows the median of three runs.

| Color settings | Engine | Peak RSS (MiB) | CPU (ms) | Wall time (ms) |
|---:|:---|---:|---:|---:|
|1|BloodTrade|1.06|0.423|0.507|
|1|Freqtrade|288.48|1279.429|1300.162|
|10|BloodTrade|1.06|0.389|0.432|
|10|Freqtrade|290.16|1693.788|1720.061|
|100|BloodTrade|1.06|0.715|0.890|
|100|Freqtrade|291.09|4443.258|4538.730|

Each trial starts a fresh process per engine and batch size. Engine order alternates between trials. Each process tests settings sequentially on the same 1,000 synthetic candles with a fresh balance per setting. For up to 100 settings, entry requires `close - open > (i + 0.5) / 100`, with `i` starting at zero. The benchmark expects `100 - i` trades and fails if fees or closing balances differ by more than `1e-8`.

`wait4` reports peak RSS and CPU time (user plus system). `CLOCK_MONOTONIC` measures elapsed time. CPU utilization is 100 times CPU time divided by elapsed time. Timing includes startup, imports, JSON parsing, data preparation, simulation and summary output. It excludes compilation, input generation and comparison. OS caches are not cleared. Scheduling noise can dominate submillisecond timings.

BloodTrade runs a specialized loop. Freqtrade loads its Python dependencies, builds OHLCV data and runs its general backtester. These measurements do not predict memory use for concurrent trading bots.

### Scaling to 100,000 settings

```sh
.venv/bin/python benchmark.py --sizes 1000 10000 100000 --repeats 1 --output benchmarks/bin/scale.csv
```

For larger batches, thresholds cycle through 100 intervals of width 0.01, selecting a different point on each pass. The benchmark runs every setting without caching results. The fixed history produces 100 distinct signal patterns. Each setting yields `100 - (i % 100)` trades, totaling 5,050,000 trades for 100,000 settings.

The script checks trade counts, fees and balances before updating the CSV for each batch size. Memory measurements include thresholds, summaries and JSON serialization, not permanent storage of all trades. The full run can take over an hour.
