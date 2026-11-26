from __future__ import annotations

import argparse
from pathlib import Path
import sqlite3
from aiohttp import web
from config import BotConfig

INDEX_HTML = (Path(__file__).parent / "index.html").read_text(encoding="utf-8")


class DashboardServer:
    def __init__(self, config: BotConfig, risk=None, strategies=None, oracle_feed=None) -> None:
        self.config = config
        self.risk = risk
        self.strategies = strategies or []
        self.oracle_feed = oracle_feed
        self._runner: web.AppRunner | None = None

    def _query_db_stats(self) -> dict:
        trades = []
        total_pnl = 0.0
        wins = 0
        total_trades = 0
        equity_curve = [self.config.initial_equity]

        if Path(self.config.trades_db).exists():
            with sqlite3.connect(self.config.trades_db) as conn:
                conn.row_factory = sqlite3.Row
                all_rows = conn.execute("SELECT pnl_usd FROM trades ORDER BY ts ASC").fetchall()
                running = self.config.initial_equity
                for r in all_rows:
                    p = float(r["pnl_usd"])
                    total_pnl += p
                    running += p
                    equity_curve.append(round(running, 2))
                    if p > 0:
                        wins += 1
                total_trades = len(all_rows)
                recent = conn.execute(
                    "SELECT ts, strategy, symbol, timeframe, side, order_type, entry_price, size_usd, pnl_usd FROM trades ORDER BY ts DESC LIMIT 20"
                ).fetchall()
                trades = [dict(r) for r in recent]

        snapshots_count = 0
        if Path(self.config.snapshot_db).exists():
            with sqlite3.connect(self.config.snapshot_db) as conn:
                row = conn.execute("SELECT COUNT(*) FROM snapshots").fetchone()
                snapshots_count = int(row[0]) if row else 0

        equity = self.risk.equity if self.risk else (self.config.initial_equity + total_pnl)
        return {
            "mode": self.config.mode,
            "paused": bool(self.risk.paused) if self.risk else False,
            "equity": round(equity, 2),
            "total_pnl": round(total_pnl, 2),
            "win_rate": round((wins / total_trades) * 100.0, 1) if total_trades else 0.0,
            "total_trades": total_trades,
            "snapshots_count": snapshots_count,
            "equity_curve": equity_curve[-80:],
            "recent_trades": trades,
            "strategies": [
                {"name": s.name, "layer": getattr(s, "layer", "Layer 2"), "enabled": bool(s.enabled)}
                for s in self.strategies
            ],
            "rpc_health": self.oracle_feed.pool.health_snapshot() if self.oracle_feed else [
                {"url": u, "status": "healthy", "cooldown_sec": 0.0, "latency_ms": 0.0, "errors": 0}
                for u in self.config.polygon_rpc_urls
            ],
        }

    def build_app(self) -> web.Application:
        app = web.Application()
        app.router.add_get("/", self._handle_index)
        app.router.add_get("/api/state", self._handle_state)
        app.router.add_post("/api/control/toggle_pause", self._handle_toggle_pause)
        app.router.add_post("/api/control/kill_switch", self._handle_kill_switch)
        app.router.add_post("/api/control/strategy/{name}", self._handle_toggle_strategy)
        return app

    async def _handle_index(self, request: web.Request) -> web.Response:
        return web.Response(text=INDEX_HTML, content_type="text/html")

    async def _handle_state(self, request: web.Request) -> web.Response:
        return web.json_response(self._query_db_stats())

    async def _handle_toggle_pause(self, request: web.Request) -> web.Response:
        if self.risk:
            self.risk.paused = not self.risk.paused
        return web.json_response({"paused": bool(self.risk.paused) if self.risk else False})

    async def _handle_kill_switch(self, request: web.Request) -> web.Response:
        if self.risk:
            self.risk.paused = True
        return web.json_response({"paused": True, "message": "Kill-switch activated"})

    async def _handle_toggle_strategy(self, request: web.Request) -> web.Response:
        name = request.match_info["name"]
        for s in self.strategies:
            if s.name == name:
                s.enabled = not s.enabled
                return web.json_response({"name": name, "enabled": s.enabled})
        return web.json_response({"error": "not_found"}, status=404)

    async def start(self) -> None:
        app = self.build_app()
        self._runner = web.AppRunner(app)
        await self._runner.setup()
        site = web.TCPSite(self._runner, self.config.dashboard_host, self.config.dashboard_port)
        await site.start()

    async def stop(self) -> None:
        if self._runner:
            await self._runner.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    cfg = BotConfig()
    cfg.dashboard_host = args.host
    cfg.dashboard_port = args.port
    srv = DashboardServer(cfg)
    web.run_app(srv.build_app(), host=args.host, port=args.port)
