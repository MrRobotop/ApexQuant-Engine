use crate::events::TimestampNs;
use std::error::Error;
use std::fmt::{Display, Formatter};

#[derive(Debug, Eq, PartialEq)]
pub enum ClockError {
    CannotMoveBackwards {
        current_ns: TimestampNs,
        requested_ns: TimestampNs,
    },
}

impl Display for ClockError {
    fn fmt(&self, formatter: &mut Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::CannotMoveBackwards {
                current_ns,
                requested_ns,
            } => write!(
                formatter,
                "clock cannot move backwards: current_ns={current_ns}, requested_ns={requested_ns}"
            ),
        }
    }
}

impl Error for ClockError {}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct BacktestClock {
    current_ns: TimestampNs,
    step_ns: TimestampNs,
}

impl BacktestClock {
    pub fn new(start_ns: TimestampNs, step_ns: TimestampNs) -> Self {
        Self {
            current_ns: start_ns,
            step_ns,
        }
    }

    pub fn now_ns(&self) -> TimestampNs {
        self.current_ns
    }

    pub fn tick(&mut self) -> TimestampNs {
        self.current_ns += self.step_ns;
        self.current_ns
    }

    pub fn advance_to(&mut self, timestamp_ns: TimestampNs) -> Result<(), ClockError> {
        if timestamp_ns < self.current_ns {
            return Err(ClockError::CannotMoveBackwards {
                current_ns: self.current_ns,
                requested_ns: timestamp_ns,
            });
        }

        self.current_ns = timestamp_ns;
        Ok(())
    }
}
