from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

DEFAULT_POLYGON_RPCS = [
    "https://polygon-bor-rpc.publicnode.com",
    "https://polygon.llamarpc.com",
    "https://1rpc.io/matic",
    "https://polygon-rpc.com",
]


@dataclass
class BotConfig:
    mode: str = field(default_factory=lambda: os.getenv("BOT_MODE", "shadow"))
    initial_equity: float = field(default_factory=lambda: float(os.getenv("INITIAL_EQUITY", "1000.0")))
    kelly_fraction: float = field(default_factory=lambda: float(os.getenv("KELLY_FRACTION", "0.25")))
    max_correlated_exposure_pct: float = field(
        default_factory=lambda: float(os.getenv("MAX_CORRELATED_EXPOSURE_PCT", "0.35"))
    )
    min_spread: float = field(default_factory=lambda: float(os.getenv("MIN_SPREAD", "0.015")))
    convergence_min_oracle_diff_pct: float = field(
        default_factory=lambda: float(os.getenv("CONVERGENCE_MIN_ORACLE_DIFF_PCT", "0.0015"))
    )
    record_snapshots: bool = field(
        default_factory=lambda: os.getenv("RECORD_SNAPSHOTS", "true").lower() == "true"
    )
    snapshot_db: str = field(default_factory=lambda: os.getenv("SNAPSHOT_DB", "market_snapshots.db"))
    trades_db: str = field(default_factory=lambda: os.getenv("TRADES_DB", "shadow_trades.db"))
    enable_dashboard: bool = field(
        default_factory=lambda: os.getenv("ENABLE_DASHBOARD", "true").lower() == "true"
    )
    dashboard_host: str = field(default_factory=lambda: os.getenv("DASHBOARD_HOST", "0.0.0.0"))
    dashboard_port: int = field(default_factory=lambda: int(os.getenv("DASHBOARD_PORT", "8080")))
    polygon_rpc_urls: list[str] = field(default_factory=lambda: _parse_rpcs())
    symbols: tuple[str, ...] = ("BTC", "ETH", "SOL", "XRP")
    timeframes: tuple[str, ...] = ("5m", "15m", "1h", "4h")

    def load_tuned_params(self, path: str = "tuned_params.json") -> bool:
        p = Path(path)
        if not p.exists():
            return False
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            for key in ("kelly_fraction", "min_spread", "convergence_min_oracle_diff_pct"):
                if key in data:
                    setattr(self, key, float(data[key]))
            return True
        except Exception:
            return False


def _parse_rpcs() -> list[str]:
    raw = os.getenv("POLYGON_RPC_URLS", "").strip()
    if not raw:
        return list(DEFAULT_POLYGON_RPCS)
    urls = [u.strip() for u in raw.split(",") if u.strip()]
    return urls or list(DEFAULT_POLYGON_RPCS)
