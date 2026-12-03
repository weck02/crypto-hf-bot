from __future__ import annotations

import argparse
import asyncio
import random
import time
import aiohttp
from config import BotConfig
from dashboard.server import DashboardServer
from execution.risk_manager import RiskManager
from execution.shadow_sim import ShadowSimulator
from feeds.binance_ws import BinanceSpotFeed
from feeds.chainlink_oracle import ChainlinkOracleFeed
from feeds.gamma_discovery import GammaDiscoveryFeed
from feeds.polymarket_clob_ws import PolymarketClobFeed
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
    gamma = GammaDiscoveryFeed()
    clob = PolymarketClobFeed()
    stop_event = asyncio.Event()

    dash = None
    if enable_dashboard and cfg.enable_dashboard:
        dash = DashboardServer(cfg, risk=risk, strategies=strategies, oracle_feed=oracle)
        await dash.start()
        print(f"[Dashboard] http://{cfg.dashboard_host}:{cfg.dashboard_port}")

    tasks = []
    live_markets: list[dict] = []
    if not demo:
        tasks.append(asyncio.create_task(binance.run(stop_event)))
        tasks.append(asyncio.create_task(oracle.run(stop_event)))
        async with aiohttp.ClientSession() as session:
            live_markets = await gamma.fetch_active_crypto_markets(session)
        token_ids = [t for m in live_markets[:8] for t in (m["yes_token"], m["no_token"])]
        if token_ids:
            tasks.append(asyncio.create_task(clob.run(token_ids, stop_event)))
            print(f"[Gamma/CLOB] {len(live_markets)} aktiv kripto piac betoltve ({len(token_ids)} token).")

    cycle_strikes: dict[str, float] = {}
    active_cycle_id: dict[str, str] = {}
    cycles = 35 if demo else 10**9

    try:
        for i in range(cycles):
            now = time.time()
            for sym in ("BTC", "ETH"):
                spot = binance.prices.get(sym)
                orc = oracle.prices.get(sym)
                if demo:
                    spot = spot or (95000.0 if sym == "BTC" else 3400.0) + random.gauss(0, 60 if sym == "BTC" else 8)
                    orc = orc or spot + random.gauss(0, 5)
                if not spot or not orc:
                    continue

                bucket = int(now // 300)
                market_id = f"{sym}-5m-{bucket}"
                prev_id = active_cycle_id.get(sym)
                if prev_id and prev_id != market_id:
                    settled = sim.settle_market(prev_id, orc, cycle_strikes.get(prev_id, orc))
                    for srec in settled:
                        risk.record_outcome(srec.strategy, srec.pnl_usd)
                        print(f"[SETTLED {srec.strategy}] {srec.market_id} {srec.side} pnl=${srec.pnl_usd:+.2f} eq=${risk.equity:.2f}")

                active_cycle_id[sym] = market_id
                if market_id not in cycle_strikes:
                    cycle_strikes[market_id] = orc
                strike = cycle_strikes[market_id]
                sec_left = max(1.0, 300.0 - (now % 300.0))

                # Ha van valos CLOB konyv az adott szimbolumhoz, azt hasznaljuk
                matched = next((m for m in live_markets if m["symbol"] == sym), None)
                yes_book = clob.books.get(matched["yes_token"]) if matched else None
                no_book = clob.books.get(matched["no_token"]) if matched else None
                if yes_book and yes_book["bids"] and yes_book["asks"]:
                    yes_bid, yes_ask = yes_book["bids"][0][0], yes_book["asks"][0][0]
                else:
                    yes_mid = min(0.94, max(0.06, 0.5 + (spot - strike) / max(strike * 0.008, 1.0)))
                    yes_bid, yes_ask = round(max(0.02, yes_mid - 0.012), 3), round(min(0.98, yes_mid + 0.012), 3)

                if no_book and no_book["bids"] and no_book["asks"]:
                    no_bid, no_ask = no_book["bids"][0][0], no_book["asks"][0][0]
                else:
                    no_bid, no_ask = round(max(0.02, 1.0 - yes_ask), 3), round(min(0.98, 1.0 - yes_bid), 3)

                ev = MarketEvent(
                    market_id=market_id,
                    symbol=sym,
                    timeframe="5m",
                    strike_price=strike,
                    spot_price=spot,
                    oracle_price=orc,
                    yes_bid=yes_bid,
                    yes_ask=yes_ask,
                    no_bid=no_bid,
                    no_ask=no_ask,
                    seconds_to_expiry=sec_left,
                    total_duration_sec=300.0,
                    volatility_sigma=binance.realized_vol(sym),
                    vpin=0.28,
                    book_entropy=0.68,
                    spike_zscore=0.0,
                )
                if recorder:
                    recorder.record(ev)
                for strat in strategies:
                    for sig in strat.evaluate(ev):
                        size = risk.compute_size_usd(sig, ev)
                        rec = sim.open_position(sig, ev, size)
                        if rec:
                            print(f"[OPEN {rec.strategy}] {rec.market_id} {rec.side} @{rec.entry_price} size=${rec.size_usd} ({sig.reason})")
            await asyncio.sleep(0.2 if demo else 2.0)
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
