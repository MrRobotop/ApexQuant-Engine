import pytest
from apex_engine.data.generate import generate_equity_daily_frame
from apex_engine.events.schemas import (
    FillEvent,
    OrderEvent,
    OrderSide,
    PortfolioTargetEvent,
    SignalDirection,
    SignalEvent,
)
from apex_engine.portfolio import (
    PortfolioAccountingError,
    PortfolioState,
    apply_fill,
    mark_to_market,
    signals_to_target_events,
    targets_to_rebalance_instructions,
)
from apex_engine.portfolio.targets import TargetConversionError, signal_to_target_weight_bps
from apex_engine.strategies import MomentumStrategy


def fill(
    side: OrderSide,
    quantity: int,
    price: int,
    commission: int = 0,
    slippage: int = 0,
    symbol: str = "APX",
) -> FillEvent:
    return FillEvent(
        fill_id=f"fill-{side}-{quantity}-{price}",
        order_id="order-001",
        symbol=symbol,
        timestamp_ns=1,
        side=side,
        quantity=quantity,
        price=price,
        commission=commission,
        slippage=slippage,
    )


def signal(
    direction: SignalDirection,
    strength_bps: int = 1_000,
    symbol: str = "APX",
) -> SignalEvent:
    return SignalEvent(
        strategy="test",
        symbol=symbol,
        timestamp_ns=1,
        direction=direction,
        strength_bps=strength_bps,
    )


def test_apply_buy_updates_cash_position_and_unrealized_pnl() -> None:
    state = PortfolioState(cash=1_000_000)

    apply_fill(state, fill(OrderSide.BUY, quantity=10, price=10_000, commission=100))

    assert state.cash == 899_900
    assert state.position_quantity("APX") == 10
    assert state.positions["APX"].average_price == 10_000
    assert state.realized_pnl == -100
    assert state.unrealized_pnl({"APX": 11_000}) == 10_000
    assert state.equity({"APX": 11_000}) == 1_009_900


def test_partial_sell_separates_realized_and_unrealized_pnl() -> None:
    state = PortfolioState(cash=1_000_000)
    apply_fill(state, fill(OrderSide.BUY, quantity=10, price=10_000))

    apply_fill(state, fill(OrderSide.SELL, quantity=4, price=12_000, commission=50))

    assert state.cash == 947_950
    assert state.position_quantity("APX") == 6
    assert state.positions["APX"].average_price == 10_000
    assert state.realized_pnl == 7_950
    assert state.unrealized_pnl({"APX": 11_000}) == 6_000


def test_full_sell_flattens_position_and_resets_average_price() -> None:
    state = PortfolioState(cash=1_000_000)
    apply_fill(state, fill(OrderSide.BUY, quantity=10, price=10_000))

    apply_fill(state, fill(OrderSide.SELL, quantity=10, price=9_000))

    assert state.position_quantity("APX") == 0
    assert state.positions["APX"].average_price == 0
    assert state.realized_pnl == -10_000


def test_cash_constraint_rejects_fill_without_mutating_state() -> None:
    state = PortfolioState(cash=1_000)

    with pytest.raises(PortfolioAccountingError, match="cash negative"):
        apply_fill(
            state,
            fill(OrderSide.BUY, quantity=1, price=2_000),
            allow_negative_cash=False,
        )

    assert state.cash == 1_000
    assert state.positions == {}


def test_gross_and_net_exposure() -> None:
    state = PortfolioState(cash=1_000_000)
    apply_fill(state, fill(OrderSide.BUY, quantity=10, price=10_000, symbol="APX"))
    apply_fill(state, fill(OrderSide.SELL, quantity=5, price=20_000, symbol="BPS"))

    prices = {"APX": 11_000, "BPS": 19_000}

    assert state.gross_exposure(prices) == 205_000
    assert state.net_exposure(prices) == 15_000


def test_mark_to_market_emits_pnl_event() -> None:
    state = PortfolioState(cash=1_000_000)
    apply_fill(state, fill(OrderSide.BUY, quantity=10, price=10_000))

    pnl = mark_to_market(state, {"APX": 11_000}, timestamp_ns=99)

    assert pnl.timestamp_ns == 99
    assert pnl.realized_pnl == 0
    assert pnl.unrealized_pnl == 10_000
    assert pnl.total_equity == 1_010_000


def test_signals_convert_to_portfolio_targets_not_orders() -> None:
    state = PortfolioState(cash=1_000_000_000_000)
    prices = {"APX": 100_000_000}

    targets = signals_to_target_events(
        [signal(SignalDirection.LONG, strength_bps=2_000)],
        state,
        prices,
        max_weight_bps=1_000,
    )

    assert len(targets) == 1
    assert isinstance(targets[0], PortfolioTargetEvent)
    assert not isinstance(targets[0], OrderEvent)
    assert targets[0].target_weight_bps == 1_000
    assert targets[0].target_quantity == 1_000


def test_long_only_mode_converts_short_signal_to_flat_target() -> None:
    state = PortfolioState(cash=1_000_000_000_000)
    prices = {"APX": 100_000_000}

    targets = signals_to_target_events(
        [signal(SignalDirection.SHORT, strength_bps=1_000)],
        state,
        prices,
        allow_short=False,
    )

    assert targets[0].target_weight_bps == 0
    assert targets[0].target_quantity == 0


def test_missing_target_price_fails_clearly() -> None:
    state = PortfolioState(cash=1_000_000)

    with pytest.raises(TargetConversionError, match="missing price"):
        signals_to_target_events([signal(SignalDirection.LONG)], state, prices={})


def test_targets_convert_to_rebalance_instructions_without_creating_orders() -> None:
    state = PortfolioState(cash=1_000_000)
    apply_fill(state, fill(OrderSide.BUY, quantity=10, price=10_000))
    target = PortfolioTargetEvent(
        symbol="APX",
        timestamp_ns=5,
        target_quantity=15,
        target_weight_bps=1_000,
    )

    instructions = targets_to_rebalance_instructions([target], state)

    assert len(instructions) == 1
    assert instructions[0].side == OrderSide.BUY
    assert instructions[0].quantity == 5
    assert not isinstance(instructions[0], OrderEvent)


def test_strategy_signals_cannot_bypass_portfolio_target_boundary() -> None:
    frame = generate_equity_daily_frame(seed=42, symbols=["APX"], periods=20)
    strategy_signals = MomentumStrategy(lookback=3, threshold_bps=0).generate_signals(frame)

    assert strategy_signals
    assert all(isinstance(item, SignalEvent) for item in strategy_signals)
    assert all(not isinstance(item, OrderEvent) for item in strategy_signals)

    state = PortfolioState(cash=1_000_000_000_000)
    targets = signals_to_target_events(
        strategy_signals[:3],
        state,
        prices={"APX": 100_000_000},
    )

    assert targets
    assert all(isinstance(item, PortfolioTargetEvent) for item in targets)
    assert all(not isinstance(item, OrderEvent) for item in targets)


def test_signal_weight_mapping() -> None:
    assert signal_to_target_weight_bps(signal(SignalDirection.LONG, 2_000), 1_000) == 1_000
    assert signal_to_target_weight_bps(signal(SignalDirection.SHORT, 500), 1_000) == -500
    assert signal_to_target_weight_bps(signal(SignalDirection.FLAT, 500), 1_000) == 0

