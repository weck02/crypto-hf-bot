from __future__ import annotations

import argparse
import math
import random
import sqlite3
import time
from config import BotConfig
from execution.risk_manager import RiskManager
from models import MarketEvent
from research.recorder import MarketRecorder
from strategies.convergence import BtcEthConvergenceStrategy
from strategies.directional_sigma import (
    BtcEthDirectionalEdgeStrategy,
    Crypto5mMidcycleStrategy,
    CryptoDigitalSigmaEdgeStrategy,
    CryptoDistanceEdgeStrategy,
    CryptoSpikeReversionStrategy,
)
from strategies.maker_quote import BtcEthMakerQuoteStrategy, CryptoEntropyMakerStrategy


def generate_sample_db(db_path: str, n_events: int = 300) -> None:
    rec = MarketRecorder(db_path)
    base_ts = time.time() - n_events * 5
    for i in range(n_events):
        strike = 95000.0
        drift = random.gauss(0, 140)
        spot = strike + drift
        oracle = spot + random.gauss(0, 15)
        sec_left = max(5.0, 300.0 - (i % 60) * 5.0)
        yes_mid = min(0.93, max(0.07, 0.5 + drift / 800.0))
        rec.record(
            MarketEvent(
                market_id=f"BTC-5m-{i // 60}",
                symbol="BTC",
                timeframe="5m",
                strike_price=strike,
                spot_price=spot,
                oracle_price=oracle,
                yes_bid=round(max(0.02, yes_mid - 0.012), 3),
                yes_ask=round(min(0.98, yes_mid + 0.012), 3),
                no_bid=round(max(0.02, 1 - yes_mid - 0.012), 3),
                no_ask=round(min(0.98, 1 - yes_mid + 0.012), 3),
                seconds_to_expiry=sec_left,
                total_duration_sec=300.0,
                volatility_sigma=0.48,
                vpin=random.uniform(0.15, 0.65),
                book_entropy=random.uniform(0.5, 0.85),
                spike_zscore=random.gauss(0, 1.1),
                timestamp=base_ts + i * 5,
            )
        )


def run_backtest(db_path: str, config: BotConfig | None = None) -> dict:
    cfg = config or BotConfig()
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            "SELECT ts, market_id, symbol, timeframe, strike_price, spot_price, oracle_price, yes_bid, yes_ask, no_bid, no_ask, seconds_to_expiry, total_duration_sec, volatility_sigma, vpin, book_entropy, spike_zscore FROM snapshots ORDER BY ts ASC"
        ).fetchall()
    if not rows:
        return {"trades": 0, "pnl": 0.0, "win_rate": 0.0, "sharpe": 0.0, "max_drawdown": 0.0}

    split = int(len(rows) * 0.7)
    test_rows = rows[split:] if split < len(rows) else rows
    risk = RiskManager(cfg)
    strategies = [
        BtcEthMakerQuoteStrategy(min_spread=cfg.min_spread),
        CryptoEntropyMakerStrategy(),
        BtcEthDirectionalEdgeStrategy(),
        CryptoDigitalSigmaEdgeStrategy(),
        Crypto5mMidcycleStrategy(),
        CryptoDistanceEdgeStrategy(),
        CryptoSpikeReversionStrategy(),
        BtcEthConvergenceStrategy(min_oracle_diff_pct=cfg.convergence_min_oracle_diff_pct),
    ]
    pnls: list[float] = []
    peak = risk.equity
    max_dd = 0.0

    for r in test_rows:
        ev = MarketEvent(
            timestamp=r[0], market_id=r[1], symbol=r[2], timeframe=r[3],
            strike_price=r[4], spot_price=r[5], oracle_price=r[6],
            yes_bid=r[7], yes_ask=r[8], no_bid=r[9], no_ask=r[10],
            seconds_to_expiry=r[11], total_duration_sec=r[12],
            volatility_sigma=r[13], vpin=r[14], book_entropy=r[15], spike_zscore=r[16],
        )
        for strat in strategies:
            for sig in strat.evaluate(ev):
                size = risk.compute_size_usd(sig, ev)
                if size <= 0:
                    continue
                won = (ev.oracle_price >= ev.strike_price and sig.side == "YES") or (
                    ev.oracle_price < ev.strike_price and sig.side == "NO"
                )
                pnl = (size / max(0.05, sig.price)) * (1.0 - sig.price) if won else -size
                risk.record_outcome(sig.strategy, pnl)
                pnls.append(pnl)
                peak = max(peak, risk.equity)
                max_dd = max(max_dd, (peak - risk.equity) / max(1.0, peak))

    wins = sum(1 for p in pnls if p > 0)
    mean = sum(pnls) / len(pnls) if pnls else 0.0
    std = math.sqrt(sum((p - mean) ** 2 for p in pnls) / max(1, len(pnls) - 1)) if len(pnls) > 1 else 1.0
    sharpe = (mean / std) * math.sqrt(len(pnls)) if std > 0 else 0.0
    return {
        "trades": len(pnls),
        "pnl": round(sum(pnls), 2),
        "win_rate": round((wins / len(pnls)) * 100.0, 1) if pnls else 0.0,
        "sharpe": round(sharpe, 2),
        "max_drawdown": round(max_dd * 100.0, 2),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="market_snapshots.db")
    parser.add_argument("--generate-sample", action="store_true")
    args = parser.parse_args()
    if args.generate_sample:
        generate_sample_db(args.db)
    print(run_backtest(args.db))
