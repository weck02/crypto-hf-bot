from __future__ import annotations

import sqlite3
from models import MarketEvent


class MarketRecorder:
    def __init__(self, db_path: str = "market_snapshots.db") -> None:
        self.db_path = db_path
        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute(
                '''
                CREATE TABLE IF NOT EXISTS snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL,
                    market_id TEXT,
                    symbol TEXT,
                    timeframe TEXT,
                    strike_price REAL,
                    spot_price REAL,
                    oracle_price REAL,
                    yes_bid REAL,
                    yes_ask REAL,
                    no_bid REAL,
                    no_ask REAL,
                    seconds_to_expiry REAL,
                    total_duration_sec REAL,
                    volatility_sigma REAL,
                    vpin REAL,
                    book_entropy REAL,
                    spike_zscore REAL
                )
                '''
            )

    def record(self, e: MarketEvent) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO snapshots (ts, market_id, symbol, timeframe, strike_price, spot_price, oracle_price, yes_bid, yes_ask, no_bid, no_ask, seconds_to_expiry, total_duration_sec, volatility_sigma, vpin, book_entropy, spike_zscore) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    e.timestamp, e.market_id, e.symbol, e.timeframe, e.strike_price, e.spot_price,
                    e.oracle_price, e.yes_bid, e.yes_ask, e.no_bid, e.no_ask,
                    e.seconds_to_expiry, e.total_duration_sec, e.volatility_sigma,
                    e.vpin, e.book_entropy, e.spike_zscore,
                ),
            )
