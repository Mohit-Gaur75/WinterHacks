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
