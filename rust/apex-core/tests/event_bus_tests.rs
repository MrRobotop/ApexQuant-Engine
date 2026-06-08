use apex_core::{
    AlertEvent, AlertSeverity, BacktestClock, ClockError, Event, EventBus, EventBusError,
    EventEnvelope, EventKind, EventLog, EventLogError, MarketDataEvent, OrderEvent, OrderSide,
    OrderType, RunStartedEvent, EVENT_SCHEMA_VERSION,
};

fn market_event(symbol: &str, timestamp_ns: i64) -> Event {
    Event::MarketData(MarketDataEvent {
        symbol: symbol.to_string(),
        timestamp_ns,
        open: 100_000_000,
        high: 101_000_000,
        low: 99_000_000,
        close: 100_500_000,
        volume: 1_000,
        synthetic: true,
    })
}

fn order_event(order_id: &str, timestamp_ns: i64) -> Event {
    Event::Order(OrderEvent {
        order_id: order_id.to_string(),
        symbol: "APX".to_string(),
        timestamp_ns,
        side: OrderSide::Buy,
        quantity: 100,
        order_type: OrderType::Market,
        limit_price: None,
    })
}

#[test]
fn event_bus_publishes_in_deterministic_sequence_order() {
    let mut bus = EventBus::new();
    let all_events = bus.subscribe_all();

    let first = bus.publish(
        "run-001",
        Event::RunStarted(RunStartedEvent {
            run_id: "run-001".to_string(),
            timestamp_ns: 1,
        }),
    );
    let second = bus.publish("run-001", market_event("APX", 2));

    assert_eq!(first.sequence, 1);
    assert_eq!(first.schema_version, EVENT_SCHEMA_VERSION);
    assert_eq!(first.event_id, "run-001-00000000000000000001");
    assert_eq!(second.sequence, 2);
    assert_eq!(bus.published_events(), &[first.clone(), second.clone()]);

    let drained = bus.drain(all_events).expect("subscription should exist");
    assert_eq!(drained, vec![first, second]);
}

#[test]
fn event_bus_filters_by_event_kind() {
    let mut bus = EventBus::new();
    let market_subscription = bus.subscribe(EventKind::MarketData);

    bus.publish("run-001", market_event("APX", 10));
    bus.publish("run-001", order_event("order-001", 11));
    bus.publish("run-001", market_event("BPS", 12));

    let drained = bus
        .drain(market_subscription)
        .expect("subscription should exist");

    assert_eq!(drained.len(), 2);
    assert_eq!(drained[0].kind, EventKind::MarketData);
    assert_eq!(drained[0].sequence, 1);
    assert_eq!(drained[1].kind, EventKind::MarketData);
    assert_eq!(drained[1].sequence, 3);
}

#[test]
fn event_bus_unknown_subscription_fails_clearly() {
    let mut bus = EventBus::new();

    let error = bus.drain(99).expect_err("unknown subscription should fail");

    assert_eq!(error, EventBusError::UnknownSubscription(99));
}

#[test]
fn event_log_replays_appended_events_in_order() {
    let mut log = EventLog::new();
    let first = EventEnvelope::new(1, "run-001", market_event("APX", 1));
    let second = EventEnvelope::new(2, "run-001", order_event("order-001", 2));

    log.append(first.clone()).expect("first append should work");
    log.append(second.clone())
        .expect("second append should work");

    let replayed = log.replay().cloned().collect::<Vec<_>>();

    assert_eq!(replayed, vec![first, second]);
}

#[test]
fn event_log_rejects_non_monotonic_sequences() {
    let mut log = EventLog::new();
    log.append(EventEnvelope::new(2, "run-001", market_event("APX", 1)))
        .expect("first append should work");

    let error = log
        .append(EventEnvelope::new(
            2,
            "run-001",
            order_event("order-001", 2),
        ))
        .expect_err("duplicate sequence should fail");

    assert_eq!(
        error,
        EventLogError::NonMonotonicSequence {
            previous: 2,
            next: 2
        }
    );
}

#[test]
fn event_log_serializes_and_deserializes_json_lines() {
    let mut log = EventLog::new();
    log.append_event("run-001", market_event("APX", 1));
    log.append_event(
        "run-001",
        Event::Alert(AlertEvent {
            timestamp_ns: 2,
            severity: AlertSeverity::Warning,
            message: "synthetic drawdown threshold reached".to_string(),
        }),
    );

    let encoded = log
        .to_json_lines()
        .expect("event log should serialize to json lines");
    let decoded = EventLog::from_json_lines(&encoded).expect("event log should deserialize");

    assert_eq!(decoded, log);
    assert!(encoded.contains("\"schema_version\":1"));
    assert!(encoded.contains("\"kind\":\"market_data\""));
    assert!(encoded.contains("\"type\":\"alert\""));
}

#[test]
fn backtest_clock_ticks_and_rejects_backwards_time() {
    let mut clock = BacktestClock::new(1_000, 250);

    assert_eq!(clock.now_ns(), 1_000);
    assert_eq!(clock.tick(), 1_250);

    clock
        .advance_to(2_000)
        .expect("clock should advance to a future timestamp");
    assert_eq!(clock.now_ns(), 2_000);

    let error = clock
        .advance_to(1_999)
        .expect_err("clock should not move backwards");

    assert_eq!(
        error,
        ClockError::CannotMoveBackwards {
            current_ns: 2_000,
            requested_ns: 1_999
        }
    );
}
