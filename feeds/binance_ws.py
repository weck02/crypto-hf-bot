from __future__ import annotations

import asyncio
from collections import deque
import math
import time
import websockets

try:
    import orjson as _json
    def _loads(raw: str | bytes) -> dict:
        return _json.loads(raw)
except ImportError:
    import json as _json
    def _loads(raw: str | bytes) -> dict:
        return _json.loads(raw)


class BinanceSpotFeed:
    STREAM_URL = "wss://stream.binance.com:9443/stream?streams=btcusdt@trade/ethusdt@trade/solusdt@trade/xrpusdt@trade"

    def __init__(self, max_points: int = 1800, min_sample_sec: float = 0.5) -> None:
        self.prices: dict[str, float] = {}
        self.history: dict[str, deque[tuple[float, float]]] = {
            s: deque(maxlen=max_points) for s in ("BTC", "ETH", "SOL", "XRP")
        }
        self._last_ts: dict[str, float] = {}
        self.min_sample_sec = min_sample_sec

    def update(self, symbol: str, price: float, ts: float | None = None) -> None:
        now = ts or time.time()
        self.prices[symbol] = price
        if now - self._last_ts.get(symbol, 0.0) >= self.min_sample_sec:
            self.history[symbol].append((now, price))
            self._last_ts[symbol] = now

    def realized_vol(self, symbol: str) -> float:
        pts = self.history.get(symbol)
        if not pts or len(pts) < 10:
            return 0.45
        rets = []
        prev = pts[0][1]
        for _, p in list(pts)[1:]:
            if prev > 0 and p > 0:
                rets.append(math.log(p / prev))
            prev = p
        if len(rets) < 5:
            return 0.45
        mean = sum(rets) / len(rets)
        var = sum((r - mean) ** 2 for r in rets) / max(1, len(rets) - 1)
        return max(0.10, min(2.5, math.sqrt(var) * math.sqrt(365 * 24 * 3600 / max(self.min_sample_sec, 0.5))))

    async def run(self, stop_event: asyncio.Event) -> None:
        sym_map = {"BTCUSDT": "BTC", "ETHUSDT": "ETH", "SOLUSDT": "SOL", "XRPUSDT": "XRP"}
        while not stop_event.is_set():
            try:
                async with websockets.connect(self.STREAM_URL, ping_interval=20) as ws:
                    async for raw in ws:
                        if stop_event.is_set():
                            break
                        msg = _loads(raw)
                        data = msg.get("data", {})
                        sym = sym_map.get(data.get("s", ""))
                        if sym and "p" in data:
                            self.update(sym, float(data["p"]))
            except Exception:
                await asyncio.sleep(2.0)
