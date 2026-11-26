from __future__ import annotations

from dataclasses import dataclass, field
import time


@dataclass
class MarketEvent:
    market_id: str
    symbol: str
    timeframe: str
    strike_price: float
    spot_price: float
    oracle_price: float
    yes_bid: float
    yes_ask: float
    no_bid: float
    no_ask: float
    seconds_to_expiry: float
    total_duration_sec: float
    volatility_sigma: float = 0.45
    vpin: float = 0.25
    book_entropy: float = 0.65
    spike_zscore: float = 0.0
    timestamp: float = field(default_factory=time.time)

    @property
    def spread(self) -> float:
        return max(0.0, self.yes_ask - self.yes_bid)

    @property
    def mid_yes(self) -> float:
        return (self.yes_bid + self.yes_ask) / 2.0

    @property
    def phase(self) -> str:
        if self.seconds_to_expiry <= 45:
            return "closing"
        ratio = self.seconds_to_expiry / max(1.0, self.total_duration_sec)
        if ratio > 0.75:
            return "opening"
        return "mid"


@dataclass
class Signal:
    strategy: str
    market_id: str
    symbol: str
    timeframe: str
    side: str
    order_type: str
    price: float
    edge: float
    confidence: float
    reason: str
    timestamp: float = field(default_factory=time.time)


@dataclass
class TradeRecord:
    trade_id: str
    strategy: str
    market_id: str
    symbol: str
    timeframe: str
    side: str
    order_type: str
    entry_price: float
    size_usd: float
    fee_usd: float
    pnl_usd: float
    status: str
    timestamp: float = field(default_factory=time.time)
