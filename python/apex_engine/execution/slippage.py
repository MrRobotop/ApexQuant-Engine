"""Slippage models for simulated execution."""

from dataclasses import dataclass
from enum import StrEnum

from apex_engine.events.schemas import OrderSide


class SlippageModelType(StrEnum):
    NONE = "none"
    FIXED_BPS = "fixed_bps"
    VOLATILITY_SCALED = "volatility_scaled"


@dataclass(frozen=True)
class SlippageModel:
    model_type: SlippageModelType = SlippageModelType.FIXED_BPS
    bps: int = 2
    volatility_multiplier: float = 0.0

    def adjusted_price(
        self,
        side: OrderSide,
        reference_price: int,
        volatility_bps: int = 0,
    ) -> tuple[int, int]:
        if reference_price <= 0:
            raise ValueError("reference_price must be positive")

        if self.model_type == SlippageModelType.NONE:
            slippage_bps = 0
        elif self.model_type == SlippageModelType.FIXED_BPS:
            slippage_bps = self.bps
        elif self.model_type == SlippageModelType.VOLATILITY_SCALED:
            slippage_bps = self.bps + int(round(volatility_bps * self.volatility_multiplier))
        else:
            raise ValueError(f"unsupported slippage model: {self.model_type}")

        adjustment = reference_price * slippage_bps // 10_000
        if side == OrderSide.BUY:
            return reference_price + adjustment, adjustment
        return reference_price - adjustment, adjustment

