"""Order management system."""

from apex_engine.events.schemas import FillEvent, OrderSide, OrderType, RiskCheckEvent
from apex_engine.execution.orders import Order, OrderStatus
from apex_engine.execution.state_machine import assert_valid_transition


class OrderNotFoundError(KeyError):
    """Raised when an order ID is unknown to the OMS."""


class OrderManagementError(ValueError):
    """Raised when an OMS operation is invalid."""


class OrderManagementSystem:
    """Track order IDs, state transitions, and fill progress."""

    def __init__(self, order_id_prefix: str = "order", start_sequence: int = 1) -> None:
        if start_sequence < 1:
            raise ValueError("start_sequence must be at least 1")
        self.order_id_prefix = order_id_prefix
        self._next_sequence = start_sequence
        self._orders: dict[str, Order] = {}

    def create_order(
        self,
        symbol: str,
        side: OrderSide,
        quantity: int,
        order_type: OrderType,
        timestamp_ns: int,
        limit_price: int | None = None,
    ) -> Order:
        order_id = self._next_order_id()
        order = Order(
            order_id=order_id,
            symbol=symbol,
            side=side,
            quantity=quantity,
            order_type=order_type,
            timestamp_ns=timestamp_ns,
            limit_price=limit_price,
            updated_timestamp_ns=timestamp_ns,
        )
        self._orders[order_id] = order
        return order

    def submit_order(self, order_id: str, timestamp_ns: int | None = None) -> Order:
        return self._transition(order_id, OrderStatus.SUBMITTED, timestamp_ns)

    def accept_order(self, order_id: str, timestamp_ns: int | None = None) -> Order:
        return self._transition(order_id, OrderStatus.ACCEPTED, timestamp_ns)

    def reject_order(
        self,
        order_id: str,
        reason: str,
        timestamp_ns: int | None = None,
    ) -> Order:
        order = self._transition(order_id, OrderStatus.REJECTED, timestamp_ns)
        order.reject_reason = reason
        return order

    def cancel_order(self, order_id: str, timestamp_ns: int | None = None) -> Order:
        return self._transition(order_id, OrderStatus.CANCELED, timestamp_ns)

    def apply_risk_check(self, risk_check: RiskCheckEvent) -> Order:
        if risk_check.accepted:
            return self.accept_order(risk_check.order_id, risk_check.timestamp_ns)
        reason = risk_check.reason_code or "risk_rejected"
        return self.reject_order(risk_check.order_id, reason, risk_check.timestamp_ns)

    def record_fill(self, fill: FillEvent) -> Order:
        order = self.get_order(fill.order_id)
        if order.status not in {OrderStatus.ACCEPTED, OrderStatus.PARTIALLY_FILLED}:
            raise OrderManagementError(
                f"cannot fill order in status {order.status.value}; order must be accepted"
            )

        order.apply_fill(fill)
        target_status = (
            OrderStatus.FILLED
            if order.remaining_quantity == 0
            else OrderStatus.PARTIALLY_FILLED
        )
        assert_valid_transition(order.status, target_status)
        order.status = target_status
        order.updated_timestamp_ns = fill.timestamp_ns
        return order

    def get_order(self, order_id: str) -> Order:
        try:
            return self._orders[order_id]
        except KeyError as error:
            raise OrderNotFoundError(order_id) from error

    def orders(self) -> list[Order]:
        return list(self._orders.values())

    def _transition(
        self,
        order_id: str,
        target_status: OrderStatus,
        timestamp_ns: int | None = None,
    ) -> Order:
        order = self.get_order(order_id)
        assert_valid_transition(order.status, target_status)
        order.status = target_status
        if timestamp_ns is not None:
            order.updated_timestamp_ns = timestamp_ns
        return order

    def _next_order_id(self) -> str:
        order_id = f"{self.order_id_prefix}-{self._next_sequence:08}"
        self._next_sequence += 1
        return order_id

