import json
from pathlib import Path

import pandas as pd
from apex_engine.cli import app
from apex_engine.paper import (
    PaperClock,
    PaperTradingEngine,
    SyntheticStreamConfig,
    SyntheticStreamingDataAdapter,
)
from apex_engine.strategies import MomentumStrategy
from typer.testing import CliRunner


def write_paper_config(tmp_path: Path) -> Path:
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
    paper_path = tmp_path / "paper.yaml"
    paper_path.write_text(
        f"""
paper:
  mode: simulated
  seed: 42
  duration_seconds: 30
  data_scenario: equity_daily
execution:
  config_path: {execution_path}
risk:
  config_path: {risk_path}
""",
        encoding="utf-8",
    )
    return paper_path


def test_paper_clock_ticks_deterministically() -> None:
    clock = PaperClock(start_ns=100, step_seconds=2)

    assert clock.now_ns() == 100
    assert clock.tick() == 2_000_000_100
    assert clock.tick() == 4_000_000_100


def test_synthetic_stream_adapter_is_deterministic() -> None:
    adapter = SyntheticStreamingDataAdapter(
        SyntheticStreamConfig(seed=42, duration_seconds=5)
    )

    first = adapter.frame()
    second = adapter.frame()

    pd.testing.assert_frame_equal(first, second)
    assert len(first) == 15
    assert first["synthetic"].all()


def test_paper_engine_writes_simulated_artifacts(tmp_path: Path) -> None:
    config_path = write_paper_config(tmp_path)
    output = tmp_path / "paper_run"
    engine = PaperTradingEngine(
        strategy=MomentumStrategy(lookback=3, threshold_bps=0),
        config_path=config_path,
        duration_seconds=30,
        run_id="paper_run",
    )

    result = engine.run(output)
    manifest = json.loads(result.artifacts.manifest_path.read_text(encoding="utf-8"))

    assert result.artifacts.event_log_path.exists()
    assert result.artifacts.orders_path.exists()
    assert result.artifacts.pnl_path.exists()
    assert (output / "data" / "prices.csv").exists()
    assert manifest["mode"] == "paper"
    assert manifest["simulated"] is True
    assert manifest["duration_seconds"] == 30
    assert "No real broker" in manifest["warning"] or "no real broker" in manifest["warning"]


def test_paper_cli_runs_short_deterministic_session(tmp_path: Path) -> None:
    config_path = write_paper_config(tmp_path)
    output = tmp_path / "cli_paper"

    result = CliRunner().invoke(
        app,
        [
            "paper",
            "run",
            "--strategy",
            "momentum",
            "--config",
            str(config_path),
            "--duration",
            "30",
            "--output",
            str(output),
        ],
    )

    assert result.exit_code == 0
    assert "Simulated paper trading completed" in result.output
    assert "No broker orders were submitted" in result.output
    assert (output / "manifest.json").exists()

