"""Order models for OMS lifecycle management."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from apex_engine.events.schemas import FillEvent, OrderEvent, OrderSide, OrderType


class OrderStatus(StrEnum):
    CREATED = "created"
    SUBMITTED = "submitted"
    ACCEPTED = "accepted"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    CANCELED = "canceled"
    REJECTED = "rejected"


TERMINAL_ORDER_STATUSES = {
    OrderStatus.FILLED,
    OrderStatus.CANCELED,
    OrderStatus.REJECTED,
}


class Order(BaseModel):
    """Mutable OMS order state."""

    model_config = ConfigDict(validate_assignment=True, extra="forbid")

    order_id: str
    symbol: str
    side: OrderSide
    quantity: int = Field(gt=0)
    order_type: OrderType
    timestamp_ns: int
    limit_price: int | None = None
    status: OrderStatus = OrderStatus.CREATED
    filled_quantity: int = Field(default=0, ge=0)
    average_fill_price: int | None = None
    reject_reason: str | None = None
    updated_timestamp_ns: int | None = None

    @field_validator("limit_price")
    @classmethod
    def limit_price_must_be_positive(cls, value: int | None) -> int | None:
        if value is not None and value <= 0:
            raise ValueError("limit_price must be positive")
        return value

    @property
    def remaining_quantity(self) -> int:
        return self.quantity - self.filled_quantity

    @property
    def is_terminal(self) -> bool:
        return self.status in TERMINAL_ORDER_STATUSES

    def to_event(self) -> OrderEvent:
        return OrderEvent(
            order_id=self.order_id,
            symbol=self.symbol,
            timestamp_ns=self.timestamp_ns,
            side=self.side,
            quantity=self.quantity,
            order_type=self.order_type,
            limit_price=self.limit_price,
        )

    def apply_fill(self, fill: FillEvent) -> None:
        if fill.order_id != self.order_id:
            raise ValueError("fill order_id does not match order")
        if fill.symbol != self.symbol:
            raise ValueError("fill symbol does not match order")
        if fill.side != self.side:
            raise ValueError("fill side does not match order")
        if fill.quantity <= 0:
            raise ValueError("fill quantity must be positive")
        if fill.quantity > self.remaining_quantity:
            raise ValueError("fill quantity exceeds remaining order quantity")

        old_filled = self.filled_quantity
        old_notional = (self.average_fill_price or 0) * old_filled
        new_filled = old_filled + fill.quantity
        new_notional = old_notional + fill.price * fill.quantity

        self.filled_quantity = new_filled
        self.average_fill_price = new_notional // new_filled
        self.updated_timestamp_ns = fill.timestamp_ns

