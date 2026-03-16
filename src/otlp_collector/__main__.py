"""CLI entry point: otlp-collector serve [--http-port N] [--grpc-port N]"""

from __future__ import annotations

import argparse
import asyncio

import uvicorn

from otlp_collector import telemetry
from otlp_collector.db import DEFAULT_DB_PATH, OtlpDB
from otlp_collector.server import app


def main() -> None:
    parser = argparse.ArgumentParser(description="OTLP Collector")
    sub = parser.add_subparsers(dest="command")

    serve = sub.add_parser("serve", help="Start the OTLP ingestion server")
    serve.add_argument("--http-port", type=int, default=4318, help="HTTP listen port")
    serve.add_argument("--grpc-port", type=int, default=4317, help="gRPC listen port")

    args = parser.parse_args()

    if args.command == "serve":
        db = OtlpDB(DEFAULT_DB_PATH)
        from otlp_collector import server as _server_mod
        _server_mod._db = db

        http_port: int = args.http_port
        grpc_port: int = args.grpc_port

        async def run() -> None:
            config = uvicorn.Config(app, host="0.0.0.0", port=http_port, log_level="info")
            server = uvicorn.Server(config)
            await asyncio.gather(
                server.serve(),
                telemetry.run_grpc_server(db, port=grpc_port),
            )

        print(f"Starting OTLP collector — HTTP :{http_port}, gRPC :{grpc_port}")
        print(f"Database: {DEFAULT_DB_PATH}")
        asyncio.run(run())
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
