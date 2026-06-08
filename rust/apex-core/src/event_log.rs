use crate::events::{Event, EventEnvelope};
use std::error::Error;
use std::fmt::{Display, Formatter};

#[derive(Debug, Eq, PartialEq)]
pub enum EventLogError {
    NonMonotonicSequence { previous: u64, next: u64 },
    Serialize(String),
    Deserialize { line: usize, message: String },
}

impl Display for EventLogError {
    fn fmt(&self, formatter: &mut Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::NonMonotonicSequence { previous, next } => write!(
                formatter,
                "event sequence must increase monotonically: previous={previous}, next={next}"
            ),
            Self::Serialize(message) => {
                write!(formatter, "failed to serialize event log: {message}")
            }
            Self::Deserialize { line, message } => {
                write!(
                    formatter,
                    "failed to deserialize event log line {line}: {message}"
                )
            }
        }
    }
}

impl Error for EventLogError {}

#[derive(Clone, Debug, Default, Eq, PartialEq)]
pub struct EventLog {
    entries: Vec<EventEnvelope>,
}

impl EventLog {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn append(&mut self, envelope: EventEnvelope) -> Result<(), EventLogError> {
        if let Some(previous) = self.entries.last() {
            if envelope.sequence <= previous.sequence {
                return Err(EventLogError::NonMonotonicSequence {
                    previous: previous.sequence,
                    next: envelope.sequence,
                });
            }
        }

        self.entries.push(envelope);
        Ok(())
    }

    pub fn append_event(&mut self, run_id: impl Into<String>, event: Event) -> &EventEnvelope {
        let sequence = self.entries.last().map_or(1, |entry| entry.sequence + 1);
        let envelope = EventEnvelope::new(sequence, run_id, event);
        self.entries.push(envelope);
        self.entries
            .last()
            .expect("event log entry was just appended")
    }

    pub fn replay(&self) -> impl Iterator<Item = &EventEnvelope> {
        self.entries.iter()
    }

    pub fn entries(&self) -> &[EventEnvelope] {
        &self.entries
    }

    pub fn to_json_lines(&self) -> Result<String, EventLogError> {
        let mut output = String::new();

        for entry in &self.entries {
            let line = serde_json::to_string(entry)
                .map_err(|error| EventLogError::Serialize(error.to_string()))?;
            output.push_str(&line);
            output.push('\n');
        }

        Ok(output)
    }

    pub fn from_json_lines(input: &str) -> Result<Self, EventLogError> {
        let mut log = Self::new();

        for (index, line) in input.lines().enumerate() {
            if line.trim().is_empty() {
                continue;
            }

            let envelope = serde_json::from_str::<EventEnvelope>(line).map_err(|error| {
                EventLogError::Deserialize {
                    line: index + 1,
                    message: error.to_string(),
                }
            })?;
            log.append(envelope)?;
        }

        Ok(log)
    }
}
