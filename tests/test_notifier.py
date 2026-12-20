"""Tests for the free multi-channel frost alert notifier."""

from __future__ import annotations

import os
from unittest.mock import MagicMock, patch

import boto3
from moto import mock_aws

from backend.notifier import FrostNotifier, format_bilingual_alert


SAMPLE_PLOT = {
    "plotId": "plot-1",
    "farmerName": "Harpreet Singh",
    "cropType": "potato",
    "locationName": "Ludhiana, Punjab",
}

SAMPLE_ASSESSMENT = {
    "cropName": "Potato (आलू)",
    "severity": "CRITICAL",
    "riskScore": 95,
    "tempC": 0.6,
    "dewPointC": -0.5,
    "windKmh": 1.5,
    "actionsEn": ["Apply light evening irrigation before 8:00 PM."],
    "actionsHi": ["रात 8 बजे से पहले हल्की सिंचाई करें।"],
}


def test_format_bilingual_alert_includes_sim_tag_and_languages():
    msg = format_bilingual_alert(SAMPLE_PLOT, SAMPLE_ASSESSMENT, simulated=True)
    assert "[SIMULATED COLD WAVE]" in msg
    assert "Ludhiana, Punjab" in msg
    assert "95/100" in msg
    assert "Apply light evening irrigation" in msg
    assert "रात 8 बजे से पहले हल्की सिंचाई करें।" in msg


@mock_aws
def test_notifier_publishes_to_sns_and_ntfy(monkeypatch):
    monkeypatch.delenv("SNS_ENDPOINT", raising=False)
    monkeypatch.delenv("LOCALSTACK_ENDPOINT", raising=False)
    os.environ["AWS_ACCESS_KEY_ID"] = "testing"
    os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"

    sns = boto3.client("sns", region_name="ap-south-1")
    topic_arn = sns.create_topic(Name="FrostWatchAlertsTopic")["TopicArn"]

    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None

    with patch("backend.notifier.requests.post", return_value=mock_resp) as mock_post:
        notifier = FrostNotifier(
            topic_arn=topic_arn,
            region_name="ap-south-1",
            ntfy_topic="frostwatch-demo-test",
        )
        res = notifier.send_alert(SAMPLE_PLOT, SAMPLE_ASSESSMENT, simulated=True)

    assert res["sns"].startswith("SENT:")
    assert res["ntfy"] == "SENT:frostwatch-demo-test"
    mock_post.assert_called_once()
    call_url = mock_post.call_args[0][0]
    assert call_url == "https://ntfy.sh/frostwatch-demo-test"


@mock_aws
def test_notifier_routes_to_per_plot_ntfy_contact(monkeypatch):
    monkeypatch.delenv("SNS_ENDPOINT", raising=False)
    monkeypatch.delenv("LOCALSTACK_ENDPOINT", raising=False)
    os.environ["AWS_ACCESS_KEY_ID"] = "testing"
    os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"

    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None

    plot_with_ntfy = {**SAMPLE_PLOT, "contact": "ntfy:ramesh-agra-farm"}
    with patch("backend.notifier.requests.post", return_value=mock_resp) as mock_post:
        notifier = FrostNotifier(region_name="ap-south-1")
        res = notifier.send_alert(plot_with_ntfy, SAMPLE_ASSESSMENT)

    assert res["ntfy"] == "SENT:ramesh-agra-farm"
    assert mock_post.call_args[0][0] == "https://ntfy.sh/ramesh-agra-farm"
