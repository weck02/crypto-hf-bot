from __future__ import annotations

from models import MarketEvent, Signal
from strategies.base import BaseStrategy


class BtcEthConvergenceStrategy(BaseStrategy):
    name = "btc_eth_convergence"
    layer = "Layer 3 (Convergence)"

    def __init__(self, min_oracle_diff_pct: float = 0.0015) -> None:
        self.min_oracle_diff_pct = min_oracle_diff_pct

    def evaluate(self, event: MarketEvent) -> list[Signal]:
        if not self.enabled or not (5.0 <= event.seconds_to_expiry <= 45.0):
            return []
        diff_pct = (event.oracle_price - event.strike_price) / max(event.strike_price, 1e-6)
        if abs(diff_pct) < self.min_oracle_diff_pct:
            return []
        side = "YES" if diff_pct > 0 else "NO"
        bid = event.yes_bid if side == "YES" else event.no_bid
        quote = round(min(0.95, max(0.85, bid + 0.005)), 3)
        return [
            Signal(
                strategy=self.name,
                market_id=event.market_id,
                symbol=event.symbol,
                timeframe=event.timeframe,
                side=side,
                order_type="post_only",
                price=quote,
                edge=max(0.02, 1.0 - quote),
                confidence=0.92,
                reason=f"T-{event.seconds_to_expiry:.0f}s, oracle_diff={diff_pct:.3%}",
            )
        ]
