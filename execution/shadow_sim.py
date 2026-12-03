from __future__ import annotations

import sqlite3
import time
import uuid
from models import MarketEvent, Signal, TradeRecord
from strategies.directional_sigma import polymarket_taker_fee


class ShadowSimulator:
    def __init__(self, db_path: str = "shadow_trades.db") -> None:
        self.db_path = db_path
        self.open_positions: dict[tuple[str, str], TradeRecord] = {}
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

    def open_position(self, signal: Signal, event: MarketEvent, size_usd: float) -> TradeRecord | None:
        if size_usd <= 0:
            return None
        key = (signal.strategy, signal.market_id)
        if key in self.open_positions:
            return None
        shares = size_usd / max(0.05, signal.price)
        fee = shares * polymarket_taker_fee(signal.price) if signal.order_type == "taker" else 0.0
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
            pnl_usd=0.0,
            status="OPEN",
            timestamp=time.time(),
        )
        self.open_positions[key] = rec
        self._save(rec)
        return rec

    def settle_market(self, market_id: str, oracle_price: float, strike_price: float) -> list[TradeRecord]:
        settled: list[TradeRecord] = []
        yes_won = oracle_price >= strike_price
        to_close = [k for k in self.open_positions if k[1] == market_id]
        for key in to_close:
            rec = self.open_positions.pop(key)
            shares = rec.size_usd / max(0.05, rec.entry_price)
            won = (rec.side == "YES" and yes_won) or (rec.side == "NO" and not yes_won)
            pnl = (shares * (1.0 - rec.entry_price) - rec.fee_usd) if won else (-rec.size_usd - rec.fee_usd)
            rec.pnl_usd = round(pnl, 2)
            rec.status = "CLOSED"
            self._update(rec)
            settled.append(rec)
        return settled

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

    def _update(self, rec: TradeRecord) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "UPDATE trades SET pnl_usd = ?, status = ? WHERE trade_id = ?",
                (rec.pnl_usd, rec.status, rec.trade_id),
            )
