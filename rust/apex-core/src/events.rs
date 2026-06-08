use serde::{Deserialize, Serialize};

pub type TimestampNs = i64;
pub type PriceMicros = i64;
pub type Quantity = i64;
pub type MoneyMicros = i64;
pub type BasisPoints = i32;

pub const EVENT_SCHEMA_VERSION: u16 = 1;

#[derive(Clone, Copy, Debug, Deserialize, Eq, PartialEq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum EventKind {
    MarketData,
    Signal,
    PortfolioTarget,
    RiskCheck,
    RiskLimitBreach,
    Order,
    Fill,
    PnL,
    Alert,
    RunStarted,
    RunCompleted,
    RunFailed,
}

#[derive(Clone, Debug, Deserialize, Eq, PartialEq, Serialize)]
pub struct EventEnvelope {
    pub schema_version: u16,
    pub sequence: u64,
    pub event_id: String,
    pub run_id: String,
    pub timestamp_ns: TimestampNs,
    pub kind: EventKind,
    pub event: Event,
}

impl EventEnvelope {
    pub fn new(sequence: u64, run_id: impl Into<String>, event: Event) -> Self {
        let run_id = run_id.into();
        let timestamp_ns = event.timestamp_ns();
        let kind = event.kind();
        let event_id = format!("{run_id}-{sequence:020}");

        Self {
            schema_version: EVENT_SCHEMA_VERSION,
            sequence,
            event_id,
            run_id,
            timestamp_ns,
            kind,
            event,
        }
    }
}

#[derive(Clone, Debug, Deserialize, Eq, PartialEq, Serialize)]
#[serde(tag = "type", content = "payload", rename_all = "snake_case")]
pub enum Event {
    MarketData(MarketDataEvent),
    Signal(SignalEvent),
    PortfolioTarget(PortfolioTargetEvent),
    RiskCheck(RiskCheckEvent),
    RiskLimitBreach(RiskLimitBreachEvent),
    Order(OrderEvent),
    Fill(FillEvent),
    PnL(PnLEvent),
    Alert(AlertEvent),
    RunStarted(RunStartedEvent),
    RunCompleted(RunCompletedEvent),
    RunFailed(RunFailedEvent),
}

impl Event {
    pub fn kind(&self) -> EventKind {
        match self {
            Self::MarketData(_) => EventKind::MarketData,
            Self::Signal(_) => EventKind::Signal,
            Self::PortfolioTarget(_) => EventKind::PortfolioTarget,
            Self::RiskCheck(_) => EventKind::RiskCheck,
            Self::RiskLimitBreach(_) => EventKind::RiskLimitBreach,
            Self::Order(_) => EventKind::Order,
            Self::Fill(_) => EventKind::Fill,
            Self::PnL(_) => EventKind::PnL,
            Self::Alert(_) => EventKind::Alert,
            Self::RunStarted(_) => EventKind::RunStarted,
            Self::RunCompleted(_) => EventKind::RunCompleted,
            Self::RunFailed(_) => EventKind::RunFailed,
        }
    }

    pub fn timestamp_ns(&self) -> TimestampNs {
        match self {
            Self::MarketData(event) => event.timestamp_ns,
            Self::Signal(event) => event.timestamp_ns,
            Self::PortfolioTarget(event) => event.timestamp_ns,
            Self::RiskCheck(event) => event.timestamp_ns,
            Self::RiskLimitBreach(event) => event.timestamp_ns,
            Self::Order(event) => event.timestamp_ns,
            Self::Fill(event) => event.timestamp_ns,
            Self::PnL(event) => event.timestamp_ns,
            Self::Alert(event) => event.timestamp_ns,
            Self::RunStarted(event) => event.timestamp_ns,
            Self::RunCompleted(event) => event.timestamp_ns,
            Self::RunFailed(event) => event.timestamp_ns,
        }
    }
}

