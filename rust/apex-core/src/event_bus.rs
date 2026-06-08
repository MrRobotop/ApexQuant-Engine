use crate::events::{Event, EventEnvelope, EventKind};
use std::collections::VecDeque;
use std::error::Error;
use std::fmt::{Display, Formatter};

pub type SubscriptionId = u64;

#[derive(Debug, Eq, PartialEq)]
pub enum EventBusError {
    UnknownSubscription(SubscriptionId),
}

impl Display for EventBusError {
    fn fmt(&self, formatter: &mut Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::UnknownSubscription(id) => {
                write!(formatter, "unknown event bus subscription id: {id}")
            }
        }
    }
}

impl Error for EventBusError {}

#[derive(Debug)]
struct Subscriber {
    id: SubscriptionId,
    kind: Option<EventKind>,
    inbox: VecDeque<EventEnvelope>,
}

#[derive(Debug, Default)]
pub struct EventBus {
    next_sequence: u64,
    next_subscription_id: SubscriptionId,
    subscribers: Vec<Subscriber>,
    published: Vec<EventEnvelope>,
}

impl EventBus {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn subscribe_all(&mut self) -> SubscriptionId {
        self.add_subscription(None)
    }

    pub fn subscribe(&mut self, kind: EventKind) -> SubscriptionId {
        self.add_subscription(Some(kind))
    }

    pub fn publish(&mut self, run_id: impl Into<String>, event: Event) -> EventEnvelope {
        self.next_sequence += 1;
        let envelope = EventEnvelope::new(self.next_sequence, run_id, event);

        for subscriber in &mut self.subscribers {
            if subscriber.kind.is_none() || subscriber.kind == Some(envelope.kind) {
                subscriber.inbox.push_back(envelope.clone());
            }
        }

        self.published.push(envelope.clone());
        envelope
    }

    pub fn drain(
        &mut self,
        subscription_id: SubscriptionId,
    ) -> Result<Vec<EventEnvelope>, EventBusError> {
        let subscriber = self
            .subscribers
            .iter_mut()
            .find(|subscriber| subscriber.id == subscription_id)
            .ok_or(EventBusError::UnknownSubscription(subscription_id))?;

        Ok(subscriber.inbox.drain(..).collect())
    }

    pub fn published_events(&self) -> &[EventEnvelope] {
        &self.published
    }

    fn add_subscription(&mut self, kind: Option<EventKind>) -> SubscriptionId {
        self.next_subscription_id += 1;
        let id = self.next_subscription_id;

        self.subscribers.push(Subscriber {
            id,
            kind,
            inbox: VecDeque::new(),
        });

        id
    }
}
