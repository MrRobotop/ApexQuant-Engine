"""Risk breach reason codes and event helpers."""

from enum import StrEnum

from apex_engine.events.schemas import OrderEvent, RiskLimitBreachEvent


class RiskReasonCode(StrEnum):
    KILL_SWITCH_ENABLED = "kill_switch_enabled"
    MISSING_PRICE = "missing_price"
    INVALID_ORDER_QUANTITY = "invalid_order_quantity"
    MAX_ORDER_NOTIONAL = "max_order_notional"
    MAX_POSITION_NOTIONAL = "max_position_notional"
    MAX_GROSS_EXPOSURE = "max_gross_exposure"
    MAX_NET_EXPOSURE = "max_net_exposure"
    MAX_LEVERAGE = "max_leverage"
    MAX_DAILY_LOSS = "max_daily_loss"
    MAX_DRAWDOWN = "max_drawdown"


def build_breach_event(
    order: OrderEvent | None,
    timestamp_ns: int,
    rule: str,
    reason_code: RiskReasonCode,
    observed_value: int,
    limit_value: int,
) -> RiskLimitBreachEvent:
    return RiskLimitBreachEvent(
        order_id=order.order_id if order else None,
        timestamp_ns=timestamp_ns,
        rule=rule,
        reason_code=reason_code.value,
        observed_value=observed_value,
        limit_value=limit_value,
    )

