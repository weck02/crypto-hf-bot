from __future__ import annotations

import argparse
import json
import random
from config import BotConfig
from research.backtester import run_backtest


def optimize(db_path: str, trials: int = 25, out_path: str = "tuned_params.json") -> dict:
    best_score = -1e9
    best_params: dict = {}
    for _ in range(trials):
        cfg = BotConfig()
        cfg.kelly_fraction = round(random.uniform(0.10, 0.35), 3)
        cfg.min_spread = round(random.uniform(0.010, 0.030), 4)
        cfg.convergence_min_oracle_diff_pct = round(random.uniform(0.0008, 0.0030), 5)
        res = run_backtest(db_path, cfg)
        score = res["sharpe"] - 0.1 * res["max_drawdown"]
        if score > best_score:
            best_score = score
            best_params = {
                "kelly_fraction": cfg.kelly_fraction,
                "min_spread": cfg.min_spread,
                "convergence_min_oracle_diff_pct": cfg.convergence_min_oracle_diff_pct,
                "metrics": res,
            }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(best_params, f, indent=2)
    return best_params


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="market_snapshots.db")
    parser.add_argument("--trials", type=int, default=25)
    args = parser.parse_args()
    print(optimize(args.db, args.trials))
