from __future__ import annotations

import argparse
import asyncio
import random
import time
from config import BotConfig
from dashboard.server import DashboardServer
from execution.risk_manager import RiskManager
from execution.shadow_sim import ShadowSimulator
from feeds.binance_ws import BinanceSpotFeed
from feeds.chainlink_oracle import ChainlinkOracleFeed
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

try:
    import uvloop
    uvloop.install()
except ImportError:
    pass


def build_strategies(cfg: BotConfig):
    return [
        BtcEthMakerQuoteStrategy(min_spread=cfg.min_spread),
        CryptoEntropyMakerStrategy(),
        BtcEthDirectionalEdgeStrategy(),
        CryptoDigitalSigmaEdgeStrategy(),
        Crypto5mMidcycleStrategy(),
        CryptoDistanceEdgeStrategy(),
        CryptoSpikeReversionStrategy(),
        BtcEthConvergenceStrategy(min_oracle_diff_pct=cfg.convergence_min_oracle_diff_pct),
    ]


async def run_bot(cfg: BotConfig, demo: bool = False, enable_dashboard: bool = True) -> None:
    cfg.load_tuned_params()
    risk = RiskManager(cfg)
    sim = ShadowSimulator(cfg.trades_db)
    recorder = MarketRecorder(cfg.snapshot_db) if cfg.record_snapshots else None
    strategies = build_strategies(cfg)
    binance = BinanceSpotFeed()
    oracle = ChainlinkOracleFeed(cfg.polygon_rpc_urls)
    stop_event = asyncio.Event()

    dash = None
    if enable_dashboard and cfg.enable_dashboard:
        dash = DashboardServer(cfg, risk=risk, strategies=strategies, oracle_feed=oracle)
        await dash.start()
        print(f"[Dashboard] http://{cfg.dashboard_host}:{cfg.dashboard_port}")

    tasks = []
    if not demo:
        tasks.append(asyncio.create_task(binance.run(stop_event)))
        tasks.append(asyncio.create_task(oracle.run(stop_event)))

    cycles = 25 if demo else 10**9
    try:
        for i in range(cycles):
            strike = 95000.0
            spot = binance.prices.get("BTC", strike + random.gauss(0, 150))
            orc = oracle.prices.get("BTC", spot + random.gauss(0, 12))
            sec_left = max(5.0, 300.0 - (i % 60) * 5.0)
            yes_mid = min(0.93, max(0.07, 0.5 + (spot - strike) / 800.0))
            ev = MarketEvent(
                market_id=f"BTC-5m-{int(time.time() // 300)}",
                symbol="BTC",
                timeframe="5m",
                strike_price=strike,
                spot_price=spot,
                oracle_price=orc,
                yes_bid=round(max(0.02, yes_mid - 0.012), 3),
                yes_ask=round(min(0.98, yes_mid + 0.012), 3),
                no_bid=round(max(0.02, 1.0 - yes_mid - 0.012), 3),
                no_ask=round(min(0.98, 1.0 - yes_mid + 0.012), 3),
                seconds_to_expiry=sec_left,
                total_duration_sec=300.0,
                volatility_sigma=binance.realized_vol("BTC"),
                vpin=random.uniform(0.15, 0.55),
                book_entropy=random.uniform(0.55, 0.85),
                spike_zscore=random.gauss(0, 1.0),
            )
            if recorder:
                recorder.record(ev)
            for strat in strategies:
                for sig in strat.evaluate(ev):
                    size = risk.compute_size_usd(sig, ev)
                    rec = sim.execute(sig, ev, size)
                    if rec:
                        risk.record_outcome(rec.strategy, rec.pnl_usd)
                        print(f"[{rec.strategy}] {rec.side} @{rec.entry_price} size=${rec.size_usd} pnl=${rec.pnl_usd:+.2f} eq=${risk.equity:.2f}")
            await asyncio.sleep(0.05 if demo else 1.0)
    finally:
        stop_event.set()
        for t in tasks:
            t.cancel()
        if dash:
            await dash.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", default="shadow", choices=["shadow", "live"])
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--record", action="store_true")
    parser.add_argument("--no-dashboard", action="store_true")
    parser.add_argument("--dashboard-port", type=int, default=8080)
    args = parser.parse_args()

    cfg = BotConfig()
    cfg.mode = args.mode
    if args.record:
        cfg.record_snapshots = True
    cfg.dashboard_port = args.dashboard_port
    asyncio.run(run_bot(cfg, demo=args.demo, enable_dashboard=not args.no_dashboard))
