from __future__ import annotations

from models import MarketEvent, Signal
from strategies.base import BaseStrategy


class BtcEthMakerQuoteStrategy(BaseStrategy):
    name = "btc_eth_maker_quote"
    layer = "Layer 1 (Maker)"

    def __init__(self, min_spread: float = 0.015) -> None:
        self.min_spread = min_spread

    def evaluate(self, event: MarketEvent) -> list[Signal]:
        if not self.enabled or event.phase == "closing" or event.spread < self.min_spread:
            return []
        skew = (event.oracle_price - event.strike_price) / max(event.strike_price, 1e-6)
        side = "YES" if skew >= 0 else "NO"
        price = round(event.yes_bid + 0.005, 3) if side == "YES" else round(event.no_bid + 0.005, 3)
        price = min(0.95, max(0.05, price))
        edge = event.spread * 0.5
        return [
            Signal(
                strategy=self.name,
                market_id=event.market_id,
                symbol=event.symbol,
                timeframe=event.timeframe,
                side=side,
                order_type="post_only",
                price=price,
                edge=edge,
                confidence=min(0.85, 0.55 + abs(skew) * 20),
                reason=f"Spread={event.spread:.3f}, skew={skew:.4%}",
            )
        ]


class CryptoEntropyMakerStrategy(BaseStrategy):
    name = "crypto_entropy_maker"
    layer = "Layer 1 (Maker)"

    def __init__(self, min_entropy: float = 0.55, max_vpin: float = 0.55) -> None:
        self.min_entropy = min_entropy
        self.max_vpin = max_vpin

    def evaluate(self, event: MarketEvent) -> list[Signal]:
        if not self.enabled or event.phase == "closing":
            return []
        if event.book_entropy < self.min_entropy or event.vpin > self.max_vpin:
            return []
        side = "YES" if event.spot_price >= event.strike_price else "NO"
        price = round((event.yes_bid if side == "YES" else event.no_bid) + 0.004, 3)
        price = min(0.94, max(0.06, price))
        return [
            Signal(
                strategy=self.name,
                market_id=event.market_id,
                symbol=event.symbol,
                timeframe=event.timeframe,
                side=side,
                order_type="post_only",
                price=price,
                edge=max(0.01, event.spread * 0.45),
                confidence=0.62,
                reason=f"Entropy={event.book_entropy:.2f}, VPIN={event.vpin:.2f}",
            )
        ]
