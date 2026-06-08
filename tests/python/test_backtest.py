import json
from pathlib import Path

import pandas as pd
import pytest
from apex_engine.backtest.config import load_backtest_config
from apex_engine.backtest.engine import BacktestEngine
from apex_engine.backtest.runner import build_strategy, run_backtest
from apex_engine.cli import app
from apex_engine.data.generate import generate_synthetic_ohlcv
from apex_engine.data.schemas import DataScenario
from apex_engine.strategies import MomentumStrategy
from typer.testing import CliRunner


def write_backtest_files(tmp_path: Path, periods: int = 80) -> Path:
    data_dir = tmp_path / "data"
    generate_synthetic_ohlcv(
        scenario=DataScenario.EQUITY_DAILY,
        seed=42,
        output=data_dir,
        periods=periods,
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


def test_event_driven_backtest_writes_required_artifacts(tmp_path: Path) -> None:
    config_path = write_backtest_files(tmp_path)
    config = load_backtest_config(config_path)
    output = tmp_path / "run"
    engine = BacktestEngine(
        config=config,
        strategy=MomentumStrategy(lookback=3, threshold_bps=0),
        run_id="test_run",
    )

    result = engine.run(output_dir=output, config_path=config_path)

    assert result.orders > 0
    assert result.fills > 0
    assert result.final_equity > 0

    artifacts = result.artifacts
    for path in [
        artifacts.manifest_path,
        artifacts.event_log_path,
        artifacts.orders_path,
        artifacts.fills_path,
        artifacts.positions_path,
        artifacts.pnl_path,
        artifacts.risk_events_path,
        artifacts.config_path,
    ]:
        assert path.exists(), path

    orders = pd.read_parquet(artifacts.orders_path)
    fills = pd.read_parquet(artifacts.fills_path)
    pnl = pd.read_parquet(artifacts.pnl_path)
    positions = pd.read_parquet(artifacts.positions_path)
    manifest = json.loads(artifacts.manifest_path.read_text(encoding="utf-8"))
    event_log_text = artifacts.event_log_path.read_text(encoding="utf-8")

    assert not orders.empty
    assert not fills.empty
    assert not pnl.empty
    assert not positions.empty
    assert manifest["status"] == "completed"
    assert manifest["strategy"] == "momentum"
    assert manifest["synthetic_data"] is True
    assert "next_bar_open" == manifest["execution_assumptions"]["fill_model"]
    assert '"kind": "market_data"' in event_log_text
    assert '"kind": "risk_check"' in event_log_text
    assert '"kind": "fill"' in event_log_text


def test_backtest_is_deterministic_for_fixed_inputs(tmp_path: Path) -> None:
    config_path = write_backtest_files(tmp_path)
    first = run_backtest("momentum", config_path, tmp_path / "run_a")
    second = run_backtest("momentum", config_path, tmp_path / "run_b")

    first_orders = pd.read_parquet(first.artifacts.orders_path)
    second_orders = pd.read_parquet(second.artifacts.orders_path)
    first_fills = pd.read_parquet(first.artifacts.fills_path)
    second_fills = pd.read_parquet(second.artifacts.fills_path)

    assert first.final_equity == second.final_equity
    assert first.orders == second.orders
    assert first.fills == second.fills
    pd.testing.assert_frame_equal(
        first_orders.drop(columns=["order_id"]),
        second_orders.drop(columns=["order_id"]),
    )
    pd.testing.assert_frame_equal(
        first_fills.drop(columns=["fill_id", "order_id"]),
        second_fills.drop(columns=["fill_id", "order_id"]),
    )


def test_backtest_cli_runs_and_prints_manifest(tmp_path: Path) -> None:
    config_path = write_backtest_files(tmp_path)
    output = tmp_path / "cli_run"

    result = CliRunner().invoke(
        app,
        [
            "backtest",
            "run",
            "--strategy",
            "momentum",
            "--config",
            str(config_path),
            "--output",
            str(output),
        ],
    )

    assert result.exit_code == 0
    assert "Backtest completed" in result.output
    assert (output / "manifest.json").exists()


def test_unknown_strategy_fails_clearly() -> None:
    with pytest.raises(ValueError, match="unknown strategy"):
        build_strategy("does_not_exist")

