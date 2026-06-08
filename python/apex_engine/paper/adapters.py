"""Synthetic streaming adapters for simulated paper trading."""

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from apex_engine.data.generate import generate_equity_daily_frame
from apex_engine.data.schemas import DataScenario


@dataclass(frozen=True)
class SyntheticStreamConfig:
    scenario: DataScenario = DataScenario.EQUITY_DAILY
    seed: int = 42
    duration_seconds: int = 60


class SyntheticStreamingDataAdapter:
    """Deterministic synthetic data adapter for paper mode."""

    def __init__(self, config: SyntheticStreamConfig) -> None:
        if config.duration_seconds <= 0:
            raise ValueError("duration_seconds must be positive")
        self.config = config

    def frame(self) -> pd.DataFrame:
        if self.config.scenario != DataScenario.EQUITY_DAILY:
            raise ValueError(f"unsupported paper data scenario: {self.config.scenario}")
        return generate_equity_daily_frame(
            seed=self.config.seed,
            periods=max(2, self.config.duration_seconds),
        )

    def write_prices(self, output_dir: Path) -> Path:
        output_dir.mkdir(parents=True, exist_ok=True)
        path = output_dir / "prices.csv"
        self.frame().to_csv(path, index=False)
        return path

