"""Order management and execution simulation modules."""

from apex_engine.execution.broker_sim import BrokerSimulator, ExecutionAssumptions
from apex_engine.execution.commission import CommissionModel, CommissionModelType
from apex_engine.execution.fills import FillModel, FillModelType, MarketBar, build_fill_event
from apex_engine.execution.latency import LatencyModel
from apex_engine.execution.oms import (
    OrderManagementError,
    OrderManagementSystem,
    OrderNotFoundError,
)
from apex_engine.execution.orders import Order, OrderStatus
from apex_engine.execution.slippage import SlippageModel, SlippageModelType
from apex_engine.execution.state_machine import (
    InvalidOrderTransitionError,
    assert_valid_transition,
    can_transition,
)

__all__ = [
    "BrokerSimulator",
    "CommissionModel",
    "CommissionModelType",
    "ExecutionAssumptions",
    "FillModel",
    "FillModelType",
    "InvalidOrderTransitionError",
    "LatencyModel",
    "MarketBar",
    "Order",
    "OrderManagementError",
    "OrderManagementSystem",
    "OrderNotFoundError",
    "OrderStatus",
    "SlippageModel",
    "SlippageModelType",
    "assert_valid_transition",
    "build_fill_event",
    "can_transition",
]
