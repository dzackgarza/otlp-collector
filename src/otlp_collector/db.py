"""Database schema and storage for collected OTLP signals.

Consumers that want to query collected data should open DEFAULT_DB_PATH
directly with sqlite3 and query the tables:

    spans  — trace_id, span_id, parent_span_id, name, start/end_time_unix_nano,
              attributes (JSON), events (JSON), status_code, status_message,
              resource_attributes (JSON)

    metrics — name, description, unit, type, start/time_unix_nano, value,
               attributes (JSON), resource_attributes (JSON)

    logs   — trace_id, span_id, time_unix_nano, observed_time_unix_nano,
              severity_text, severity_number, body,
              attributes (JSON), resource_attributes (JSON)

Both `attributes` and `resource_attributes` are JSON objects keyed by
attribute name. Keys that contain dots must be quoted in json_extract paths:
    json_extract(resource_attributes, '$."service.name"')
    json_extract(attributes, '$."event.name"')
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path.home() / ".local" / "share" / "otlp-collector" / "telemetry.db"


def init_db(db_path: Path = DEFAULT_DB_PATH) -> None:
    """Create tables and indexes if they do not exist."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS spans (
                trace_id TEXT,
                span_id TEXT,
                parent_span_id TEXT,
                name TEXT,
                start_time_unix_nano INTEGER,
                end_time_unix_nano INTEGER,
                attributes TEXT,
                events TEXT,
                status_code INTEGER,
                status_message TEXT,
                resource_attributes TEXT,
                PRIMARY KEY (trace_id, span_id)
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_spans_trace ON spans(trace_id)")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS metrics (
                name TEXT,
                description TEXT,
                unit TEXT,
                type TEXT,
                start_time_unix_nano INTEGER,
                time_unix_nano INTEGER,
                value REAL,
                attributes TEXT,
                resource_attributes TEXT,
                PRIMARY KEY (name, time_unix_nano, attributes)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS logs (
                trace_id TEXT,
                span_id TEXT,
                time_unix_nano INTEGER,
                observed_time_unix_nano INTEGER,
                severity_text TEXT,
                severity_number INTEGER,
                body TEXT,
                attributes TEXT,
                resource_attributes TEXT
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_logs_time ON logs(time_unix_nano)")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_logs_resource ON logs(resource_attributes)"
        )


class OtlpDB:
    """Write interface for the collector.  Consumers query the DB directly."""

    def __init__(self, db_path: Path = DEFAULT_DB_PATH) -> None:
        self.db_path = db_path
        init_db(db_path)

    def insert_spans(self, spans: list[dict[str, Any]]) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO spans (
                    trace_id, span_id, parent_span_id, name,
                    start_time_unix_nano, end_time_unix_nano,
                    attributes, events, status_code, status_message,
                    resource_attributes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        s["trace_id"],
                        s["span_id"],
                        s.get("parent_span_id"),
                        s["name"],
                        s["start_time_unix_nano"],
                        s["end_time_unix_nano"],
                        json.dumps(s.get("attributes", {})),
                        json.dumps(s.get("events", [])),
                        s.get("status_code"),
                        s.get("status_message"),
                        json.dumps(s.get("resource_attributes", {})),
                    )
                    for s in spans
                ],
            )

    def insert_metrics(self, metrics: list[dict[str, Any]]) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO metrics (
                    name, description, unit, type,
                    start_time_unix_nano, time_unix_nano, value,
                    attributes, resource_attributes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        m["name"],
                        m.get("description"),
                        m.get("unit"),
                        m["type"],
                        m.get("start_time_unix_nano"),
                        m["time_unix_nano"],
                        m["value"],
                        json.dumps(m.get("attributes", {})),
                        json.dumps(m.get("resource_attributes", {})),
                    )
                    for m in metrics
                ],
            )

    def insert_logs(self, logs: list[dict[str, Any]]) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.executemany(
                """
                INSERT INTO logs (
                    trace_id, span_id, time_unix_nano, observed_time_unix_nano,
                    severity_text, severity_number, body, attributes, resource_attributes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        lg.get("trace_id"),
                        lg.get("span_id"),
                        lg["time_unix_nano"],
                        lg.get("observed_time_unix_nano"),
                        lg.get("severity_text"),
                        lg.get("severity_number"),
                        lg.get("body"),
                        json.dumps(lg.get("attributes", {})),
                        json.dumps(lg.get("resource_attributes", {})),
                    )
                    for lg in logs
                ],
            )
