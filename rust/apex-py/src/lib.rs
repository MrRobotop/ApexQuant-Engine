use apex_core::{Event, EventEnvelope, EVENT_SCHEMA_VERSION};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use serde::{Deserialize, Serialize};

fn value_error(message: impl Into<String>) -> PyErr {
    PyValueError::new_err(message.into())
}

fn normalize_event_kind(kind: &str) -> &str {
    match kind {
        "pnl" => "pn_l",
        other => other,
    }
}

#[derive(Clone, Debug, Deserialize, PartialEq, Serialize)]
struct EventLogRecord {
    schema_version: u16,
    sequence: u64,
    event_id: String,
    run_id: String,
    timestamp_ns: i64,
    kind: String,
    event: serde_json::Value,
}

fn record_to_envelope(record: &EventLogRecord) -> PyResult<EventEnvelope> {
    if record.schema_version != EVENT_SCHEMA_VERSION {
        return Err(value_error(format!(
            "unsupported event schema version: {}",
            record.schema_version
        )));
    }

    let event = serde_json::from_value::<Event>(serde_json::json!({
        "type": normalize_event_kind(&record.kind),
        "payload": record.event,
    }))
    .map_err(|error| value_error(error.to_string()))?;

    let envelope = EventEnvelope::new(record.sequence, record.run_id.clone(), event);
    if envelope.event_id != record.event_id {
        return Err(value_error(format!(
            "event_id mismatch: expected {}, got {}",
            envelope.event_id, record.event_id
        )));
    }
    if envelope.timestamp_ns != record.timestamp_ns {
        return Err(value_error(format!(
            "timestamp mismatch: expected {}, got {}",
            envelope.timestamp_ns, record.timestamp_ns
        )));
    }

    Ok(envelope)
}

#[pyfunction]
fn engine_name() -> &'static str {
    apex_core::engine_name()
}

#[pyfunction]
fn roundtrip_event_envelope_json(envelope_json: &str) -> PyResult<String> {
    let envelope = serde_json::from_str::<EventEnvelope>(envelope_json)
        .map_err(|error| value_error(error.to_string()))?;
    serde_json::to_string(&envelope).map_err(|error| value_error(error.to_string()))
}

#[pyfunction]
fn normalize_event_log_jsonl(input: &str) -> PyResult<String> {
    let mut previous_sequence = None;
    let mut output = String::new();

    for (line_index, line) in input.lines().enumerate() {
        if line.trim().is_empty() {
            continue;
        }

        let record = serde_json::from_str::<EventLogRecord>(line).map_err(|error| {
            value_error(format!("failed to deserialize event log line {}: {error}", line_index + 1))
        })?;
        let _ = record_to_envelope(&record)?;

        if let Some(previous) = previous_sequence {
            if record.sequence <= previous {
                return Err(value_error(format!(
                    "event sequence must increase monotonically: previous={previous}, next={}",
                    record.sequence
                )));
            }
        }

        previous_sequence = Some(record.sequence);
        let line = serde_json::to_string(&record).map_err(|error| value_error(error.to_string()))?;
        output.push_str(&line);
        output.push('\n');
    }

    Ok(output)
}

#[pyfunction]
fn event_log_entry_count(input: &str) -> PyResult<usize> {
    let mut count = 0usize;

    for (line_index, line) in input.lines().enumerate() {
        if line.trim().is_empty() {
            continue;
        }

        serde_json::from_str::<EventLogRecord>(line).map_err(|error| {
            value_error(format!("failed to deserialize event log line {}: {error}", line_index + 1))
        })?;
        count += 1;
    }

    Ok(count)
}

#[pyfunction]
fn load_event_log_envelopes_jsonl(input: &str) -> PyResult<Vec<String>> {
    let mut envelopes = Vec::new();

    for (line_index, line) in input.lines().enumerate() {
        if line.trim().is_empty() {
            continue;
        }

        let record = serde_json::from_str::<EventLogRecord>(line).map_err(|error| {
            value_error(format!("failed to deserialize event log line {}: {error}", line_index + 1))
        })?;
        let envelope = record_to_envelope(&record)?;
        envelopes.push(
            serde_json::to_string(&envelope).map_err(|error| value_error(error.to_string()))?,
        );
    }

    Ok(envelopes)
}

#[pymodule]
fn apex_py(_py: Python<'_>, module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_function(wrap_pyfunction!(engine_name, module)?)?;
    module.add_function(wrap_pyfunction!(roundtrip_event_envelope_json, module)?)?;
    module.add_function(wrap_pyfunction!(normalize_event_log_jsonl, module)?)?;
    module.add_function(wrap_pyfunction!(event_log_entry_count, module)?)?;
    module.add_function(wrap_pyfunction!(load_event_log_envelopes_jsonl, module)?)?;
    module.add("__all__", vec![
        "engine_name",
        "roundtrip_event_envelope_json",
        "normalize_event_log_jsonl",
        "event_log_entry_count",
        "load_event_log_envelopes_jsonl",
    ])?;
    Ok(())
}
