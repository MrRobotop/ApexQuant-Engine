"""Dashboard data loading and summary helpers."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from apex_engine.analytics.execution import compute_execution_metrics
from apex_engine.analytics.performance import compute_equity_metrics, compute_turnover
from apex_engine.analytics.risk import compute_exposure_metrics, count_risk_breaches
from apex_engine.reporting.artifacts import load_artifact_tables, load_manifest, resolve_run_dir

ARTIFACT_TABLES = ("orders", "fills", "positions", "pnl", "risk_events")


@dataclass(frozen=True)
class DashboardRun:
    """Loaded dashboard artifact bundle for a single run."""

    run_dir: Path
    manifest: dict[str, Any]
    tables: dict[str, pd.DataFrame]
    event_log: pd.DataFrame

    @property
    def run_id(self) -> str:
        return str(self.manifest.get("run_id", self.run_dir.name))

    @property
    def strategy(self) -> str | None:
        strategy = self.manifest.get("strategy")
        return str(strategy) if strategy is not None else None

    @property
    def synthetic_data(self) -> bool:
        return bool(self.manifest.get("synthetic_data", False))


@dataclass(frozen=True)
class DashboardRunSummary:
    """Run list entry with manifest-backed fields."""

    run_id: str
    status: str
    artifact_path: str
    created_at_utc: str
    strategy: str | None
    synthetic_data: bool
    orders: int | None
    fills: int | None
    risk_breaches: int | None
    final_equity: int | None


def list_runs(artifact_root: Path = Path("artifacts/runs")) -> list[DashboardRunSummary]:
    """Return manifest-backed run summaries for the dashboard runs page."""
    if not artifact_root.exists():
        return []

    runs: list[DashboardRunSummary] = []
    for run_dir in sorted(
        path
        for path in artifact_root.iterdir()
        if path.is_dir() and (path / "manifest.json").exists()
    ):
        manifest = load_manifest(run_dir)
        runs.append(
            DashboardRunSummary(
                run_id=str(manifest.get("run_id", run_dir.name)),
                status=str(manifest.get("status", "unknown")),
                artifact_path=str(Path("artifacts") / "runs" / run_dir.name),
                created_at_utc=datetime.fromtimestamp(
                    run_dir.stat().st_mtime, tz=UTC
                ).isoformat(),
                strategy=str(manifest.get("strategy"))
                if manifest.get("strategy") is not None
                else None,
                synthetic_data=bool(manifest.get("synthetic_data", False)),
                orders=_coerce_int(manifest.get("orders")),
                fills=_coerce_int(manifest.get("fills")),
                risk_breaches=_coerce_int(manifest.get("risk_breaches")),
                final_equity=_coerce_int(manifest.get("final_equity")),
            )
        )
    return runs


def load_run_bundle(run_id: str, artifact_root: Path = Path("artifacts/runs")) -> DashboardRun:
    """Load manifest, artifact tables, and event log for a run."""
    run_dir = resolve_run_dir(run_id, artifact_root=artifact_root)
    manifest = load_manifest(run_dir)
    tables = load_artifact_tables(run_dir)
    event_log = load_event_log(run_dir)
    return DashboardRun(run_dir=run_dir, manifest=manifest, tables=tables, event_log=event_log)


def load_event_log(run_dir: Path) -> pd.DataFrame:
    """Load the JSONL event log if it exists."""
    path = run_dir / "event_log.jsonl"
    if not path.exists():
        return pd.DataFrame()

    records: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        event = record.get("event", {})
        flat_record = {
            "schema_version": record.get("schema_version"),
            "sequence": record.get("sequence"),
            "event_id": record.get("event_id"),
            "run_id": record.get("run_id"),
            "timestamp_ns": record.get("timestamp_ns"),
            "kind": record.get("kind"),
        }
        flat_record.update({f"event_{key}": value for key, value in event.items()})
        records.append(flat_record)
    return pd.DataFrame(records)


def compute_dashboard_summary(run: DashboardRun) -> dict[str, float | int | None]:
    """Compute display metrics from loaded artifact tables only."""
    tables = run.tables
    pnl = tables.get("pnl", pd.DataFrame())
    orders = tables.get("orders", pd.DataFrame())
    fills = tables.get("fills", pd.DataFrame())
    positions = tables.get("positions", pd.DataFrame())
    risk_events = tables.get("risk_events", pd.DataFrame())

    summary = {
        **compute_equity_metrics(pnl),
        **compute_execution_metrics(orders, fills, risk_events),
        **compute_exposure_metrics(positions, pnl),
        "turnover": compute_turnover(orders, fills, pnl),
        "risk_breaches": count_risk_breaches(risk_events),
        "final_equity": _coerce_int(run.manifest.get("final_equity")),
        "initial_equity": _coerce_int(_first_value(pnl, "total_equity")),
        "latest_equity": _coerce_int(_last_value(pnl, "total_equity")),
    }
    return summary


def build_drawdown_frame(pnl: pd.DataFrame) -> pd.DataFrame:
    """Build a drawdown series from the loaded PnL artifact."""
    if pnl.empty or "timestamp_ns" not in pnl.columns or "total_equity" not in pnl.columns:
        return pd.DataFrame(columns=["timestamp_ns", "equity", "peak", "drawdown"])

    ordered = pnl.sort_values("timestamp_ns").copy()
    ordered["equity"] = ordered["total_equity"].astype(float)
    ordered["peak"] = ordered["equity"].cummax()
    ordered["drawdown"] = ordered["equity"] / ordered["peak"] - 1.0
    return ordered[["timestamp_ns", "equity", "peak", "drawdown"]]


def run_table_frame(runs: list[DashboardRunSummary]) -> pd.DataFrame:
    """Convert run summaries to a DataFrame for display."""
    if not runs:
        return pd.DataFrame(
            columns=[
                "run_id",
                "status",
                "artifact_path",
                "created_at_utc",
                "strategy",
                "synthetic_data",
                "orders",
                "fills",
                "risk_breaches",
                "final_equity",
            ]
        )
    return pd.DataFrame([summary.__dict__ for summary in runs])


def _first_value(frame: pd.DataFrame, column: str) -> int | float | None:
    if frame.empty or column not in frame.columns:
        return None
    return frame.sort_values("timestamp_ns")[column].iloc[0]


def _last_value(frame: pd.DataFrame, column: str) -> int | float | None:
    if frame.empty or column not in frame.columns:
        return None
    return frame.sort_values("timestamp_ns")[column].iloc[-1]


def _coerce_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
