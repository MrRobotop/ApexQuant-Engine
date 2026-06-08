"""Backtest configuration loading."""

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict

from apex_engine.risk.limits import dollars_to_micros


class RunConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: str = "backtest"
    seed: int = 42
    synthetic_data: bool = True


class DataConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    scenario: str = "equity_daily"
    input_path: Path = Path("data/synthetic/prices.csv")


class PortfolioConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    initial_cash: int = 1_000_000_000_000
    base_currency: str = "USD"


class ExecutionConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    config_path: Path = Path("configs/execution.yaml")


class RiskConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    config_path: Path = Path("configs/risk.yaml")


class BacktestConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    run: RunConfig = RunConfig()
    data: DataConfig = DataConfig()
    portfolio: PortfolioConfig = PortfolioConfig()
    execution: ExecutionConfig = ExecutionConfig()
    risk: RiskConfig = RiskConfig()


def _project_root_from(path: Path) -> Path:
    for candidate in [path.parent, *path.parents]:
        if (candidate / "AGENTS.md").exists():
            return candidate
    return path.parent


def _resolve_relative_path(value: str | Path, base_dir: Path) -> Path:
    candidate = Path(value)
    if candidate.is_absolute():
        return candidate
    return base_dir / candidate


def load_backtest_config(path: Path | str) -> BacktestConfig:
    path = Path(path)
    base_dir = path.parent
    project_root = _project_root_from(path.resolve())
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    portfolio = raw.get("portfolio", {})
    data = raw.get("data", {})
    execution = raw.get("execution", {})
    risk = raw.get("risk", {})
    initial_cash = portfolio.get("initial_cash", 1_000_000.0)
    data_input_path = data.get("input_path", Path("data/synthetic/prices.csv"))
    execution_config_path = execution.get("config_path", Path("configs/execution.yaml"))
    risk_config_path = risk.get("config_path", Path("configs/risk.yaml"))
    normalized = {
        **raw,
        "data": {
            **data,
            "input_path": _resolve_relative_path(data_input_path, project_root)
            if (_resolve_relative_path(data_input_path, project_root)).exists()
            else _resolve_relative_path(data_input_path, base_dir),
        },
        "portfolio": {
            **portfolio,
            "initial_cash": dollars_to_micros(initial_cash),
        },
        "execution": {
            **execution,
            "config_path": _resolve_relative_path(execution_config_path, project_root)
            if (_resolve_relative_path(execution_config_path, project_root)).exists()
            else _resolve_relative_path(execution_config_path, base_dir),
        },
        "risk": {
            **risk,
            "config_path": _resolve_relative_path(risk_config_path, project_root)
            if (_resolve_relative_path(risk_config_path, project_root)).exists()
            else _resolve_relative_path(risk_config_path, base_dir),
        },
    }
    return BacktestConfig.model_validate(normalized)


def load_raw_yaml(path: Path | str) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
