"""Individual risk rules."""

from dataclasses import dataclass

from apex_engine.events.schemas import OrderEvent, OrderSide
from apex_engine.portfolio.state import PortfolioState
from apex_engine.risk.breaches import RiskReasonCode, build_breach_event
from apex_engine.risk.limits import RiskLimits


@dataclass(frozen=True)
class RiskContext:
    state: PortfolioState
    prices: dict[str, int]
    limits: RiskLimits
    timestamp_ns: int
    daily_pnl: int = 0
    drawdown: int = 0


def signed_order_quantity(order: OrderEvent) -> int:
    return order.quantity if order.side == OrderSide.BUY else -order.quantity


def projected_positions(
    state: PortfolioState,
    order: OrderEvent,
) -> dict[str, int]:
    quantities = {symbol: position.quantity for symbol, position in state.positions.items()}
    quantities[order.symbol] = quantities.get(order.symbol, 0) + signed_order_quantity(order)
    return quantities


def projected_exposures(
    state: PortfolioState,
    order: OrderEvent,
    prices: dict[str, int],
) -> tuple[int, int]:
    quantities = projected_positions(state, order)
    gross = 0
    net = 0
    for symbol, quantity in quantities.items():
        if symbol not in prices:
            continue
        notional = quantity * prices[symbol]
        gross += abs(notional)
        net += notional
    return gross, net


def evaluate_order_rules(order: OrderEvent, context: RiskContext):
    """Evaluate order-level and portfolio projection rules."""
    if context.limits.kill_switch_enabled:
        yield build_breach_event(
            order,
            context.timestamp_ns,
            "kill_switch",
            RiskReasonCode.KILL_SWITCH_ENABLED,
            1,
            0,
        )
        return

    if order.quantity <= 0:
        yield build_breach_event(
            order,
            context.timestamp_ns,
            "order_quantity",
            RiskReasonCode.INVALID_ORDER_QUANTITY,
            order.quantity,
            1,
        )
        return

    price = context.prices.get(order.symbol)
    if price is None or price <= 0:
        yield build_breach_event(
            order,
            context.timestamp_ns,
            "market_price",
            RiskReasonCode.MISSING_PRICE,
            0,
            1,
        )
        return

    order_notional = order.quantity * price
    if order_notional > context.limits.max_order_notional:
        yield build_breach_event(
            order,
            context.timestamp_ns,
            "max_order_notional",
            RiskReasonCode.MAX_ORDER_NOTIONAL,
            order_notional,
            context.limits.max_order_notional,
        )

    projected_quantity = context.state.position_quantity(order.symbol) + signed_order_quantity(
        order
    )
    projected_position_notional = abs(projected_quantity * price)
    if projected_position_notional > context.limits.max_position_notional:
        yield build_breach_event(
            order,
            context.timestamp_ns,
            "max_position_notional",
            RiskReasonCode.MAX_POSITION_NOTIONAL,
            projected_position_notional,
            context.limits.max_position_notional,
        )

    gross, net = projected_exposures(context.state, order, context.prices)
    equity = context.state.equity(context.prices)
    if equity <= 0:
        leverage_bps = context.limits.max_leverage_bps + 1
        gross_bps = context.limits.max_gross_exposure_bps + 1
        net_bps = context.limits.max_net_exposure_bps + 1
    else:
        gross_bps = gross * 10_000 // equity
        net_bps = abs(net) * 10_000 // equity
        leverage_bps = gross_bps

    if gross_bps > context.limits.max_gross_exposure_bps:
        yield build_breach_event(
            order,
            context.timestamp_ns,
            "max_gross_exposure",
            RiskReasonCode.MAX_GROSS_EXPOSURE,
            gross_bps,
            context.limits.max_gross_exposure_bps,
        )

    if net_bps > context.limits.max_net_exposure_bps:
        yield build_breach_event(
            order,
            context.timestamp_ns,
            "max_net_exposure",
            RiskReasonCode.MAX_NET_EXPOSURE,
            net_bps,
            context.limits.max_net_exposure_bps,
        )

    if leverage_bps > context.limits.max_leverage_bps:
        yield build_breach_event(
            order,
            context.timestamp_ns,
            "max_leverage",
            RiskReasonCode.MAX_LEVERAGE,
            leverage_bps,
            context.limits.max_leverage_bps,
        )


def evaluate_portfolio_rules(context: RiskContext):
    """Evaluate portfolio-level loss and drawdown rules."""
    if context.daily_pnl < -context.limits.max_daily_loss:
        yield build_breach_event(
            None,
            context.timestamp_ns,
            "max_daily_loss",
            RiskReasonCode.MAX_DAILY_LOSS,
            abs(context.daily_pnl),
            context.limits.max_daily_loss,
        )

    if context.drawdown > context.limits.max_drawdown:
        yield build_breach_event(
            None,
            context.timestamp_ns,
            "max_drawdown",
            RiskReasonCode.MAX_DRAWDOWN,
            context.drawdown,
            context.limits.max_drawdown,
        )
