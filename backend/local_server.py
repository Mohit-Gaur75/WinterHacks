"""Lightweight local HTTP server wrapping api_handler.py for free local dev & demos.

Automatically uses LocalStack if LOCALSTACK_ENDPOINT / DYNAMODB_ENDPOINT is set,
or falls back to an in-process moto AWS mock so the full stack runs with $0 and zero setup.
"""

from __future__ import annotations

import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import boto3

from backend.api_handler import lambda_handler
from backend.db import FrostWatchDB
from backend.notifier import FrostNotifier


class _LocalApiHandler(BaseHTTPRequestHandler):
    db: FrostWatchDB
    notifier: FrostNotifier

    def _dispatch(self, method: str) -> None:
        parsed = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(parsed.query).items() if v}
        length = int(self.headers.get("Content-Length", "0") or 0)
        body = self.rfile.read(length).decode("utf-8") if length > 0 else ""

        resp = lambda_handler(
            {
                "httpMethod": method,
                "path": parsed.path,
                "queryStringParameters": query,
                "body": body,
            },
            db=self.db,
            notifier=self.notifier,
        )
        self.send_response(resp["statusCode"])
        for k, v in resp.get("headers", {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(resp["body"].encode("utf-8"))

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_DELETE(self) -> None:
        self._dispatch("DELETE")

    def do_OPTIONS(self) -> None:
        self._dispatch("OPTIONS")


def _init_backends() -> tuple[FrostWatchDB, FrostNotifier, object | None]:
    endpoint = os.getenv("DYNAMODB_ENDPOINT") or os.getenv("LOCALSTACK_ENDPOINT")
    region = os.getenv("AWS_REGION", "ap-south-1")

    if endpoint:
        db = FrostWatchDB(endpoint_url=endpoint, region_name=region)
        db.ensure_tables()
        sns = boto3.client(
            "sns",
            endpoint_url=endpoint,
            region_name=region,
            aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "test"),
            aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "test"),
        )
        topic_arn = os.getenv("ALERT_TOPIC_ARN") or sns.create_topic(Name="FrostWatchAlertsTopic")["TopicArn"]
        notifier = FrostNotifier(topic_arn=topic_arn, endpoint_url=endpoint, region_name=region)
        return db, notifier, None

    # Zero-config in-process AWS mock (DynamoDB + SNS) for instant local demo
    from moto import mock_aws

    os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
    os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")
    os.environ.setdefault("AWS_DEFAULT_REGION", region)

    mock = mock_aws()
    mock.start()
    db = FrostWatchDB(region_name=region)
    db.ensure_tables()
    sns = boto3.client("sns", region_name=region)
    topic_arn = sns.create_topic(Name="FrostWatchAlertsTopic")["TopicArn"]
    notifier = FrostNotifier(topic_arn=topic_arn, region_name=region)

    # Seed one sample North India plot so the dashboard has data ready on load
    if not db.list_plots():
        db.create_plot(
            {
                "ownerId": "demo-farmer",
                "farmerName": "Harpreet Singh",
                "cropType": "potato",
                "locationName": "Ludhiana, Punjab",
                "lat": 30.9010,
                "lon": 75.8573,
                "contact": "harpreet@example.com",
                "language": "hi",
            }
        )

    return db, notifier, mock


def run_server(port: int = 8000) -> None:
    db, notifier, mock = _init_backends()
    _LocalApiHandler.db = db
    _LocalApiHandler.notifier = notifier
    server = HTTPServer(("0.0.0.0", port), _LocalApiHandler)
    mode = "LocalStack" if (os.getenv("DYNAMODB_ENDPOINT") or os.getenv("LOCALSTACK_ENDPOINT")) else "In-Process AWS Mock"
    print(f"FrostWatch local API ({mode}) listening on http://localhost:{port}")
    try:
        server.serve_forever()
    finally:
        if mock is not None:
            mock.stop()


if __name__ == "__main__":
    run_server(int(os.getenv("PORT", "8000")))
