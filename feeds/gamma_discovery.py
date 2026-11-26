from __future__ import annotations

import aiohttp


class GammaDiscoveryFeed:
    GAMMA_URL = "https://gamma-api.polymarket.com/markets"

    async def fetch_active_crypto_markets(self, session: aiohttp.ClientSession, limit: int = 25) -> list[dict]:
        params = {"active": "true", "closed": "false", "limit": str(limit)}
        try:
            async with session.get(self.GAMMA_URL, params=params, timeout=5) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()
                return [
                    m for m in data
                    if any(s in str(m.get("question", "")).upper() for s in ("BTC", "ETH", "SOL", "XRP", "BITCOIN", "ETHEREUM"))
                ]
        except Exception:
            return []
