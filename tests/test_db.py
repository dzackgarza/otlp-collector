"""Tests for OtlpDB storage — prove round-trip correctness of each signal type."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from otlp_collector.db import OtlpDB


@pytest.fixture
def db(tmp_path: Path) -> OtlpDB:
    return OtlpDB(tmp_path / "test.db")


def test_insert_and_query_spans(db: OtlpDB) -> None:
    spans = [{
        "trace_id": "aabbccdd" * 4,
        "span_id": "11223344" * 2,
        "parent_span_id": None,
        "name": "HTTP GET /api/data",
        "start_time_unix_nano": 1_700_000_000_000_000_000,
        "end_time_unix_nano":   1_700_000_000_500_000_000,
        "attributes": {"http.method": "GET", "http.status_code": "200"},
        "events": [],
        "status_code": 0,
        "status_message": "",
        "resource_attributes": {"service.name": "my-service"},
    }]
    db.insert_spans(spans)

    with sqlite3.connect(db.db_path) as conn:
        svc_path = '$."service.name"'
        row = conn.execute(
            f"SELECT name, json_extract(resource_attributes, '{svc_path}') FROM spans"
        ).fetchone()

    assert row is not None
    assert row[0] == "HTTP GET /api/data"
    assert row[1] == "my-service"


def test_insert_and_query_logs(db: OtlpDB) -> None:
    logs = [{
        "trace_id": None,
        "span_id": None,
        "time_unix_nano": 1_700_000_000_000_000_000,
        "observed_time_unix_nano": 1_700_000_000_100_000_000,
        "severity_text": "INFO",
        "severity_number": 9,
        "body": "api_request",
        "attributes": {"event.name": "qwen-code.api_request"},
        "resource_attributes": {"service.name": "qwen"},
    }]
    db.insert_logs(logs)

    with sqlite3.connect(db.db_path) as conn:
        row = conn.execute(
            """
            SELECT count(*) FROM logs
            WHERE json_extract(resource_attributes, '$."service.name"') = 'qwen'
              AND json_extract(attributes, '$."event.name"') = 'qwen-code.api_request'
            """
        ).fetchone()

    assert row is not None
    assert row[0] == 1


def test_insert_and_query_metrics(db: OtlpDB) -> None:
    metrics = [{
        "name": "requests.total",
        "description": "Total HTTP requests",
        "unit": "1",
        "type": "sum",
        "start_time_unix_nano": 1_700_000_000_000_000_000,
        "time_unix_nano": 1_700_000_001_000_000_000,
        "value": 42.0,
        "attributes": {"http.method": "POST"},
        "resource_attributes": {"service.name": "api"},
    }]
    db.insert_metrics(metrics)

    with sqlite3.connect(db.db_path) as conn:
        row = conn.execute(
            "SELECT name, value FROM metrics WHERE name = 'requests.total'"
        ).fetchone()

    assert row is not None
    assert row[0] == "requests.total"
    assert row[1] == 42.0


def test_log_daily_count_query(db: OtlpDB) -> None:
    """Prove the pattern usage-limits providers use to count daily requests."""
    # 2 events today for qwen, 1 for gemini
    qwen_ns = 1_700_000_000_000_000_000  # 2023-11-14 — fixed date, not today
    db.insert_logs([
        {
            "trace_id": None, "span_id": None,
            "time_unix_nano": qwen_ns,
            "observed_time_unix_nano": qwen_ns,
            "severity_text": "INFO", "severity_number": 9, "body": "",
            "attributes": {"event.name": "qwen-code.api_request"},
            "resource_attributes": {"service.name": "qwen"},
        },
        {
            "trace_id": None, "span_id": None,
            "time_unix_nano": qwen_ns + 1_000_000_000,
            "observed_time_unix_nano": qwen_ns,
            "severity_text": "INFO", "severity_number": 9, "body": "",
            "attributes": {"event.name": "qwen-code.api_request"},
            "resource_attributes": {"service.name": "qwen"},
        },
        {
            "trace_id": None, "span_id": None,
            "time_unix_nano": qwen_ns,
            "observed_time_unix_nano": qwen_ns,
            "severity_text": "INFO", "severity_number": 9, "body": "",
            "attributes": {"event.name": "gemini_cli.api_request"},
            "resource_attributes": {"service.name": "gemini-cli"},
        },
    ])

    with sqlite3.connect(db.db_path) as conn:
        qwen_count = conn.execute(
            """
            SELECT count(*) FROM logs
            WHERE date(time_unix_nano / 1000000000, 'unixepoch') = '2023-11-14'
              AND json_extract(resource_attributes, '$."service.name"') = 'qwen'
              AND json_extract(attributes, '$."event.name"') = 'qwen-code.api_request'
            """
        ).fetchone()[0]

        gemini_count = conn.execute(
            """
            SELECT count(*) FROM logs
            WHERE date(time_unix_nano / 1000000000, 'unixepoch') = '2023-11-14'
              AND json_extract(resource_attributes, '$."service.name"') = 'gemini-cli'
              AND json_extract(attributes, '$."event.name"') = 'gemini_cli.api_request'
            """
        ).fetchone()[0]

    assert qwen_count == 2
    assert gemini_count == 1
