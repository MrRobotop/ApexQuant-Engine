"""Data schemas for local market data and synthetic metadata."""

from datetime import UTC, date, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class DataScenario(StrEnum):
    EQUITY_DAILY = "equity_daily"


class DataFormat(StrEnum):
    CSV = "csv"
    PARQUET = "parquet"


class OhlcvRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str
    timestamp: date
    timestamp_ns: int
    open: float = Field(gt=0)
    high: float = Field(gt=0)
    low: float = Field(gt=0)
    close: float = Field(gt=0)
    volume: int = Field(ge=0)
    synthetic: bool
    scenario: DataScenario
    seed: int

    @model_validator(mode="after")
    def validate_ohlc_relationships(self) -> "OhlcvRow":
        if self.high < max(self.open, self.close, self.low):
            raise ValueError("high must be greater than or equal to open, low, and close")
        if self.low > min(self.open, self.high, self.close):
            raise ValueError("low must be less than or equal to open, high, and close")
        return self


class FeatureRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str
    timestamp: date
    timestamp_ns: int
    close: float
    return_1d: float | None = None
    rolling_mean: float | None = None
    rolling_volatility: float | None = None
    z_score: float | None = None
    momentum: float | None = None


class SyntheticDataMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: DataScenario
    seed: int
    symbols: list[str]
    rows: int
    start: date
    end: date
    synthetic: bool = True
    generated_at_utc: datetime
    files: dict[str, str]

    @field_validator("generated_at_utc")
    @classmethod
    def require_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)


REQUIRED_OHLCV_COLUMNS = {
    "symbol",
    "timestamp",
    "timestamp_ns",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "synthetic",
    "scenario",
    "seed",
}

