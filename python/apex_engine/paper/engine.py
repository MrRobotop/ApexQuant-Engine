"""Simulated paper trading engine."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from apex_engine.backtest.config import (
    BacktestConfig,
    DataConfig,
    ExecutionConfig,
    PortfolioConfig,
    RiskConfig,
    RunConfig,
)
from apex_engine.backtest.engine import BacktestEngine
from apex_engine.backtest.results import BacktestResult
from apex_engine.paper.adapters import SyntheticStreamConfig, SyntheticStreamingDataAdapter
from apex_engine.risk.limits import dollars_to_micros
from apex_engine.strategies import Strategy


def load_paper_config(path: Path | str) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}


class PaperTradingEngine:
    """Run a deterministic simulated paper trading session."""

    def __init__(
        self,
        strategy: Strategy,
        config_path: Path,
        duration_seconds: int,
        run_id: str,
    ) -> None:
        if duration_seconds <= 0:
            raise ValueError("duration_seconds must be positive")
        self.strategy = strategy
        self.config_path = config_path
        self.duration_seconds = duration_seconds
        self.run_id = run_id

    def run(self, output_dir: Path) -> BacktestResult:
        raw_config = load_paper_config(self.config_path)
        paper_config = raw_config.get("paper", {})
        seed = int(paper_config.get("seed", 42))
        scenario = paper_config.get("data_scenario", "equity_daily")
        execution_path = Path(
            raw_config.get("execution", {}).get("config_path", "configs/execution.yaml")
        )
        risk_path = Path(raw_config.get("risk", {}).get("config_path", "configs/risk.yaml"))

        data_dir = output_dir / "data"
        adapter = SyntheticStreamingDataAdapter(
            SyntheticStreamConfig(
                scenario=scenario,
                seed=seed,
                duration_seconds=self.duration_seconds,
            )
        )
        prices_path = adapter.write_prices(data_dir)

        backtest_config = BacktestConfig(
            run=RunConfig(mode="paper", seed=seed, synthetic_data=True),
            data=DataConfig(scenario=scenario, input_path=prices_path),
            portfolio=PortfolioConfig(
                initial_cash=dollars_to_micros(1_000_000),
                base_currency="USD",
            ),
            execution=ExecutionConfig(config_path=execution_path),
            risk=RiskConfig(config_path=risk_path),
        )
        result = BacktestEngine(backtest_config, self.strategy, self.run_id).run(
            output_dir=output_dir,
            config_path=self.config_path,
        )
        self._mark_manifest(result.artifacts.manifest_path)
        return result

    def _mark_manifest(self, manifest_path: Path) -> None:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["mode"] = "paper"
        manifest["simulated"] = True
        manifest["duration_seconds"] = self.duration_seconds
        manifest["warning"] = "Simulated paper trading only; no real broker integration."
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
