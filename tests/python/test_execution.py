import pytest
from apex_engine.events.schemas import OrderSide, OrderType
from apex_engine.execution import (
    BrokerSimulator,
    CommissionModel,
    CommissionModelType,
    FillModel,
    FillModelType,
    LatencyModel,
    MarketBar,
    OrderManagementError,
    OrderManagementSystem,
    OrderStatus,
    SlippageModel,
    SlippageModelType,
)


def accepted_order_oms(
    side: OrderSide = OrderSide.BUY,
    quantity: int = 100,
) -> tuple[OrderManagementSystem, str]:
    oms = OrderManagementSystem(order_id_prefix="exec")
    order = oms.create_order(
        symbol="APX",
        side=side,
        quantity=quantity,
        order_type=OrderType.MARKET,
        timestamp_ns=1,
    )
    oms.submit_order(order.order_id)
    oms.accept_order(order.order_id)
    return oms, order.order_id


def bar(open_price: int = 100_000_000, volume: int = 1_000) -> MarketBar:
    return MarketBar(
        symbol="APX",
        timestamp_ns=10,
        open=open_price,
        high=open_price + 2_000_000,
        low=open_price - 2_000_000,
        close=open_price + 1_000_000,
        volume=volume,
        volatility_bps=100,
    )


def test_bps_commission_calculation() -> None:
    model = CommissionModel(model_type=CommissionModelType.BPS, bps=5)

    assert model.calculate(quantity=10, price=100_000_000) == 500_000


def test_fixed_commission_calculation() -> None:
    model = CommissionModel(model_type=CommissionModelType.FIXED, fixed_amount=12_345)

    assert model.calculate(quantity=10, price=100_000_000) == 12_345


def test_fixed_slippage_adjusts_buy_and_sell_prices() -> None:
    model = SlippageModel(model_type=SlippageModelType.FIXED_BPS, bps=10)

    buy_price, buy_slippage = model.adjusted_price(OrderSide.BUY, 100_000_000)
    sell_price, sell_slippage = model.adjusted_price(OrderSide.SELL, 100_000_000)

    assert buy_price == 100_100_000
    assert sell_price == 99_900_000
    assert buy_slippage == sell_slippage == 100_000


def test_volatility_scaled_slippage() -> None:
    model = SlippageModel(
        model_type=SlippageModelType.VOLATILITY_SCALED,
        bps=5,
        volatility_multiplier=0.5,
    )

    price, per_share_slippage = model.adjusted_price(
        OrderSide.BUY,
        100_000_000,
        volatility_bps=100,
    )

    assert price == 100_550_000
    assert per_share_slippage == 550_000


def test_latency_adds_nanoseconds() -> None:
    assert LatencyModel(latency_ms=5).apply(1_000) == 5_001_000


def test_next_bar_open_fill_updates_oms_to_filled() -> None:
    oms, order_id = accepted_order_oms(quantity=100)
    broker = BrokerSimulator(
        fill_model=FillModel(FillModelType.NEXT_BAR_OPEN),
        slippage_model=SlippageModel(SlippageModelType.FIXED_BPS, bps=0),
        commission_model=CommissionModel(CommissionModelType.BPS, bps=1),
    )

    fill = broker.execute_order(oms, order_id, bar(open_price=100_000_000))
    order = oms.get_order(order_id)

    assert fill is not None
    assert fill.price == 100_000_000
    assert fill.commission == 1_000_000
    assert fill.slippage == 0
    assert order.status == OrderStatus.FILLED
    assert order.filled_quantity == 100


def test_immediate_close_fill_uses_close_price() -> None:
    oms, order_id = accepted_order_oms(quantity=10)
    broker = BrokerSimulator(
        fill_model=FillModel(FillModelType.IMMEDIATE_CLOSE),
        slippage_model=SlippageModel(SlippageModelType.NONE),
    )

    fill = broker.execute_order(oms, order_id, bar(open_price=100_000_000))

    assert fill is not None
    assert fill.price == 101_000_000


def test_volume_capped_fill_supports_partial_fills() -> None:
    oms, order_id = accepted_order_oms(quantity=100)
    broker = BrokerSimulator(
        fill_model=FillModel(FillModelType.VOLUME_CAPPED, max_participation_bps=1_000),
        slippage_model=SlippageModel(SlippageModelType.NONE),
    )

    first_fill = broker.execute_order(oms, order_id, bar(volume=250))
    first_snapshot = oms.get_order(order_id).model_copy(deep=True)
    second_fill = broker.execute_order(oms, order_id, bar(volume=1_000))
    final_order = oms.get_order(order_id)

    assert first_fill is not None
    assert first_fill.quantity == 25
    assert first_snapshot.status == OrderStatus.PARTIALLY_FILLED
    assert first_snapshot.remaining_quantity == 75
    assert second_fill is not None
    assert second_fill.quantity == 75
    assert final_order.status == OrderStatus.FILLED


def test_volume_capped_fill_can_return_none_when_no_volume_available() -> None:
    oms, order_id = accepted_order_oms(quantity=100)
    broker = BrokerSimulator(fill_model=FillModel(FillModelType.VOLUME_CAPPED))

    fill = broker.execute_order(oms, order_id, bar(volume=0))

    assert fill is None
    assert oms.get_order(order_id).status == OrderStatus.ACCEPTED


def test_sell_side_fill_sign_conventions() -> None:
    oms, order_id = accepted_order_oms(side=OrderSide.SELL, quantity=10)
    broker = BrokerSimulator(
        slippage_model=SlippageModel(SlippageModelType.FIXED_BPS, bps=10),
        commission_model=CommissionModel(CommissionModelType.BPS, bps=1),
    )

    fill = broker.execute_order(oms, order_id, bar(open_price=100_000_000))

    assert fill is not None
    assert fill.side == OrderSide.SELL
    assert fill.quantity == 10
    assert fill.price == 99_900_000
    assert fill.slippage == 1_000_000
    assert fill.commission == 99_900


def test_broker_rejects_non_accepted_orders() -> None:
    oms = OrderManagementSystem(order_id_prefix="exec")
    order = oms.create_order("APX", OrderSide.BUY, 10, OrderType.MARKET, timestamp_ns=1)
    oms.submit_order(order.order_id)
    oms.reject_order(order.order_id, reason="max_order_notional")

    with pytest.raises(OrderManagementError, match="accepted orders"):
        BrokerSimulator().execute_order(oms, order.order_id, bar())


def test_broker_assumptions_are_explicit() -> None:
    broker = BrokerSimulator(
        fill_model=FillModel(FillModelType.VOLUME_CAPPED, max_participation_bps=500),
        commission_model=CommissionModel(CommissionModelType.FIXED, fixed_amount=10),
        slippage_model=SlippageModel(SlippageModelType.NONE),
        latency_model=LatencyModel(latency_ms=7),
    )

    assumptions = broker.assumptions()

    assert assumptions.fill_model == "volume_capped"
    assert assumptions.commission_model == "fixed"
    assert assumptions.slippage_model == "none"
    assert assumptions.latency_ms == 7
    assert assumptions.max_participation_bps == 500

