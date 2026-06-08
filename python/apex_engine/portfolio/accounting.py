"""Fill accounting for portfolio state."""

from apex_engine.events.schemas import FillEvent, OrderSide, PnLEvent
from apex_engine.portfolio.state import PortfolioState, Position


class PortfolioAccountingError(ValueError):
    """Raised when a fill cannot be applied to portfolio state."""


def _signed_quantity(fill: FillEvent) -> int:
    if fill.quantity <= 0:
        raise PortfolioAccountingError("fill quantity must be positive")
    return fill.quantity if fill.side == OrderSide.BUY else -fill.quantity


def _apply_position_fill(position: Position, signed_quantity: int, price: int) -> int:
    old_quantity = position.quantity
    old_average = position.average_price

    if old_quantity == 0 or (old_quantity > 0) == (signed_quantity > 0):
        new_quantity = old_quantity + signed_quantity
        weighted_cost = abs(old_quantity) * old_average + abs(signed_quantity) * price
        position.quantity = new_quantity
        position.average_price = weighted_cost // abs(new_quantity)
        return 0

    closed_quantity = min(abs(old_quantity), abs(signed_quantity))
    realized_pnl = closed_quantity * (price - old_average) * (1 if old_quantity > 0 else -1)
    new_quantity = old_quantity + signed_quantity

    position.quantity = new_quantity
    if new_quantity == 0:
        position.average_price = 0
    elif (new_quantity > 0) != (old_quantity > 0):
        position.average_price = price

    position.realized_pnl += realized_pnl
    return realized_pnl


def apply_fill(
    state: PortfolioState,
    fill: FillEvent,
    allow_negative_cash: bool = True,
) -> PortfolioState:
    """Apply a fill to portfolio state in place and return the state."""
    signed_quantity = _signed_quantity(fill)
    total_cost = fill.commission + fill.slippage
    if total_cost < 0:
        raise PortfolioAccountingError("commission and slippage costs must be nonnegative")

    notional = signed_quantity * fill.price
    projected_cash = state.cash - notional - total_cost
    if not allow_negative_cash and projected_cash < 0:
        raise PortfolioAccountingError("fill would make cash negative")

    state.cash -= notional
    state.cash -= total_cost
    state.transaction_costs += total_cost

    position = state.position_for(fill.symbol)
    realized_before_costs = _apply_position_fill(position, signed_quantity, fill.price)
    realized_after_costs = realized_before_costs - total_cost
    state.realized_pnl += realized_after_costs
    position.realized_pnl -= total_cost
    return state


def mark_to_market(
    state: PortfolioState,
    prices: dict[str, int],
    timestamp_ns: int,
) -> PnLEvent:
    """Create a PnL event from current market prices."""
    return PnLEvent(
        timestamp_ns=timestamp_ns,
        realized_pnl=state.realized_pnl,
        unrealized_pnl=state.unrealized_pnl(prices),
        total_equity=state.equity(prices),
    )
