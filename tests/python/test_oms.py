import pytest
from apex_engine.events.schemas import FillEvent, OrderSide, OrderType, RiskCheckEvent
from apex_engine.execution import (
    InvalidOrderTransitionError,
    OrderManagementError,
    OrderManagementSystem,
    OrderNotFoundError,
    OrderStatus,
    assert_valid_transition,
)


def fill(
    order_id: str,
    quantity: int,
    price: int = 100_000_000,
    timestamp_ns: int = 2,
) -> FillEvent:
    return FillEvent(
        fill_id=f"fill-{order_id}-{quantity}",
        order_id=order_id,
        symbol="APX",
        timestamp_ns=timestamp_ns,
        side=OrderSide.BUY,
        quantity=quantity,
        price=price,
        commission=0,
        slippage=0,
    )


def created_order():
    oms = OrderManagementSystem(order_id_prefix="test-order")
    order = oms.create_order(
        symbol="APX",
        side=OrderSide.BUY,
        quantity=100,
        order_type=OrderType.MARKET,
        timestamp_ns=1,
    )
    return oms, order


def test_order_ids_are_unique_and_deterministic() -> None:
    oms = OrderManagementSystem(order_id_prefix="demo", start_sequence=7)

    first = oms.create_order("APX", OrderSide.BUY, 10, OrderType.MARKET, timestamp_ns=1)
    second = oms.create_order("BPS", OrderSide.SELL, 20, OrderType.LIMIT, 2, 50_000_000)

    assert first.order_id == "demo-00000007"
    assert second.order_id == "demo-00000008"
    assert first.status == OrderStatus.CREATED
    assert second.limit_price == 50_000_000


def test_order_serializes_to_dict_and_event() -> None:
    _oms, order = created_order()

    serialized = order.model_dump(mode="json")
    event = order.to_event()

    assert serialized["order_id"] == "test-order-00000001"
    assert serialized["status"] == "created"
    assert event.order_id == order.order_id
    assert event.quantity == order.quantity


@pytest.mark.parametrize(
    ("from_status", "to_status"),
    [
        (OrderStatus.CREATED, OrderStatus.SUBMITTED),
        (OrderStatus.CREATED, OrderStatus.CANCELED),
        (OrderStatus.CREATED, OrderStatus.REJECTED),
        (OrderStatus.SUBMITTED, OrderStatus.ACCEPTED),
        (OrderStatus.SUBMITTED, OrderStatus.CANCELED),
        (OrderStatus.SUBMITTED, OrderStatus.REJECTED),
        (OrderStatus.ACCEPTED, OrderStatus.PARTIALLY_FILLED),
        (OrderStatus.ACCEPTED, OrderStatus.FILLED),
        (OrderStatus.ACCEPTED, OrderStatus.CANCELED),
        (OrderStatus.PARTIALLY_FILLED, OrderStatus.PARTIALLY_FILLED),
        (OrderStatus.PARTIALLY_FILLED, OrderStatus.FILLED),
        (OrderStatus.PARTIALLY_FILLED, OrderStatus.CANCELED),
    ],
)
def test_state_machine_allows_valid_transitions(
    from_status: OrderStatus,
    to_status: OrderStatus,
) -> None:
    assert_valid_transition(from_status, to_status)


@pytest.mark.parametrize(
    ("from_status", "to_status"),
    [
        (OrderStatus.CREATED, OrderStatus.ACCEPTED),
        (OrderStatus.SUBMITTED, OrderStatus.FILLED),
        (OrderStatus.ACCEPTED, OrderStatus.REJECTED),
        (OrderStatus.FILLED, OrderStatus.CANCELED),
        (OrderStatus.CANCELED, OrderStatus.SUBMITTED),
        (OrderStatus.REJECTED, OrderStatus.SUBMITTED),
    ],
)
def test_state_machine_rejects_invalid_transitions(
    from_status: OrderStatus,
    to_status: OrderStatus,
) -> None:
    with pytest.raises(InvalidOrderTransitionError):
        assert_valid_transition(from_status, to_status)


