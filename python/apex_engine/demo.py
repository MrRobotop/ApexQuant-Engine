"""Deterministic end-to-end demo orchestration."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from apex_engine.analytics.execution import compute_execution_metrics
from apex_engine.analytics.performance import compute_equity_metrics, compute_turnover
from apex_engine.analytics.risk import compute_exposure_metrics, count_risk_breaches
from apex_engine.backtest.runner import run_backtest
from apex_engine.data.generate import generate_synthetic_ohlcv
from apex_engine.data.schemas import DataScenario
from apex_engine.integrations.rust_core import is_available as rust_bindings_available
from apex_engine.integrations.rust_core import load_event_envelopes
from apex_engine.reporting.artifacts import load_artifact_tables, load_manifest
from apex_engine.reporting.markdown import format_metric, write_markdown_report


@dataclass(frozen=True)
class DemoStrategyRun:
    """Artifacts produced by a single demo strategy run."""

    strategy: str
    run_dir: Path
    report_path: Path
    final_equity: int | None
    total_return: float | None
    maximum_drawdown: float | None
    number_of_orders: int | None
    number_of_fills: int | None
    risk_breaches: int | None


@dataclass(frozen=True)
class DemoResult:
    """Summary of the end-to-end deterministic demo."""

    artifact_root: Path
    data_dir: Path
    config_dir: Path
    comparison_report_path: Path
    strategy_runs: tuple[DemoStrategyRun, ...]
    rust_event_envelopes_loaded: int | None = None


def run_demo(
    artifact_root: Path = Path("artifacts/runs/demo"),
    seed: int = 42,
    periods: int = 120,
) -> DemoResult:
    """Run the deterministic GitHub demo from synthetic data to report generation."""
    artifact_root = Path(artifact_root)
    _reset_directory(artifact_root)

    data_dir = artifact_root / "data"
    config_dir = artifact_root / "configs"
    comparison_dir = artifact_root / "comparison"
    data_dir.mkdir(parents=True, exist_ok=True)
    config_dir.mkdir(parents=True, exist_ok=True)
    comparison_dir.mkdir(parents=True, exist_ok=True)

    generate_synthetic_ohlcv(
        scenario=DataScenario.EQUITY_DAILY,
        seed=seed,
        output=data_dir,
        periods=periods,
    )

    _write_yaml(
        config_dir / "execution.yaml",
        {
            "execution": {
                "fill_model": "next_bar_open",
                "commission_model": "bps",
                "commission_bps": 1.0,
                "slippage_model": "fixed_bps",
                "slippage_bps": 2.0,
                "latency_ms": 0,
            }
        },
    )
    _write_yaml(
        config_dir / "risk.yaml",
        {
            "risk": {
                "max_order_notional": 100_000.0,
                "max_position_notional": 250_000.0,
                "max_gross_exposure": 1.5,
                "max_net_exposure": 1.0,
                "max_leverage": 1.5,
                "kill_switch_enabled": False,
            }
        },
    )
    _write_yaml(
        config_dir / "backtest.yaml",
        {
            "run": {"mode": "backtest", "seed": seed, "synthetic_data": True},
            "data": {
                "scenario": DataScenario.EQUITY_DAILY.value,
                "input_path": "../data/prices.csv",
            },
            "portfolio": {
                "initial_cash": 1_000_000.0,
                "base_currency": "USD",
            },
            "execution": {"config_path": "execution.yaml"},
            "risk": {"config_path": "risk.yaml"},
        },
    )

    strategy_runs = [
        _run_strategy_demo(
            strategy_name="mean_reversion",
            config_path=config_dir / "backtest.yaml",
            output_dir=artifact_root / "mean_reversion",
        ),
        _run_strategy_demo(
            strategy_name="momentum",
            config_path=config_dir / "backtest.yaml",
            output_dir=artifact_root / "momentum",
        ),
    ]

    rust_event_envelopes_loaded = None
    if rust_bindings_available():
        event_log_path = strategy_runs[0].run_dir / "event_log.jsonl"
        rust_event_envelopes_loaded = len(load_event_envelopes(event_log_path))

    comparison_report_path = comparison_dir / "demo_comparison.md"
    comparison_report_path.write_text(
        _build_comparison_report(
            strategy_runs,
            data_dir=data_dir,
            config_dir=config_dir,
            rust_event_envelopes_loaded=rust_event_envelopes_loaded,
        ),
        encoding="utf-8",
    )

    return DemoResult(
        artifact_root=artifact_root,
        data_dir=data_dir,
        config_dir=config_dir,
        comparison_report_path=comparison_report_path,
        strategy_runs=tuple(strategy_runs),
        rust_event_envelopes_loaded=rust_event_envelopes_loaded,
    )


def _run_strategy_demo(strategy_name: str, config_path: Path, output_dir: Path) -> DemoStrategyRun:
    _result = run_backtest(strategy_name=strategy_name, config_path=config_path, output=output_dir)
    report_path = output_dir / "report.md"
    write_markdown_report(run_id=output_dir, output=report_path)

    manifest = load_manifest(output_dir)
    tables = load_artifact_tables(output_dir)
    metrics = _collect_metrics(manifest, tables)
    return DemoStrategyRun(
        strategy=strategy_name,
        run_dir=output_dir,
        report_path=report_path,
        final_equity=_coerce_int(metrics.get("final_equity")),
        total_return=_coerce_float(metrics.get("total_return")),
        maximum_drawdown=_coerce_float(metrics.get("maximum_drawdown")),
        number_of_orders=_coerce_int(metrics.get("number_of_orders")),
        number_of_fills=_coerce_int(metrics.get("number_of_fills")),
        risk_breaches=_coerce_int(metrics.get("risk_breaches")),
    )


def _build_comparison_report(
    strategy_runs: list[DemoStrategyRun],
    data_dir: Path,
    config_dir: Path,
    rust_event_envelopes_loaded: int | None,
) -> str:
    rust_loader_status = (
        str(rust_event_envelopes_loaded)
        if rust_event_envelopes_loaded is not None
        else "not available"
    )
    strategy_table_header = (
        "| Strategy | Run ID | Final equity | Total return | Max drawdown | "
        "Orders | Fills | Risk breaches | Fill rate |"
    )
    lines = [
        "# Apex Trading Engine Demo Comparison",
        "",
        (
            "This report compares two deterministic synthetic backtests run under "
            "the same data, risk, and execution assumptions."
        ),
        "",
        "## Demo Inputs",
        "",
        f"- Synthetic data directory: `{data_dir}`",
        f"- Backtest config: `{config_dir / 'backtest.yaml'}`",
        f"- Execution config: `{config_dir / 'execution.yaml'}`",
        f"- Risk config: `{config_dir / 'risk.yaml'}`",
        "",
        "## Strategy Comparison",
        "",
        strategy_table_header,
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]

    for run in strategy_runs:
        tables = load_artifact_tables(run.run_dir)
        execution = compute_execution_metrics(
            tables["orders"],
            tables["fills"],
            tables["risk_events"],
        )
        equity = compute_equity_metrics(tables["pnl"])
        row = [
            run.strategy,
            run.run_dir.name,
            format_metric(run.final_equity, "money"),
            format_metric(equity["total_return"], "percent"),
            format_metric(equity["maximum_drawdown"], "percent"),
            format_metric(execution["number_of_orders"]),
            format_metric(execution["number_of_fills"]),
            format_metric(execution["risk_breaches"]),
            format_metric(execution["fill_rate"], "percent"),
        ]
        lines.append("| " + " | ".join(row) + " |")

    lines.extend(
        [
            "",
            "## Additional Notes",
            "",
            f"- Rust event envelopes loaded for validation: `{rust_loader_status}`",
            "- Transaction costs and slippage are embedded in the execution artifacts.",
            "- Synthetic demo results are for reproducible platform demonstration only.",
            "- No live broker integration is used.",
            "",
            "## Per-Strategy Reports",
            "",
        ]
    )

    for run in strategy_runs:
        lines.append(f"- `{run.strategy}`: `{run.report_path}`")

    lines.extend(
        [
            "",
            "## Limitations",
            "",
            "- This comparison uses deterministic synthetic OHLCV data.",
            "- Results are not evidence of live market performance.",
            "- The demo does not connect to brokers or paid market data.",
            "",
        ]
    )
    return "\n".join(lines)


def _collect_metrics(
    manifest: dict[str, Any],
    tables: dict[str, pd.DataFrame],
) -> dict[str, float | int | None]:
    pnl = tables.get("pnl", pd.DataFrame())
    orders = tables.get("orders", pd.DataFrame())
    fills = tables.get("fills", pd.DataFrame())
    positions = tables.get("positions", pd.DataFrame())
    risk_events = tables.get("risk_events", pd.DataFrame())

    metrics = {
        **compute_equity_metrics(pnl),
        **compute_execution_metrics(orders, fills, risk_events),
        **compute_exposure_metrics(positions, pnl),
        "turnover": compute_turnover(orders, fills, pnl),
        "risk_breaches": count_risk_breaches(risk_events),
        "final_equity": manifest.get("final_equity"),
    }
    return metrics


def _write_yaml(path: Path, data: dict[str, Any]) -> None:
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def _reset_directory(path: Path) -> None:
    if not path.exists():
        return
    for child in path.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


def _coerce_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _coerce_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