#[derive(Clone, Debug, Deserialize, Eq, PartialEq, Serialize)]
pub struct MarketDataEvent {
    pub symbol: String,
    pub timestamp_ns: TimestampNs,
    pub open: PriceMicros,
    pub high: PriceMicros,
    pub low: PriceMicros,
    pub close: PriceMicros,
    pub volume: u64,
    pub synthetic: bool,
}

#[derive(Clone, Copy, Debug, Deserialize, Eq, PartialEq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum SignalDirection {
    Long,
    Short,
    Flat,
}

#[derive(Clone, Debug, Deserialize, Eq, PartialEq, Serialize)]
pub struct SignalEvent {
    pub strategy: String,
    pub symbol: String,
    pub timestamp_ns: TimestampNs,
    pub direction: SignalDirection,
    pub strength_bps: BasisPoints,
}

#[derive(Clone, Debug, Deserialize, Eq, PartialEq, Serialize)]
pub struct PortfolioTargetEvent {
    pub symbol: String,
    pub timestamp_ns: TimestampNs,
    pub target_quantity: Quantity,
    pub target_weight_bps: BasisPoints,
}

#[derive(Clone, Debug, Deserialize, Eq, PartialEq, Serialize)]
pub struct RiskCheckEvent {
    pub order_id: String,
    pub timestamp_ns: TimestampNs,
    pub accepted: bool,
    pub reason_code: Option<String>,
}

#[derive(Clone, Debug, Deserialize, Eq, PartialEq, Serialize)]
pub struct RiskLimitBreachEvent {
    pub order_id: Option<String>,
    pub timestamp_ns: TimestampNs,
    pub rule: String,
    pub reason_code: String,
    pub observed_value: MoneyMicros,
    pub limit_value: MoneyMicros,
}

#[derive(Clone, Copy, Debug, Deserialize, Eq, PartialEq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum OrderSide {
    Buy,
    Sell,
}

#[derive(Clone, Copy, Debug, Deserialize, Eq, PartialEq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum OrderType {
    Market,
    Limit,
}

#[derive(Clone, Debug, Deserialize, Eq, PartialEq, Serialize)]
pub struct OrderEvent {
    pub order_id: String,
    pub symbol: String,
    pub timestamp_ns: TimestampNs,
    pub side: OrderSide,
    pub quantity: Quantity,
    pub order_type: OrderType,
    pub limit_price: Option<PriceMicros>,
}

#[derive(Clone, Debug, Deserialize, Eq, PartialEq, Serialize)]
pub struct FillEvent {
    pub fill_id: String,
    pub order_id: String,
    pub symbol: String,
    pub timestamp_ns: TimestampNs,
    pub side: OrderSide,
    pub quantity: Quantity,
    pub price: PriceMicros,
    pub commission: MoneyMicros,
    pub slippage: MoneyMicros,
}

#[derive(Clone, Debug, Deserialize, Eq, PartialEq, Serialize)]
pub struct PnLEvent {
    pub timestamp_ns: TimestampNs,
    pub realized_pnl: MoneyMicros,
    pub unrealized_pnl: MoneyMicros,
    pub total_equity: MoneyMicros,
}

#[derive(Clone, Copy, Debug, Deserialize, Eq, PartialEq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum AlertSeverity {
    Info,
    Warning,
    Critical,
}

#[derive(Clone, Debug, Deserialize, Eq, PartialEq, Serialize)]
pub struct AlertEvent {
    pub timestamp_ns: TimestampNs,
    pub severity: AlertSeverity,
    pub message: String,
}

#[derive(Clone, Debug, Deserialize, Eq, PartialEq, Serialize)]
pub struct RunStartedEvent {
    pub run_id: String,
    pub timestamp_ns: TimestampNs,
}

#[derive(Clone, Debug, Deserialize, Eq, PartialEq, Serialize)]
pub struct RunCompletedEvent {
    pub run_id: String,
    pub timestamp_ns: TimestampNs,
    pub artifact_path: String,
}

#[derive(Clone, Debug, Deserialize, Eq, PartialEq, Serialize)]
pub struct RunFailedEvent {
    pub run_id: String,
    pub timestamp_ns: TimestampNs,
    pub reason: String,
}