def test_submit_and_accept_order() -> None:
    oms, order = created_order()

    submitted = oms.submit_order(order.order_id, timestamp_ns=2)
    accepted = oms.accept_order(order.order_id, timestamp_ns=3)

    assert submitted.order_id == order.order_id
    assert accepted.status == OrderStatus.ACCEPTED
    assert accepted.updated_timestamp_ns == 3


def test_apply_accepted_risk_check_accepts_submitted_order() -> None:
    oms, order = created_order()
    oms.submit_order(order.order_id)

    accepted = oms.apply_risk_check(
        RiskCheckEvent(order_id=order.order_id, timestamp_ns=5, accepted=True)
    )

    assert accepted.status == OrderStatus.ACCEPTED
    assert accepted.reject_reason is None


def test_apply_rejected_risk_check_rejects_submitted_order_with_reason() -> None:
    oms, order = created_order()
    oms.submit_order(order.order_id)

    rejected = oms.apply_risk_check(
        RiskCheckEvent(
            order_id=order.order_id,
            timestamp_ns=5,
            accepted=False,
            reason_code="max_order_notional",
        )
    )

    assert rejected.status == OrderStatus.REJECTED
    assert rejected.reject_reason == "max_order_notional"


def test_partial_and_full_fill_update_order_state() -> None:
    oms, order = created_order()
    oms.submit_order(order.order_id)
    oms.accept_order(order.order_id)

    oms.record_fill(fill(order.order_id, quantity=40, price=100_000_000))
    partial_snapshot = oms.get_order(order.order_id).model_copy(deep=True)
    final = oms.record_fill(fill(order.order_id, quantity=60, price=110_000_000))

    assert partial_snapshot.status == OrderStatus.PARTIALLY_FILLED
    assert partial_snapshot.filled_quantity == 40
    assert final.status == OrderStatus.FILLED
    assert final.filled_quantity == 100
    assert final.remaining_quantity == 0
    assert final.average_fill_price == 106_000_000


def test_partial_fill_status_is_visible_before_final_fill() -> None:
    oms, order = created_order()
    oms.submit_order(order.order_id)
    oms.accept_order(order.order_id)

    oms.record_fill(fill(order.order_id, quantity=40, price=100_000_000))

    observed = oms.get_order(order.order_id)
    assert observed.status == OrderStatus.PARTIALLY_FILLED
    assert observed.filled_quantity == 40
    assert observed.remaining_quantity == 60


def test_cannot_fill_order_before_acceptance() -> None:
    oms, order = created_order()
    oms.submit_order(order.order_id)

    with pytest.raises(OrderManagementError, match="must be accepted"):
        oms.record_fill(fill(order.order_id, quantity=10))


def test_overfill_fails_clearly() -> None:
    oms, order = created_order()
    oms.submit_order(order.order_id)
    oms.accept_order(order.order_id)

    with pytest.raises(ValueError, match="exceeds remaining"):
        oms.record_fill(fill(order.order_id, quantity=101))


def test_cancel_terminal_order_cannot_be_resubmitted() -> None:
    oms, order = created_order()
    oms.cancel_order(order.order_id)

    with pytest.raises(InvalidOrderTransitionError):
        oms.submit_order(order.order_id)


def test_unknown_order_fails_clearly() -> None:
    oms = OrderManagementSystem()

    with pytest.raises(OrderNotFoundError):
        oms.get_order("missing-order")


def test_invalid_order_inputs_fail_validation() -> None:
    oms = OrderManagementSystem()

    with pytest.raises(ValueError, match="greater than 0"):
        oms.create_order("APX", OrderSide.BUY, 0, OrderType.MARKET, timestamp_ns=1)

    with pytest.raises(ValueError, match="limit_price"):
        oms.create_order("APX", OrderSide.BUY, 1, OrderType.LIMIT, timestamp_ns=1, limit_price=0)
