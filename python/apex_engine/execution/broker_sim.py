"""Broker simulator that creates fills for accepted OMS orders."""

from dataclasses import dataclass

from apex_engine.events.schemas import FillEvent
from apex_engine.execution.commission import CommissionModel
from apex_engine.execution.fills import FillModel, MarketBar, build_fill_event
from apex_engine.execution.latency import LatencyModel
from apex_engine.execution.oms import OrderManagementError, OrderManagementSystem
from apex_engine.execution.orders import OrderStatus
from apex_engine.execution.slippage import SlippageModel


@dataclass(frozen=True)
class ExecutionAssumptions:
    fill_model: str
    commission_model: str
    slippage_model: str
    latency_ms: int
    max_participation_bps: int


class BrokerSimulator:
    """Deterministic broker simulator for accepted orders."""

    def __init__(
        self,
        fill_model: FillModel | None = None,
        commission_model: CommissionModel | None = None,
        slippage_model: SlippageModel | None = None,
        latency_model: LatencyModel | None = None,
        fill_sequence_start: int = 1,
    ) -> None:
        self.fill_model = fill_model or FillModel()
        self.commission_model = commission_model or CommissionModel()
        self.slippage_model = slippage_model or SlippageModel()
        self.latency_model = latency_model or LatencyModel()
        self._next_fill_sequence = fill_sequence_start

    def assumptions(self) -> ExecutionAssumptions:
        return ExecutionAssumptions(
            fill_model=self.fill_model.model_type.value,
            commission_model=self.commission_model.model_type.value,
            slippage_model=self.slippage_model.model_type.value,
            latency_ms=self.latency_model.latency_ms,
            max_participation_bps=self.fill_model.max_participation_bps,
        )

    def execute_order(
        self,
        oms: OrderManagementSystem,
        order_id: str,
        bar: MarketBar,
    ) -> FillEvent | None:
        order = oms.get_order(order_id)
        if order.status not in {OrderStatus.ACCEPTED, OrderStatus.PARTIALLY_FILLED}:
            raise OrderManagementError(
                f"broker simulator can only execute accepted orders; got {order.status.value}"
            )

        fill = build_fill_event(
            order=order,
            bar=bar,
            fill_model=self.fill_model,
            slippage_model=self.slippage_model,
            commission_model=self.commission_model,
            latency_model=self.latency_model,
            fill_sequence=self._next_fill_sequence,
        )
        if fill is None:
            return None

        oms.record_fill(fill)
        self._next_fill_sequence += 1
        return fill

