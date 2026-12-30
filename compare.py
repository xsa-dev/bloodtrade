import json
import subprocess
from math import isclose
from pathlib import Path

import pandas as pd
from freqtrade.enums import MarginMode, RunMode, TradingMode
from freqtrade.exchange import Exchange
from freqtrade.optimize.backtesting import Backtesting

ROOT = Path(__file__).resolve().parent
PAIR = "BTC/USDT"


def make_engine(fee):
    config = {
        "runmode": RunMode.BACKTEST,
        "trading_mode": TradingMode.SPOT,
        "margin_mode": MarginMode.NONE,
        "strategy": "Color",
        "timeframe": "5m",
        "user_data_dir": ROOT,
        "datadir": ROOT,
        "dry_run": True,
        "dry_run_wallet": 1000,
        "stake_currency": "USDT",
        "stake_amount": 100,
        "max_open_trades": 1,
        "fee": fee,
        "exchange": {"name": "binance", "pair_whitelist": [PAIR], "pair_blacklist": []},
        "pairlists": [{"method": "StaticPairList"}],
        "entry_pricing": {"price_side": "same"},
        "exit_pricing": {"price_side": "same"},
    }
    exchange = Exchange(config, validate=False)
    exchange._markets = {
        PAIR: {
            "symbol": PAIR,
            "id": "BTCUSDT",
            "base": "BTC",
            "quote": "USDT",
            "active": True,
            "spot": True,
            "type": "spot",
            "contract": False,
            "precision": {"amount": 1e-8, "price": 0.01},
            "limits": {
                "amount": {"min": 1e-8, "max": None},
                "cost": {"min": 1, "max": None},
            },
        }
    }
    engine = Backtesting(config, exchange)
    engine._set_strategy(engine.strategylist[0])
    return engine


def reference(df, fee):
    engine = make_engine(fee)
    return engine.backtest({PAIR: df.copy()}, df.date.iloc[0], df.date.iloc[-1])


def check(frame, fee):
    payload = {"bars": frame[["open", "close"]].to_dict("records"), "fee": fee}
    actual = json.loads(
        subprocess.check_output(
            [ROOT / "bloodtrade"], input=json.dumps(payload), text=True
        )
    )
    ref = reference(frame, fee)
    rows = ref["results"]
    expected = []
    fees = 0
    for t in rows.itertuples():
        a = t.amount * t.open_rate * t.fee_open
        b = t.amount * t.close_rate * t.fee_close
        fees += a + b
        expected.append(
            {
                "entry": frame.index[frame.date == t.open_date][0],
                "exit": frame.index[frame.date == t.close_date][0],
                "buy": t.open_rate,
                "sell": t.close_rate,
                "amount": t.amount,
                "fee_in": a,
                "fee_out": b,
                "profit": t.profit_abs,
                "ratio": t.profit_ratio,
                "forced": t.exit_reason == "force_exit",
            }
        )

    def compare(label, left, right):
        if not isclose(left, right, abs_tol=1e-8, rel_tol=0):
            raise AssertionError(f"{label}: Blood {left} vs Freqtrade {right}")

    compare("count", len(actual["trades"]), len(expected))
    for i, (trade, target) in enumerate(zip(actual["trades"], expected)):
        for k, v in target.items():
            compare(f"{i}.{k}", trade[k], v)
    compare("fees", actual["fees"], fees)
    compare("balance", actual["balance"], ref["final_balance"])
    compare("return", actual["total_return"], ref["final_balance"] / 1000 - 1)
    print(
        f"PASS bars={len(frame)} fee={fee} trades={len(expected)} fees={fees:.8f} balance={actual['balance']:.8f} return={actual['total_return']:.6%}"
    )


if __name__ == "__main__":
    df = pd.read_csv(ROOT / "candles.csv", names=["open", "close"], dtype=float)
    df["date"] = pd.date_range("2025-01-01", periods=len(df), freq="5min", tz="UTC")
    df["high"] = df[["open", "close"]].max(axis=1) + 1
    df["low"] = df[["open", "close"]].min(axis=1) - 1
    df["volume"] = 1000.0

    check(df, 0.001)
    check(df, 0.0)
    check(df.iloc[:11], 0.001)
    check(df.assign(close=df.open), 0.001)
    check(
        df.assign(
            open=df.open + 3, close=df.close + 3, high=df.high + 3, low=df.low + 3
        ),
        0.001,
    )
