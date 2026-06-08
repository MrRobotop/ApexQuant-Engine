"""Risk limit configuration."""

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

MICROS_PER_UNIT = 1_000_000


class RiskLimits(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    max_order_notional: int = Field(default=100_000 * MICROS_PER_UNIT, ge=0)
    max_position_notional: int = Field(default=250_000 * MICROS_PER_UNIT, ge=0)
    max_gross_exposure_bps: int = Field(default=15_000, ge=0)
    max_net_exposure_bps: int = Field(default=10_000, ge=0)
    max_leverage_bps: int = Field(default=15_000, ge=0)
    max_daily_loss: int = Field(default=25_000 * MICROS_PER_UNIT, ge=0)
    max_drawdown: int = Field(default=50_000 * MICROS_PER_UNIT, ge=0)
    kill_switch_enabled: bool = False


def dollars_to_micros(value: int | float) -> int:
    return int(round(float(value) * MICROS_PER_UNIT))


def ratio_to_bps(value: int | float) -> int:
    return int(round(float(value) * 10_000))


def load_risk_limits(path: Path | str) -> RiskLimits:
    """Load risk limits from YAML."""
    path = Path(path)
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    values = raw.get("risk", raw)

    return RiskLimits(
        max_order_notional=dollars_to_micros(values.get("max_order_notional", 100_000)),
        max_position_notional=dollars_to_micros(
            values.get("max_position_notional", values.get("max_position_quantity", 250_000))
        ),
        max_gross_exposure_bps=ratio_to_bps(values.get("max_gross_exposure", 1.5)),
        max_net_exposure_bps=ratio_to_bps(values.get("max_net_exposure", 1.0)),
        max_leverage_bps=ratio_to_bps(values.get("max_leverage", 1.5)),
        max_daily_loss=dollars_to_micros(values.get("max_daily_loss", 25_000)),
        max_drawdown=dollars_to_micros(values.get("max_drawdown", 50_000)),
        kill_switch_enabled=bool(values.get("kill_switch_enabled", False)),
    )

