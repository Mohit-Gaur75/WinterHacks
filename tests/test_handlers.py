"""Tests for API Gateway handler and EventBridge monitor handler."""

from __future__ import annotations

import json
import os
from unittest.mock import patch

import boto3
from moto import mock_aws

from backend.api_handler import lambda_handler as api_handler
from backend.db import FrostWatchDB
from backend.monitor_handler import lambda_handler as monitor_handler
from backend.notifier import FrostNotifier


def _setup_aws(monkeypatch):
    monkeypatch.delenv("DYNAMODB_ENDPOINT", raising=False)
    monkeypatch.delenv("SNS_ENDPOINT", raising=False)
    monkeypatch.delenv("LOCALSTACK_ENDPOINT", raising=False)
    os.environ["AWS_ACCESS_KEY_ID"] = "testing"
    os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"

    db = FrostWatchDB(region_name="ap-south-1")
    db.ensure_tables()
    sns = boto3.client("sns", region_name="ap-south-1")
    topic_arn = sns.create_topic(Name="FrostWatchAlertsTopic")["TopicArn"]
    notifier = FrostNotifier(topic_arn=topic_arn, region_name="ap-south-1")
    return db, notifier


@mock_aws
def test_api_plots_presets_and_simulate_flow(monkeypatch):
    db, notifier = _setup_aws(monkeypatch)

    # 1. Presets
    presets_resp = api_handler({"httpMethod": "GET", "path": "/presets"}, db=db, notifier=notifier)
    assert presets_resp["statusCode"] == 200
    assert len(json.loads(presets_resp["body"])["presets"]) >= 4

    # 2. Validation error on missing fields
    bad_resp = api_handler(
        {"httpMethod": "POST", "path": "/plots", "body": json.dumps({"farmerName": "A"})},
        db=db,
        notifier=notifier,
    )
    assert bad_resp["statusCode"] == 400

    # 3. Create plot
    create_resp = api_handler(
        {
            "httpMethod": "POST",
            "path": "/plots",
            "body": json.dumps(
                {
                    "farmerName": "Gurpreet Singh",
                    "cropType": "potato",
                    "locationName": "Ludhiana, Punjab",
                    "lat": 30.901,
                    "lon": 75.8573,
                    "contact": "gurpreet@example.com",
                }
            ),
        },
        db=db,
        notifier=notifier,
    )
    assert create_resp["statusCode"] == 201
    plot_id = json.loads(create_resp["body"])["plot"]["plotId"]

    # 4. Simulate Cold Wave
    sim_resp = api_handler(
        {"httpMethod": "POST", "path": "/simulate", "body": json.dumps({"plotId": plot_id})},
        db=db,
        notifier=notifier,
    )
    assert sim_resp["statusCode"] == 200
    sim_body = json.loads(sim_resp["body"])
    assert sim_body["decision"] == "ALERT_SENT"
    assert sim_body["peak"]["severity"] == "CRITICAL"

    # 5. Alerts feed
    alerts_resp = api_handler(
        {"httpMethod": "GET", "path": "/alerts", "queryStringParameters": {"plotId": plot_id}},
        db=db,
        notifier=notifier,
    )
    assert alerts_resp["statusCode"] == 200
    assert len(json.loads(alerts_resp["body"])["alerts"]) == 1

    # 6. Monitor batch endpoint (deduplicates already-alerted plot)
    mon_resp = api_handler(
        {"httpMethod": "POST", "path": "/monitor", "body": json.dumps({"simulated": True})},
        db=db,
        notifier=notifier,
    )
    assert mon_resp["statusCode"] == 200
    assert json.loads(mon_resp["body"])["skippedDuplicate"] == 1

    # 7. Delete plot
    del_resp = api_handler(
        {"httpMethod": "DELETE", "path": "/plots", "queryStringParameters": {"plotId": plot_id}},
        db=db,
        notifier=notifier,
    )
    assert del_resp["statusCode"] == 200
    assert json.loads(del_resp["body"])["deleted"] is True
    assert db.get_plot(plot_id) is None


