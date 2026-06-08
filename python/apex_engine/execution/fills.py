"""Fill model primitives for simulated execution."""

from dataclasses import dataclass
from enum import StrEnum

from apex_engine.events.schemas import FillEvent
from apex_engine.execution.commission import CommissionModel
from apex_engine.execution.latency import LatencyModel
from apex_engine.execution.orders import Order
from apex_engine.execution.slippage import SlippageModel


class FillModelType(StrEnum):
    IMMEDIATE_CLOSE = "immediate_close"
    NEXT_BAR_OPEN = "next_bar_open"
    VOLUME_CAPPED = "volume_capped"


@dataclass(frozen=True)
class MarketBar:
    symbol: str
    timestamp_ns: int
    open: int
    high: int
    low: int
    close: int
    volume: int
    volatility_bps: int = 0


@dataclass(frozen=True)
class FillModel:
    model_type: FillModelType = FillModelType.NEXT_BAR_OPEN
    max_participation_bps: int = 1_000

    def fill_quantity(self, order: Order, bar: MarketBar) -> int:
        if order.symbol != bar.symbol:
            raise ValueError("order symbol does not match market bar")
        if self.model_type == FillModelType.VOLUME_CAPPED:
            capped_quantity = bar.volume * self.max_participation_bps // 10_000
            return min(order.remaining_quantity, max(0, capped_quantity))
        return order.remaining_quantity

    def reference_price(self, bar: MarketBar) -> int:
        if self.model_type == FillModelType.IMMEDIATE_CLOSE:
            return bar.close
        if self.model_type in {FillModelType.NEXT_BAR_OPEN, FillModelType.VOLUME_CAPPED}:
            return bar.open
        raise ValueError(f"unsupported fill model: {self.model_type}")


def build_fill_event(
    order: Order,
    bar: MarketBar,
    fill_model: FillModel,
    slippage_model: SlippageModel,
    commission_model: CommissionModel,
    latency_model: LatencyModel,
    fill_sequence: int,
) -> FillEvent | None:
    quantity = fill_model.fill_quantity(order, bar)
    if quantity <= 0:
        return None

    reference_price = fill_model.reference_price(bar)
    execution_price, per_share_slippage = slippage_model.adjusted_price(
        order.side,
        reference_price,
        volatility_bps=bar.volatility_bps,
    )
    commission = commission_model.calculate(quantity, execution_price)
    slippage = per_share_slippage * quantity

    return FillEvent(
        fill_id=f"fill-{fill_sequence:08}",
        order_id=order.order_id,
        symbol=order.symbol,
        timestamp_ns=latency_model.apply(bar.timestamp_ns),
        side=order.side,
        quantity=quantity,
        price=execution_price,
        commission=commission,
        slippage=slippage,
    )

