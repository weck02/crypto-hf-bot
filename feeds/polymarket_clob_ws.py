from __future__ import annotations

import asyncio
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


class PolymarketClobFeed:
    WS_URL = "wss://ws-subscriptions-clob.polymarket.com/ws/market"

    def __init__(self, max_levels: int = 10, coalesce_ms: float = 100.0) -> None:
        self.max_levels = max_levels
        self.coalesce_ms = coalesce_ms
        self.books: dict[str, dict] = {}
        self._last_emit: dict[str, float] = {}

    def update_book(self, token_id: str, bids: list[tuple[float, float]], asks: list[tuple[float, float]]) -> bool:
        now = time.time() * 1000.0
        self.books[token_id] = {
            "bids": sorted(bids, key=lambda x: x[0], reverse=True)[: self.max_levels],
            "asks": sorted(asks, key=lambda x: x[0])[: self.max_levels],
            "ts": now,
        }
        if now - self._last_emit.get(token_id, 0.0) >= self.coalesce_ms:
            self._last_emit[token_id] = now
            return True
        return False

    async def run(self, token_ids: list[str], stop_event: asyncio.Event) -> None:
        if not token_ids:
            return
        while not stop_event.is_set():
            try:
                async with websockets.connect(self.WS_URL, ping_interval=20) as ws:
                    await ws.send('{"assets_ids": ' + str(token_ids).replace("'", '"') + ', "type": "market"}')
                    async for raw in ws:
                        if stop_event.is_set():
                            break
                        msg = _loads(raw)
                        asset = msg.get("asset_id")
                        if asset and "bids" in msg and "asks" in msg:
                            bids = [(float(b["price"]), float(b["size"])) for b in msg["bids"]]
                            asks = [(float(a["price"]), float(a["size"])) for a in msg["asks"]]
                            self.update_book(asset, bids, asks)
            except Exception:
                await asyncio.sleep(2.0)
