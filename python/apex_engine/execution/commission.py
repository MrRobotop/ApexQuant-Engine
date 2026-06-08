"""Commission models for simulated execution."""

from dataclasses import dataclass
from enum import StrEnum


class CommissionModelType(StrEnum):
    FIXED = "fixed"
    BPS = "bps"


@dataclass(frozen=True)
class CommissionModel:
    model_type: CommissionModelType = CommissionModelType.BPS
    fixed_amount: int = 0
    bps: int = 1

    def calculate(self, quantity: int, price: int) -> int:
        if quantity <= 0:
            raise ValueError("commission quantity must be positive")
        if price <= 0:
            raise ValueError("commission price must be positive")
        if self.model_type == CommissionModelType.FIXED:
            return self.fixed_amount
        if self.model_type == CommissionModelType.BPS:
            return abs(quantity * price) * self.bps // 10_000
        raise ValueError(f"unsupported commission model: {self.model_type}")

