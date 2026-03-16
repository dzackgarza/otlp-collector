"""FastAPI HTTP server for OTLP ingestion.

Endpoints:
    POST /v1/traces   — OTLP Traces (protobuf binary or JSON-encoded protobuf)
    POST /v1/metrics  — OTLP Metrics
    POST /v1/logs     — OTLP Logs
    POST /api/otlp/ingest — Unified endpoint (auto-detects signal type from JSON keys)
"""

from __future__ import annotations

import json

from fastapi import FastAPI, HTTPException, Request, Response
from google.protobuf.json_format import Parse
from opentelemetry.proto.collector.logs.v1.logs_service_pb2 import ExportLogsServiceRequest
from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import (
    ExportMetricsServiceRequest,
)
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

from otlp_collector import telemetry
from otlp_collector.db import DEFAULT_DB_PATH, OtlpDB

app = FastAPI(title="OTLP Collector")

# Initialised in __main__ or via lifespan; may be overridden in tests.
_db: OtlpDB | None = None


def get_db() -> OtlpDB:
    global _db
    if _db is None:
        _db = OtlpDB(DEFAULT_DB_PATH)
    return _db


@app.post("/v1/traces")
async def post_traces(request: Request) -> Response:
    db = get_db()
    content_type = request.headers.get("Content-Type", "")
    try:
        export_request = ExportTraceServiceRequest()
        if "application/x-protobuf" in content_type:
            export_request.ParseFromString(await request.body())
        else:
            data = await request.json()
            telemetry.hex_to_b64(data)
            Parse(json.dumps(data), export_request)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid OTLP Traces: {exc}") from exc
    telemetry.process_traces(db, export_request)
    return Response(status_code=200)


@app.post("/v1/metrics")
async def post_metrics(request: Request) -> Response:
    db = get_db()
    content_type = request.headers.get("Content-Type", "")
    try:
        export_request = ExportMetricsServiceRequest()
        if "application/x-protobuf" in content_type:
            export_request.ParseFromString(await request.body())
        else:
            Parse(json.dumps(await request.json()), export_request)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid OTLP Metrics: {exc}") from exc
    telemetry.process_metrics(db, export_request)
    return Response(status_code=200)


@app.post("/v1/logs")
async def post_logs(request: Request) -> Response:
    db = get_db()
    content_type = request.headers.get("Content-Type", "")
    try:
        export_request = ExportLogsServiceRequest()
        if "application/x-protobuf" in content_type:
            export_request.ParseFromString(await request.body())
        else:
            data = await request.json()
            telemetry.hex_to_b64(data)
            Parse(json.dumps(data), export_request)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid OTLP Logs: {exc}") from exc
    telemetry.process_logs(db, export_request)
    return Response(status_code=200)


@app.post("/api/otlp/ingest")
async def post_otlp_ingest(request: Request) -> Response:
    """Unified endpoint for clients that send to a single path."""
    db = get_db()
    try:
        data = await request.json()
        if "resourceSpans" in data:
            export_request = ExportTraceServiceRequest()
            telemetry.hex_to_b64(data)
            Parse(json.dumps(data), export_request)
            telemetry.process_traces(db, export_request)
        elif "resourceMetrics" in data:
            export_request_m = ExportMetricsServiceRequest()
            Parse(json.dumps(data), export_request_m)
            telemetry.process_metrics(db, export_request_m)
        elif "resourceLogs" in data:
            export_request_l = ExportLogsServiceRequest()
            telemetry.hex_to_b64(data)
            Parse(json.dumps(data), export_request_l)
            telemetry.process_logs(db, export_request_l)
        else:
            return Response(status_code=400)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(status_code=200)
