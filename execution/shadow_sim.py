from __future__ import annotations

import random
import sqlite3
import time
import uuid
from models import MarketEvent, Signal, TradeRecord
from strategies.directional_sigma import polymarket_taker_fee


class ShadowSimulator:
    def __init__(self, db_path: str = "shadow_trades.db") -> None:
        self.db_path = db_path
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute(
                '''
                CREATE TABLE IF NOT EXISTS trades (
                    trade_id TEXT PRIMARY KEY,
                    ts REAL,
                    strategy TEXT,
                    market_id TEXT,
                    symbol TEXT,
                    timeframe TEXT,
                    side TEXT,
                    order_type TEXT,
                    entry_price REAL,
                    size_usd REAL,
                    fee_usd REAL,
                    pnl_usd REAL,
                    status TEXT
                )
                '''
            )

    def execute(self, signal: Signal, event: MarketEvent, size_usd: float) -> TradeRecord | None:
        if size_usd <= 0:
            return None
        fill_prob = 0.92 if signal.order_type == "taker" else (0.68 if event.phase == "closing" else 0.55)
        if random.random() > fill_prob:
            return None
        shares = size_usd / max(0.05, signal.price)
        fee = shares * polymarket_taker_fee(signal.price) if signal.order_type == "taker" else 0.0
        win_prob = min(0.95, max(0.15, signal.confidence))
        won = random.random() < win_prob
        pnl = (shares * (1.0 - signal.price) - fee) if won else (-size_usd - fee)
        rec = TradeRecord(
            trade_id=uuid.uuid4().hex[:12],
            strategy=signal.strategy,
            market_id=signal.market_id,
            symbol=signal.symbol,
            timeframe=signal.timeframe,
            side=signal.side,
            order_type=signal.order_type,
            entry_price=signal.price,
            size_usd=size_usd,
            fee_usd=round(fee, 4),
            pnl_usd=round(pnl, 2),
            status="CLOSED",
            timestamp=time.time(),
        )
        self._save(rec)
        return rec

    def _save(self, rec: TradeRecord) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO trades VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    rec.trade_id, rec.timestamp, rec.strategy, rec.market_id, rec.symbol,
                    rec.timeframe, rec.side, rec.order_type, rec.entry_price,
                    rec.size_usd, rec.fee_usd, rec.pnl_usd, rec.status,
                ),
            )
