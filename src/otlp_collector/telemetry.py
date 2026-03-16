"""OTLP signal parsing: protobuf deserialization and DB insertion.

Handles all three OTLP signal types — traces (spans), metrics, and logs —
via both protobuf binary and JSON-encoded protobuf payloads.
"""

from __future__ import annotations

import base64
from typing import TYPE_CHECKING, Any

import grpc
from opentelemetry.proto.collector.logs.v1 import logs_service_pb2_grpc
from opentelemetry.proto.collector.logs.v1.logs_service_pb2 import (
    ExportLogsServiceRequest,
    ExportLogsServiceResponse,
)
from opentelemetry.proto.collector.metrics.v1 import metrics_service_pb2_grpc
from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import (
    ExportMetricsServiceRequest,
    ExportMetricsServiceResponse,
)
from opentelemetry.proto.collector.trace.v1 import trace_service_pb2_grpc
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
    ExportTraceServiceRequest,
    ExportTraceServiceResponse,
)

if TYPE_CHECKING:
    from otlp_collector.db import OtlpDB


def _parse_attrs(attributes: Any) -> dict[str, str]:
    return {
        a.key: (
            a.value.string_value
            or str(a.value.int_value)
            or str(a.value.double_value)
            or str(a.value)
        )
        for a in attributes
    }


def process_traces(db: OtlpDB, export_request: ExportTraceServiceRequest) -> None:
    spans = []
    for rs in export_request.resource_spans:
        res_attrs = _parse_attrs(rs.resource.attributes)
        for ss in rs.scope_spans:
            for s in ss.spans:
                spans.append({
                    "trace_id": s.trace_id.hex(),
                    "span_id": s.span_id.hex(),
                    "parent_span_id": s.parent_span_id.hex() if s.parent_span_id else None,
                    "name": s.name,
                    "start_time_unix_nano": s.start_time_unix_nano,
                    "end_time_unix_nano": s.end_time_unix_nano,
                    "attributes": _parse_attrs(s.attributes),
                    "events": [
                        {
                            "name": e.name,
                            "time_unix_nano": e.time_unix_nano,
                            "attributes": _parse_attrs(e.attributes),
                        }
                        for e in s.events
                    ],
                    "status_code": s.status.code,
                    "status_message": s.status.message,
                    "resource_attributes": res_attrs,
                })
    if spans:
        db.insert_spans(spans)


def process_metrics(db: OtlpDB, export_request: ExportMetricsServiceRequest) -> None:
    metrics = []
    for rm in export_request.resource_metrics:
        res_attrs = _parse_attrs(rm.resource.attributes)
        for sm in rm.scope_metrics:
            for m in sm.metrics:
                m_info: dict[str, Any] = {
                    "name": m.name,
                    "description": m.description,
                    "unit": m.unit,
                    "resource_attributes": res_attrs,
                }
                points: Any = []
                if m.HasField("gauge"):
                    m_info["type"] = "gauge"
                    points = m.gauge.data_points
                elif m.HasField("sum"):
                    m_info["type"] = "sum"
                    points = m.sum.data_points
                for p in points:
                    pm = m_info.copy()
                    pm.update({
                        "start_time_unix_nano": p.start_time_unix_nano,
                        "time_unix_nano": p.time_unix_nano,
                        "value": p.as_double or float(p.as_int),
                        "attributes": _parse_attrs(p.attributes),
                    })
                    metrics.append(pm)
    if metrics:
        db.insert_metrics(metrics)


def process_logs(db: OtlpDB, export_request: ExportLogsServiceRequest) -> None:
    logs = []
    for rl in export_request.resource_logs:
        res_attrs = _parse_attrs(rl.resource.attributes)
        for sl in rl.scope_logs:
            for lr in sl.log_records:
                logs.append({
                    "trace_id": lr.trace_id.hex() if lr.trace_id else None,
                    "span_id": lr.span_id.hex() if lr.span_id else None,
                    "time_unix_nano": lr.time_unix_nano,
                    "observed_time_unix_nano": lr.observed_time_unix_nano,
                    "severity_text": lr.severity_text,
                    "severity_number": lr.severity_number,
                    "body": str(lr.body.string_value or lr.body),
                    "attributes": _parse_attrs(lr.attributes),
                    "resource_attributes": res_attrs,
                })
    if logs:
        db.insert_logs(logs)


def hex_to_b64(d: Any) -> None:
    """Convert hex-encoded trace/span IDs to base64 for protobuf JSON parsing."""
    if isinstance(d, dict):
        for k, v in d.items():
            if k in ("traceId", "spanId", "parentSpanId") and isinstance(v, str):
                if len(v) in (32, 16) and all(c in "0123456789abcdefABCDEF" for c in v):
                    d[k] = base64.b64encode(bytes.fromhex(v)).decode()
            else:
                hex_to_b64(v)
    elif isinstance(d, list):
        for item in d:
            hex_to_b64(item)


class OTLPServicer(
    trace_service_pb2_grpc.TraceServiceServicer,
    metrics_service_pb2_grpc.MetricsServiceServicer,
    logs_service_pb2_grpc.LogsServiceServicer,
):
    def __init__(self, db: OtlpDB) -> None:
        self.db = db

    async def Export(self, request: Any, context: Any) -> Any:
        if isinstance(request, ExportTraceServiceRequest):
            process_traces(self.db, request)
            return ExportTraceServiceResponse()
        if isinstance(request, ExportMetricsServiceRequest):
            process_metrics(self.db, request)
            return ExportMetricsServiceResponse()
        if isinstance(request, ExportLogsServiceRequest):
            process_logs(self.db, request)
            return ExportLogsServiceResponse()
        return context.abort(grpc.StatusCode.INVALID_ARGUMENT, "Unknown OTLP request type")


async def run_grpc_server(db: OtlpDB, port: int = 4317) -> None:
    server = grpc.aio.server()
    servicer = OTLPServicer(db)
    trace_service_pb2_grpc.add_TraceServiceServicer_to_server(servicer, server)  # type: ignore[no-untyped-call]
    metrics_service_pb2_grpc.add_MetricsServiceServicer_to_server(servicer, server)  # type: ignore[no-untyped-call]
    logs_service_pb2_grpc.add_LogsServiceServicer_to_server(servicer, server)  # type: ignore[no-untyped-call]
    server.add_insecure_port(f"[::]:{port}")
    print(f"OTLP gRPC server listening on port {port}...")
    await server.start()
    await server.wait_for_termination()
