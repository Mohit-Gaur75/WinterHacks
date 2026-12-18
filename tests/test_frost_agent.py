"""Tests for the FrostWatch AWS Strands Agent evaluation pipeline."""

from __future__ import annotations

import os
from unittest.mock import patch

import boto3
from moto import mock_aws

from backend.db import FrostWatchDB
from backend.frost_agent import evaluate_plot
from backend.notifier import FrostNotifier


@mock_aws
def test_evaluate_plot_simulated_cold_wave_sends_once_then_deduplicates(monkeypatch):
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

    plot = db.create_plot(
        {
            "farmerName": "Ramesh Kumar",
            "cropType": "potato",
            "locationName": "Agra, UP",
            "lat": 27.1767,
            "lon": 78.0081,
            "contact": "ramesh@example.com",
        }
    )

    first = evaluate_plot(plot, db=db, notifier=notifier, simulated=True)
    assert first["decision"] == "ALERT_SENT"
    assert first["peak"]["severity"] == "CRITICAL"
    assert first["delivery"]["sns"].startswith("SENT:")
    assert "Dispatched bilingual mitigation alert" in first["agentSummary"]

    # Second run on the same date without force_alert should deduplicate
    second = evaluate_plot(plot, db=db, notifier=notifier, simulated=True)
    assert second["decision"] == "SKIPPED_ALREADY_ALERTED"
    assert second["delivery"] is None
    assert len(db.list_alerts(plot_id=plot["plotId"])) == 1


@mock_aws
def test_evaluate_plot_safe_weather_takes_no_action(monkeypatch):
    monkeypatch.delenv("DYNAMODB_ENDPOINT", raising=False)
    monkeypatch.delenv("LOCALSTACK_ENDPOINT", raising=False)
    os.environ["AWS_ACCESS_KEY_ID"] = "testing"
    os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"

    db = FrostWatchDB(region_name="ap-south-1")
    db.ensure_tables()
    notifier = FrostNotifier(region_name="ap-south-1")

    plot = db.create_plot(
        {
            "farmerName": "Sita Devi",
            "cropType": "wheat",
            "locationName": "Jaipur, Rajasthan",
            "lat": 26.9124,
            "lon": 75.7873,
        }
    )

    warm_points = [
        {
            "time": "2026-12-18T22:00",
            "tempC": 15.0,
            "dewPointC": 9.0,
            "windKmh": 10.0,
            "cloudCoverPct": 40.0,
        }
    ]
    with patch("backend.frost_agent.fetch_overnight_forecast", return_value=warm_points):
        res = evaluate_plot(plot, db=db, notifier=notifier, simulated=False)

    assert res["decision"] == "NO_ACTION_NEEDED"
    assert res["peak"]["severity"] == "LOW"
    assert len(db.list_alerts(plot_id=plot["plotId"])) == 0
