"""Risk engine orchestration."""

from dataclasses import dataclass

from apex_engine.events.schemas import OrderEvent, RiskCheckEvent, RiskLimitBreachEvent
from apex_engine.portfolio.state import PortfolioState
from apex_engine.risk.limits import RiskLimits
from apex_engine.risk.rules import RiskContext, evaluate_order_rules, evaluate_portfolio_rules


@dataclass(frozen=True)
class RiskEvaluation:
    check: RiskCheckEvent
    breaches: tuple[RiskLimitBreachEvent, ...]

    @property
    def accepted(self) -> bool:
        return self.check.accepted


class RiskEngine:
    """Evaluate orders and portfolio state against configured risk limits."""

    def __init__(self, limits: RiskLimits) -> None:
        self.limits = limits

    def evaluate_order(
        self,
        order: OrderEvent,
        state: PortfolioState,
        prices: dict[str, int],
        timestamp_ns: int | None = None,
        daily_pnl: int = 0,
        drawdown: int = 0,
    ) -> RiskEvaluation:
        check_timestamp = timestamp_ns if timestamp_ns is not None else order.timestamp_ns
        context = RiskContext(
            state=state,
            prices=prices,
            limits=self.limits,
            timestamp_ns=check_timestamp,
            daily_pnl=daily_pnl,
            drawdown=drawdown,
        )
        breaches = tuple(evaluate_portfolio_rules(context)) + tuple(
            evaluate_order_rules(order, context)
        )
        reason_code = breaches[0].reason_code if breaches else None
        return RiskEvaluation(
            check=RiskCheckEvent(
                order_id=order.order_id,
                timestamp_ns=check_timestamp,
                accepted=not breaches,
                reason_code=reason_code,
            ),
            breaches=breaches,
        )

    def evaluate_portfolio(
        self,
        state: PortfolioState,
        prices: dict[str, int],
        timestamp_ns: int,
        daily_pnl: int = 0,
        drawdown: int = 0,
    ) -> tuple[RiskLimitBreachEvent, ...]:
        context = RiskContext(
            state=state,
            prices=prices,
            limits=self.limits,
            timestamp_ns=timestamp_ns,
            daily_pnl=daily_pnl,
            drawdown=drawdown,
        )
        return tuple(evaluate_portfolio_rules(context))

