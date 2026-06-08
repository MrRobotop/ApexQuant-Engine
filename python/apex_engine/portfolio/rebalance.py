"""Basic rebalance helpers for portfolio targets."""

from dataclasses import dataclass

from apex_engine.events.schemas import OrderSide, PortfolioTargetEvent
from apex_engine.portfolio.state import PortfolioState


@dataclass(frozen=True)
class RebalanceInstruction:
    symbol: str
    side: OrderSide
    quantity: int
    timestamp_ns: int


def targets_to_rebalance_instructions(
    targets: list[PortfolioTargetEvent],
    state: PortfolioState,
) -> list[RebalanceInstruction]:
    """Convert targets into unsigned quantity deltas for later risk/OMS processing."""
    instructions: list[RebalanceInstruction] = []
    for target in targets:
        current_quantity = state.position_quantity(target.symbol)
        delta = target.target_quantity - current_quantity
        if delta == 0:
            continue
        instructions.append(
            RebalanceInstruction(
                symbol=target.symbol,
                side=OrderSide.BUY if delta > 0 else OrderSide.SELL,
                quantity=abs(delta),
                timestamp_ns=target.timestamp_ns,
            )
        )
    return instructions

