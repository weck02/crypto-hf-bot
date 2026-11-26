from __future__ import annotations

import math
from models import MarketEvent, Signal
from strategies.base import BaseStrategy


def polymarket_taker_fee(price: float) -> float:
    return 0.07 * price * (1.0 - price)


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


class BtcEthDirectionalEdgeStrategy(BaseStrategy):
    name = "btc_eth_directional_edge"
    layer = "Layer 2 (Directional)"

    def evaluate(self, event: MarketEvent) -> list[Signal]:
        if not self.enabled or event.phase == "closing":
            return []
        diff_pct = (event.oracle_price - event.strike_price) / max(event.strike_price, 1e-6)
        fair_yes = _norm_cdf(diff_pct / max(0.001, event.volatility_sigma * math.sqrt(max(1.0, event.seconds_to_expiry) / (365 * 86400))))
        yes_edge = fair_yes - event.yes_ask
        no_edge = (1.0 - fair_yes) - event.no_ask
        if yes_edge > 2.0 * polymarket_taker_fee(event.yes_ask) and yes_edge > 0.02:
            return [Signal(self.name, event.market_id, event.symbol, event.timeframe, "YES", "taker", event.yes_ask, yes_edge, min(0.9, fair_yes), f"Oracle fair={fair_yes:.3f}")]
        if no_edge > 2.0 * polymarket_taker_fee(event.no_ask) and no_edge > 0.02:
            return [Signal(self.name, event.market_id, event.symbol, event.timeframe, "NO", "taker", event.no_ask, no_edge, min(0.9, 1 - fair_yes), f"Oracle fair_no={1-fair_yes:.3f}")]
        return []


class CryptoDigitalSigmaEdgeStrategy(BaseStrategy):
    name = "crypto_digital_sigma_edge"
    layer = "Layer 2 (Directional)"

    def evaluate(self, event: MarketEvent) -> list[Signal]:
        if not self.enabled or event.phase == "closing" or event.spot_price <= 0 or event.strike_price <= 0:
            return []
        t_years = max(1.0, event.seconds_to_expiry) / (365.0 * 86400.0)
        sigma = max(0.10, event.volatility_sigma)
        d2 = (math.log(event.spot_price / event.strike_price) - 0.5 * sigma * sigma * t_years) / (sigma * math.sqrt(t_years))
        fair_yes = _norm_cdf(d2)
        edge_yes = fair_yes - event.yes_ask
        edge_no = (1.0 - fair_yes) - event.no_ask
        if edge_yes > 2.0 * polymarket_taker_fee(event.yes_ask) and edge_yes > 0.025:
            return [Signal(self.name, event.market_id, event.symbol, event.timeframe, "YES", "taker", event.yes_ask, edge_yes, fair_yes, f"N(d2)={fair_yes:.3f}")]
        if edge_no > 2.0 * polymarket_taker_fee(event.no_ask) and edge_no > 0.025:
            return [Signal(self.name, event.market_id, event.symbol, event.timeframe, "NO", "taker", event.no_ask, edge_no, 1 - fair_yes, f"1-N(d2)={1-fair_yes:.3f}")]
        return []


class Crypto5mMidcycleStrategy(BaseStrategy):
    name = "crypto_5m_midcycle"
    layer = "Layer 2 (Directional)"

    def evaluate(self, event: MarketEvent) -> list[Signal]:
        if not self.enabled or event.timeframe != "5m":
            return []
        if not (135.0 <= event.seconds_to_expiry <= 165.0):
            return []
        side = "YES" if event.spot_price >= event.strike_price else "NO"
        price = event.yes_ask if side == "YES" else event.no_ask
        if price > 0.72:
            return []
        return [Signal(self.name, event.market_id, event.symbol, event.timeframe, side, "taker", price, 0.03, 0.64, "5m midcycle continuation")]


class CryptoDistanceEdgeStrategy(BaseStrategy):
    name = "crypto_distance_edge"
    layer = "Layer 2 (Directional)"

    def evaluate(self, event: MarketEvent) -> list[Signal]:
        if not self.enabled or event.timeframe != "15m" or event.phase == "closing":
            return []
        dist_pct = (event.spot_price - event.strike_price) / max(event.strike_price, 1e-6)
        if abs(dist_pct) < 0.002:
            return []
        side = "YES" if dist_pct > 0 else "NO"
        price = event.yes_ask if side == "YES" else event.no_ask
        if price < 0.78:
            return [Signal(self.name, event.market_id, event.symbol, event.timeframe, side, "taker", price, 0.028, 0.68, f"Distance={dist_pct:.3%}")]
        return []


class CryptoSpikeReversionStrategy(BaseStrategy):
    name = "crypto_spike_reversion"
    layer = "Layer 2 (Directional)"

    def evaluate(self, event: MarketEvent) -> list[Signal]:
        if not self.enabled or event.phase == "closing" or abs(event.spike_zscore) < 2.2:
            return []
        side = "NO" if event.spike_zscore > 0 else "YES"
        price = event.no_bid + 0.005 if side == "NO" else event.yes_bid + 0.005
        return [Signal(self.name, event.market_id, event.symbol, event.timeframe, side, "post_only", min(0.9, max(0.1, price)), 0.03, 0.61, f"Spike z={event.spike_zscore:.2f}")]
