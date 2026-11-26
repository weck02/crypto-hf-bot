from __future__ import annotations

import time
from config import BotConfig
from models import MarketEvent, Signal
from strategies.directional_sigma import polymarket_taker_fee


class RiskManager:
    FORCE_FLATTEN_SEC = {"5m": 30, "15m": 75, "1h": 240, "4h": 600}

    def __init__(self, config: BotConfig) -> None:
        self.config = config
        self.equity = config.initial_equity
        self.consecutive_losses: dict[str, int] = {}
        self.cooldown_until: dict[str, float] = {}
        self.open_exposure_by_side: dict[str, float] = {"YES": 0.0, "NO": 0.0}
        self.paused: bool = False

    def should_force_flatten(self, event: MarketEvent, strategy_name: str) -> bool:
        if strategy_name == "btc_eth_convergence":
            return False
        limit = self.FORCE_FLATTEN_SEC.get(event.timeframe, 60)
        return event.seconds_to_expiry <= limit

    def compute_size_usd(self, signal: Signal, event: MarketEvent) -> float:
        if self.paused:
            return 0.0
        now = time.time()
        if now < self.cooldown_until.get(signal.strategy, 0.0):
            return 0.0
        if event.vpin > 0.72 and signal.order_type == "post_only":
            return 0.0
        if signal.order_type == "taker":
            fee = polymarket_taker_fee(signal.price)
            if signal.edge <= 2.0 * fee:
                return 0.0
        odds = max(0.05, (1.0 - signal.price) / max(0.05, signal.price))
        kelly = max(0.0, (signal.confidence * odds - (1.0 - signal.confidence)) / odds)
        raw_size = self.equity * min(0.08, kelly * self.config.kelly_fraction)
        max_corr = self.equity * self.config.max_correlated_exposure_pct
        avail = max(0.0, max_corr - self.open_exposure_by_side.get(signal.side, 0.0))
        return round(min(raw_size, avail), 2)

    def record_outcome(self, strategy: str, pnl_usd: float) -> None:
        self.equity += pnl_usd
        if pnl_usd < 0:
            self.consecutive_losses[strategy] = self.consecutive_losses.get(strategy, 0) + 1
            if self.consecutive_losses[strategy] >= 3:
                self.cooldown_until[strategy] = time.time() + 300.0
                self.consecutive_losses[strategy] = 0
        else:
            self.consecutive_losses[strategy] = 0
