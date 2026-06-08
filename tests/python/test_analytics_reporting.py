from pathlib import Path

import pandas as pd
import pytest
from apex_engine.analytics.execution import compute_execution_metrics
from apex_engine.analytics.performance import compute_equity_metrics, compute_turnover
from apex_engine.analytics.risk import compute_exposure_metrics
from apex_engine.backtest.runner import run_backtest
from apex_engine.cli import app
from apex_engine.data.generate import generate_synthetic_ohlcv
from apex_engine.data.schemas import DataScenario
from apex_engine.reporting.artifacts import resolve_run_dir
from apex_engine.reporting.markdown import build_report_markdown, write_markdown_report
from typer.testing import CliRunner


def test_compute_equity_metrics_known_example() -> None:
    pnl = pd.DataFrame(
        {
            "timestamp_ns": [1, 2, 3],
            "total_equity": [100_000_000, 110_000_000, 105_000_000],
        }
    )

    metrics = compute_equity_metrics(pnl)

    assert metrics["total_return"] == pytest.approx(0.05)
    assert metrics["maximum_drawdown"] == pytest.approx(-0.04545454545)
    assert metrics["hit_rate"] == pytest.approx(0.5)
    assert metrics["volatility"] is not None


def test_execution_and_turnover_metrics_known_example() -> None:
    orders = pd.DataFrame({"order_id": ["a", "b", "c"]})
    fills = pd.DataFrame(
        {
            "quantity": [10, 5],
            "price": [100_000_000, 200_000_000],
            "commission": [1_000, 2_000],
            "slippage": [3_000, 4_000],
        }
    )
    risk_events = pd.DataFrame({"reason_code": ["max_order_notional"]})
    pnl = pd.DataFrame({"timestamp_ns": [1, 2], "total_equity": [1_000_000_000, 1_000_000_000]})

    execution = compute_execution_metrics(orders, fills, risk_events)
    turnover = compute_turnover(orders, fills, pnl)

    assert execution["number_of_orders"] == 3
    assert execution["number_of_fills"] == 2
    assert execution["fill_rate"] == pytest.approx(2 / 3)
    assert execution["transaction_cost"] == 3_000
    assert execution["slippage"] == 7_000
    assert execution["risk_breaches"] == 1
    assert turnover == pytest.approx(2.0)


def test_exposure_metrics_known_example() -> None:
    positions = pd.DataFrame(
        {
            "timestamp_ns": [1, 1, 2],
            "market_value": [100_000_000, -50_000_000, 25_000_000],
        }
    )
    pnl = pd.DataFrame(
        {
            "timestamp_ns": [1, 2],
            "total_equity": [1_000_000_000, 1_000_000_000],
        }
    )

    metrics = compute_exposure_metrics(positions, pnl)

    assert metrics["gross_exposure"] == pytest.approx(0.15)
    assert metrics["net_exposure"] == pytest.approx(0.05)


def write_backtest_files(tmp_path: Path) -> Path:
    data_dir = tmp_path / "data"
    generate_synthetic_ohlcv(
        scenario=DataScenario.EQUITY_DAILY,
        seed=42,
        output=data_dir,
        periods=60,
    )
    risk_path = tmp_path / "risk.yaml"
    risk_path.write_text(
        """
risk:
  max_order_notional: 10000000
  max_position_notional: 10000000
  max_gross_exposure: 10.0
  max_net_exposure: 10.0
  max_leverage: 10.0
  max_daily_loss: 10000000
  max_drawdown: 10000000
  kill_switch_enabled: false
""",
        encoding="utf-8",
    )
    execution_path = tmp_path / "execution.yaml"
    execution_path.write_text(
        """
execution:
  fill_model: next_bar_open
  commission_model: bps
  commission_bps: 1
  slippage_model: fixed_bps
  slippage_bps: 2
  latency_ms: 0
""",
        encoding="utf-8",
    )
    config_path = tmp_path / "backtest.yaml"
    config_path.write_text(
        f"""
run:
  mode: backtest
  seed: 42
  synthetic_data: true
data:
  scenario: equity_daily
  input_path: {data_dir / "prices.csv"}
portfolio:
  initial_cash: 1000000.0
  base_currency: USD
execution:
  config_path: {execution_path}
risk:
  config_path: {risk_path}
""",
        encoding="utf-8",
    )
    return config_path


def test_markdown_report_generation_from_backtest_artifacts(tmp_path: Path) -> None:
    config_path = write_backtest_files(tmp_path)
    result = run_backtest("momentum", config_path, tmp_path / "runs" / "report_run")

    report = build_report_markdown("report_run", artifact_root=tmp_path / "runs")

    assert result.artifacts.manifest_path.exists()
    assert "# Apex Trading Engine Report: report_run" in report
    assert "## Performance Metrics" in report
    assert "## Execution Metrics" in report
    assert "Synthetic data: `True`" in report
    assert "Synthetic data results are platform demonstrations" in report


def test_write_markdown_report_and_latest_resolution(tmp_path: Path) -> None:
    config_path = write_backtest_files(tmp_path)
    run_backtest("momentum", config_path, tmp_path / "runs" / "latest_candidate")
    output = tmp_path / "reports" / "latest.md"

    written = write_markdown_report(
        run_id="latest",
        output=output,
        artifact_root=tmp_path / "runs",
    )

    assert written == output
    assert output.exists()
    assert resolve_run_dir("latest", artifact_root=tmp_path / "runs").name == "latest_candidate"


def test_report_cli_builds_markdown_for_existing_run(tmp_path: Path) -> None:
    config_path = write_backtest_files(tmp_path)
    run_dir = tmp_path / "runs" / "cli_report"
    run_backtest("momentum", config_path, run_dir)
    output = tmp_path / "report.md"

    result = CliRunner().invoke(
        app,
        [
            "report",
            "build",
            "--run-id",
            str(run_dir),
            "--output",
            str(output),
        ],
    )

    assert result.exit_code == 0
    assert "Report written" in result.output
    assert output.exists()

