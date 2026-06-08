"""Backtest result objects."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class BacktestArtifacts:
    output_dir: Path
    manifest_path: Path
    event_log_path: Path
    orders_path: Path
    fills_path: Path
    positions_path: Path
    pnl_path: Path
    risk_events_path: Path
    config_path: Path


@dataclass(frozen=True)
class BacktestResult:
    run_id: str
    artifacts: BacktestArtifacts
    orders: int
    fills: int
    risk_breaches: int
    final_equity: int

