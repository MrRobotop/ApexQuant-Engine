"""Backtest orchestration helpers."""

from pathlib import Path

from apex_engine.backtest.config import load_backtest_config
from apex_engine.backtest.engine import BacktestEngine
from apex_engine.backtest.results import BacktestResult
from apex_engine.strategies import (
    ChronologicalMeanReturnBaseline,
    MeanReversionStrategy,
    MomentumStrategy,
    PairsStrategy,
    Strategy,
)


def build_strategy(name: str) -> Strategy:
    """Build a strategy by registry name."""
    normalized = name.strip().lower()
    if normalized == "mean_reversion":
        return MeanReversionStrategy(window=20, entry_z=1.0, exit_z=0.25)
    if normalized == "momentum":
        return MomentumStrategy(lookback=20, threshold_bps=50)
    if normalized == "pairs":
        return PairsStrategy(symbol_a="APX", symbol_b="BPS", window=20, entry_z=1.0, exit_z=0.25)
    if normalized == "ml_baseline":
        return ChronologicalMeanReturnBaseline(min_history=20, threshold_bps=25)
    raise ValueError(f"unknown strategy: {name}")


def run_backtest(
    strategy_name: str,
    config_path: Path | str,
    output: Path | str,
    run_id: str | None = None,
) -> BacktestResult:
    """Load config, build strategy, and run a deterministic backtest."""
    config_path = Path(config_path)
    output = Path(output)
    strategy = build_strategy(strategy_name)
    resolved_run_id = run_id or output.name or f"backtest_{strategy.metadata.name}"
    engine = BacktestEngine(
        config=load_backtest_config(config_path),
        strategy=strategy,
        run_id=resolved_run_id,
    )
    return engine.run(output_dir=output, config_path=config_path)

