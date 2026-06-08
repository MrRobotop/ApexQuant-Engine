"""Convert strategy signals into portfolio target events."""

from apex_engine.events.schemas import PortfolioTargetEvent, SignalDirection, SignalEvent
from apex_engine.portfolio.state import PortfolioState


class TargetConversionError(ValueError):
    """Raised when a signal cannot be converted into a portfolio target."""


def signal_to_target_weight_bps(
    signal: SignalEvent,
    max_weight_bps: int = 1_000,
    allow_short: bool = True,
) -> int:
    """Map a signal into a signed target weight in basis points."""
    capped_strength = min(abs(signal.strength_bps), max_weight_bps)
    if signal.direction == SignalDirection.FLAT:
        return 0
    if signal.direction == SignalDirection.LONG:
        return capped_strength
    if signal.direction == SignalDirection.SHORT:
        if not allow_short:
            return 0
        return -capped_strength
    raise TargetConversionError(f"unsupported signal direction: {signal.direction}")


def signal_to_target_event(
    signal: SignalEvent,
    state: PortfolioState,
    prices: dict[str, int],
    max_weight_bps: int = 1_000,
    allow_short: bool = True,
) -> PortfolioTargetEvent:
    """Convert one signal into a target event using current portfolio equity."""
    price = prices.get(signal.symbol)
    if price is None:
        raise TargetConversionError(f"missing price for signal symbol: {signal.symbol}")
    if price <= 0:
        raise TargetConversionError("target conversion requires a positive price")

    target_weight_bps = signal_to_target_weight_bps(
        signal,
        max_weight_bps=max_weight_bps,
        allow_short=allow_short,
    )
    equity = state.equity(prices)
    target_notional = equity * target_weight_bps // 10_000
    target_quantity = target_notional // price

    return PortfolioTargetEvent(
        symbol=signal.symbol,
        timestamp_ns=signal.timestamp_ns,
        target_quantity=target_quantity,
        target_weight_bps=target_weight_bps,
    )


def signals_to_target_events(
    signals: list[SignalEvent],
    state: PortfolioState,
    prices: dict[str, int],
    max_weight_bps: int = 1_000,
    allow_short: bool = True,
) -> list[PortfolioTargetEvent]:
    """Convert strategy signals into target events without creating orders."""
    return [
        signal_to_target_event(
            signal,
            state,
            prices,
            max_weight_bps=max_weight_bps,
            allow_short=allow_short,
        )
        for signal in signals
    ]

