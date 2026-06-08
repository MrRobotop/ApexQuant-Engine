"""Pydantic mirrors of the Rust core event model."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

EVENT_SCHEMA_VERSION = 1


class EventKind(StrEnum):
    MARKET_DATA = "market_data"
    SIGNAL = "signal"
    PORTFOLIO_TARGET = "portfolio_target"
    RISK_CHECK = "risk_check"
    RISK_LIMIT_BREACH = "risk_limit_breach"
    ORDER = "order"
    FILL = "fill"
    PNL = "pnl"
    ALERT = "alert"
    RUN_STARTED = "run_started"
    RUN_COMPLETED = "run_completed"
    RUN_FAILED = "run_failed"

    @classmethod
    def _missing_(cls, value: object) -> EventKind | None:
        if value == "pn_l":
            return cls.PNL
        return None


class SignalDirection(StrEnum):
    LONG = "long"
    SHORT = "short"
    FLAT = "flat"


class OrderSide(StrEnum):
    BUY = "buy"
    SELL = "sell"


class OrderType(StrEnum):
    MARKET = "market"
    LIMIT = "limit"


class AlertSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class ApexEventModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class MarketDataEvent(ApexEventModel):
    symbol: str
    timestamp_ns: int
    open: int
    high: int
    low: int
    close: int
    volume: int
    synthetic: bool


class SignalEvent(ApexEventModel):
    strategy: str
    symbol: str
    timestamp_ns: int
    direction: SignalDirection
    strength_bps: int


class PortfolioTargetEvent(ApexEventModel):
    symbol: str
    timestamp_ns: int
    target_quantity: int
    target_weight_bps: int


class RiskCheckEvent(ApexEventModel):
    order_id: str
    timestamp_ns: int
    accepted: bool
    reason_code: str | None = None


class RiskLimitBreachEvent(ApexEventModel):
    order_id: str | None = None
    timestamp_ns: int
    rule: str
    reason_code: str
    observed_value: int
    limit_value: int


class OrderEvent(ApexEventModel):
    order_id: str
    symbol: str
    timestamp_ns: int
    side: OrderSide
    quantity: int
    order_type: OrderType
    limit_price: int | None = None


class FillEvent(ApexEventModel):
    fill_id: str
    order_id: str
    symbol: str
    timestamp_ns: int
    side: OrderSide
    quantity: int
    price: int
    commission: int
    slippage: int


class PnLEvent(ApexEventModel):
    timestamp_ns: int
    realized_pnl: int
    unrealized_pnl: int
    total_equity: int


class AlertEvent(ApexEventModel):
    timestamp_ns: int
    severity: AlertSeverity
    message: str


class RunStartedEvent(ApexEventModel):
    run_id: str
    timestamp_ns: int


class RunCompletedEvent(ApexEventModel):
    run_id: str
    timestamp_ns: int
    artifact_path: str


class RunFailedEvent(ApexEventModel):
    run_id: str
    timestamp_ns: int
    reason: str


EventPayload = (
    MarketDataEvent
    | SignalEvent
    | PortfolioTargetEvent
    | RiskCheckEvent
    | RiskLimitBreachEvent
    | OrderEvent
    | FillEvent
    | PnLEvent
    | AlertEvent
    | RunStartedEvent
    | RunCompletedEvent
    | RunFailedEvent
)


class EventEnvelope(ApexEventModel):
    schema_version: int = Field(default=EVENT_SCHEMA_VERSION)
    sequence: int
    event_id: str
    run_id: str
    timestamp_ns: int
    kind: EventKind
    event: EventPayload

    @model_validator(mode="before")
    @classmethod
    def dispatch_event_payload(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data

        kind = data.get("kind")
        event = data.get("event")
        if not isinstance(event, dict):
            return data

        payload_model_by_kind: dict[str, type[ApexEventModel]] = {
            EventKind.MARKET_DATA.value: MarketDataEvent,
            EventKind.SIGNAL.value: SignalEvent,
            EventKind.PORTFOLIO_TARGET.value: PortfolioTargetEvent,
            EventKind.RISK_CHECK.value: RiskCheckEvent,
            EventKind.RISK_LIMIT_BREACH.value: RiskLimitBreachEvent,
            EventKind.ORDER.value: OrderEvent,
            EventKind.FILL.value: FillEvent,
            EventKind.PNL.value: PnLEvent,
            EventKind.ALERT.value: AlertEvent,
            EventKind.RUN_STARTED.value: RunStartedEvent,
            EventKind.RUN_COMPLETED.value: RunCompletedEvent,
            EventKind.RUN_FAILED.value: RunFailedEvent,
        }
        try:
            normalized_kind = EventKind(kind).value if kind is not None else None
        except ValueError:
            normalized_kind = None
        model = payload_model_by_kind.get(str(normalized_kind))
        if model is None:
            return data

        rust_tagged_payload = event.get("payload") if event.get("type") else None
        payload = rust_tagged_payload if isinstance(rust_tagged_payload, dict) else event

        updated = dict(data)
        updated["event"] = model.model_validate(payload)
        return updated
