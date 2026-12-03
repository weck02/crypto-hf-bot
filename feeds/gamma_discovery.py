from __future__ import annotations

import json
import time
import aiohttp


class GammaDiscoveryFeed:
    GAMMA_URL = "https://gamma-api.polymarket.com/markets"

    async def fetch_active_crypto_markets(self, session: aiohttp.ClientSession, limit: int = 40) -> list[dict]:
        params = {"active": "true", "closed": "false", "limit": str(limit)}
        try:
            async with session.get(self.GAMMA_URL, params=params, timeout=6) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()
                out = []
                for m in data:
                    q = str(m.get("question", "")).upper()
                    sym = next((s for s in ("BTC", "ETH", "SOL", "XRP") if s in q), None)
                    if not sym:
                        if "BITCOIN" in q:
                            sym = "BTC"
                        elif "ETHEREUM" in q:
                            sym = "ETH"
                    if not sym:
                        continue
                    raw_tokens = m.get("clobTokenIds", "[]")
                    try:
                        tokens = json.loads(raw_tokens) if isinstance(raw_tokens, str) else list(raw_tokens)
                    except Exception:
                        tokens = []
                    if len(tokens) >= 2:
                        out.append({
                            "market_id": str(m.get("id", m.get("conditionId", f"{sym}-live"))),
                            "question": m.get("question", ""),
                            "symbol": sym,
                            "yes_token": str(tokens[0]),
                            "no_token": str(tokens[1]),
                            "end_date": m.get("endDate", ""),
                            "fetched_at": time.time(),
                        })
                return out
        except Exception:
            return []
