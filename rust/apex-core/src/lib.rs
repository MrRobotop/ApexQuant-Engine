//! Deterministic core primitives for Apex Trading Engine.

pub mod clock;
pub mod event_bus;
pub mod event_log;
pub mod events;

pub use clock::{BacktestClock, ClockError};
pub use event_bus::{EventBus, EventBusError, SubscriptionId};
pub use event_log::{EventLog, EventLogError};
pub use events::*;

pub fn engine_name() -> &'static str {
    "apex-core"
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn exposes_engine_name() {
        assert_eq!(engine_name(), "apex-core");
    }
}