@mock_aws
def test_monitor_handler_batch_execution(monkeypatch):
    db, notifier = _setup_aws(monkeypatch)
    db.create_plot(
        {
            "farmerName": "Plot One",
            "cropType": "potato",
            "locationName": "Ludhiana, Punjab",
            "lat": 30.901,
            "lon": 75.8573,
        }
    )
    db.create_plot(
        {
            "farmerName": "Plot Two",
            "cropType": "mustard",
            "locationName": "Sikar, Rajasthan",
            "lat": 27.6094,
            "lon": 75.1398,
        }
    )

    summary = monitor_handler({"simulated": True}, db=db, notifier=notifier)
    assert summary["checked"] == 2
    assert summary["alertsSent"] == 2
    assert summary["errors"] == []

    # Second run deduplicates both
    summary2 = monitor_handler({"simulated": True}, db=db, notifier=notifier)
    assert summary2["skippedDuplicate"] == 2
    assert summary2["alertsSent"] == 0


@mock_aws
def test_multi_user_isolation_and_ownership_protection(monkeypatch):
    db, notifier = _setup_aws(monkeypatch)

    # User A creates a plot
    resp_a = api_handler(
        {
            "httpMethod": "POST",
            "path": "/plots",
            "headers": {"X-Owner-Id": "user-a"},
            "body": json.dumps(
                {
                    "farmerName": "User A",
                    "cropType": "potato",
                    "locationName": "Ludhiana, Punjab",
                    "lat": 30.901,
                    "lon": 75.8573,
                }
            ),
        },
        db=db,
        notifier=notifier,
    )
    plot_a = json.loads(resp_a["body"])["plot"]["plotId"]

    # User B creates a plot
    resp_b = api_handler(
        {
            "httpMethod": "POST",
            "path": "/plots",
            "headers": {"X-Owner-Id": "user-b"},
            "body": json.dumps(
                {
                    "farmerName": "User B",
                    "cropType": "mustard",
                    "locationName": "Agra, UP",
                    "lat": 27.1767,
                    "lon": 78.0081,
                }
            ),
        },
        db=db,
        notifier=notifier,
    )
    plot_b = json.loads(resp_b["body"])["plot"]["plotId"]

    # Each user only sees their own plot
    plots_a = json.loads(
        api_handler({"httpMethod": "GET", "path": "/plots", "headers": {"X-Owner-Id": "user-a"}}, db=db, notifier=notifier)["body"]
    )["plots"]
    plots_b = json.loads(
        api_handler({"httpMethod": "GET", "path": "/plots", "headers": {"X-Owner-Id": "user-b"}}, db=db, notifier=notifier)["body"]
    )["plots"]
    assert [p["plotId"] for p in plots_a] == [plot_a]
    assert [p["plotId"] for p in plots_b] == [plot_b]

    # User B cannot simulate or delete User A's plot (403 Forbidden)
    sim_forbidden = api_handler(
        {
            "httpMethod": "POST",
            "path": "/simulate",
            "headers": {"X-Owner-Id": "user-b"},
            "body": json.dumps({"plotId": plot_a}),
        },
        db=db,
        notifier=notifier,
    )
    assert sim_forbidden["statusCode"] == 403

    del_forbidden = api_handler(
        {
            "httpMethod": "DELETE",
            "path": "/plots",
            "headers": {"X-Owner-Id": "user-b"},
            "queryStringParameters": {"plotId": plot_a},
        },
        db=db,
        notifier=notifier,
    )
    assert del_forbidden["statusCode"] == 403

    # User A simulates their own plot; User B's alert feed stays empty
    sim_ok = api_handler(
        {
            "httpMethod": "POST",
            "path": "/simulate",
            "headers": {"X-Owner-Id": "user-a"},
            "body": json.dumps({"plotId": plot_a}),
        },
        db=db,
        notifier=notifier,
    )
    assert sim_ok["statusCode"] == 200

    alerts_a = json.loads(
        api_handler({"httpMethod": "GET", "path": "/alerts", "headers": {"X-Owner-Id": "user-a"}}, db=db, notifier=notifier)["body"]
    )["alerts"]
    alerts_b = json.loads(
        api_handler({"httpMethod": "GET", "path": "/alerts", "headers": {"X-Owner-Id": "user-b"}}, db=db, notifier=notifier)["body"]
    )["alerts"]
    assert len(alerts_a) == 1
    assert len(alerts_b) == 0


@mock_aws
def test_monitor_status_endpoint(monkeypatch):
    db, notifier = _setup_aws(monkeypatch)
    resp = api_handler({"httpMethod": "GET", "path": "/monitor/status"}, db=db, notifier=notifier)
    assert resp["statusCode"] == 200
    body = json.loads(resp["body"])
    assert body["active"] is True
