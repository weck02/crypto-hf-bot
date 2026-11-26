from __future__ import annotations

import asyncio
import time
import aiohttp

CHAINLINK_POLYGON_FEEDS = {
    "BTC": "0xc907E116054Ad103354f2D350FD2514433D57F6f",
    "ETH": "0xF9680D99D6C9589e2a93a78A04A279e509205945",
    "SOL": "0x10C8264C0935b3B9870013e057f330Ff3e9C56dC",
    "XRP": "0x785ba89291f676b5386652eB12b30cF361020694",
}
LATEST_ROUND_DATA_SELECTOR = "0xfeaf968c"


class PolygonRpcPool:
    def __init__(self, urls: list[str], cooldown_sec: float = 45.0) -> None:
        self.urls = list(urls)
        self.cooldown_sec = cooldown_sec
        self._blocked_until: dict[str, float] = {}
        self._latencies_ms: dict[str, float] = {}
        self._errors: dict[str, int] = {u: 0 for u in self.urls}
        self._idx = 0

    def health_snapshot(self) -> list[dict]:
        now = time.time()
        out = []
        for u in self.urls:
            blocked = max(0.0, self._blocked_until.get(u, 0.0) - now)
            out.append({
                "url": u,
                "status": "cooldown" if blocked > 0 else "healthy",
                "cooldown_sec": round(blocked, 1),
                "latency_ms": round(self._latencies_ms.get(u, 0.0), 1),
                "errors": self._errors.get(u, 0),
            })
        return out

    def _next_url(self) -> str:
        now = time.time()
        for _ in range(len(self.urls)):
            url = self.urls[self._idx % len(self.urls)]
            self._idx += 1
            if now >= self._blocked_until.get(url, 0.0):
                return url
        return self.urls[0]

    async def call(self, session: aiohttp.ClientSession, method: str, params: list) -> dict:
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        for _ in range(len(self.urls)):
            url = self._next_url()
            t0 = time.perf_counter()
            try:
                async with session.post(url, json=payload, timeout=3.5) as resp:
                    if resp.status == 429 or resp.status >= 500:
                        self._blocked_until[url] = time.time() + self.cooldown_sec
                        self._errors[url] = self._errors.get(url, 0) + 1
                        continue
                    data = await resp.json()
                    dt_ms = (time.perf_counter() - t0) * 1000.0
                    prev = self._latencies_ms.get(url, dt_ms)
                    self._latencies_ms[url] = 0.7 * prev + 0.3 * dt_ms
                    return data
            except Exception:
                self._blocked_until[url] = time.time() + self.cooldown_sec
                self._errors[url] = self._errors.get(url, 0) + 1
        raise RuntimeError("All Polygon RPC endpoints unavailable")


class ChainlinkOracleFeed:
    def __init__(self, rpc_urls: list[str], poll_interval: float = 3.0) -> None:
        self.pool = PolygonRpcPool(rpc_urls)
        self.poll_interval = poll_interval
        self.prices: dict[str, float] = {}

    async def poll_once(self, session: aiohttp.ClientSession) -> dict[str, float]:
        for sym, addr in CHAINLINK_POLYGON_FEEDS.items():
            try:
                res = await self.pool.call(
                    session,
                    "eth_call",
                    [{"to": addr, "data": LATEST_ROUND_DATA_SELECTOR}, "latest"],
                )
                hex_val = res.get("result", "")
                if hex_val and len(hex_val) >= 130:
                    answer_hex = hex_val[2 + 64 : 2 + 128]
                    price = int(answer_hex, 16) / 1e8
                    if price > 0:
                        self.prices[sym] = price
            except Exception:
                continue
        return dict(self.prices)

    async def run(self, stop_event: asyncio.Event) -> None:
        async with aiohttp.ClientSession() as session:
            while not stop_event.is_set():
                await self.poll_once(session)
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=self.poll_interval)
                except asyncio.TimeoutError:
                    pass
