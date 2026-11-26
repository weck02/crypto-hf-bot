from __future__ import annotations

from models import Signal


class ClobExecutor:
    def __init__(self, api_key: str = "", api_secret: str = "", passphrase: str = "") -> None:
        self.api_key = api_key
        self.api_secret = api_secret
        self.passphrase = passphrase

    async def place_order(self, signal: Signal, size_usd: float) -> dict:
        if not self.api_key:
            raise RuntimeError("Live CLOB credentials not configured. Run in shadow mode or set .env keys.")
        return {
            "status": "submitted",
            "strategy": signal.strategy,
            "side": signal.side,
            "price": signal.price,
            "size_usd": size_usd,
            "order_type": signal.order_type,
        }
