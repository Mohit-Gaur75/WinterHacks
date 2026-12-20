"""Part 1 tests: frost risk math, weather client, and DynamoDB repository."""

from __future__ import annotations

import os

import pytest
from moto import mock_aws

from backend.db import FrostWatchDB
from backend.frost_math import assess_overnight_window, compute_frost_risk
from backend.weather_client import fetch_overnight_forecast, generate_simulated_cold_wave


def test_critical_radiation_frost_potato():
    res = compute_frost_risk(
        temp_c=1.0,
        dew_point_c=0.0,
        wind_kmh=2.0,
        cloud_cover_pct=5.0,
        crop_type="potato",
    )
    assert res["severity"] == "CRITICAL"
    assert res["frostType"] == "RADIATION_FROST"
    assert res["riskScore"] >= 80
    assert len(res["actionsEn"]) >= 2
    assert len(res["actionsHi"]) >= 2


def test_safe_warm_night_low_risk():
    res = compute_frost_risk(
        temp_c=14.0,
        dew_point_c=8.0,
        wind_kmh=10.0,
        cloud_cover_pct=60.0,
        crop_type="potato",
    )
    assert res["severity"] == "LOW"
    assert res["frostType"] == "NONE"
    assert res["riskScore"] < 40


def test_crop_sensitivity_potato_vs_wheat():
    potato = compute_frost_risk(1.8, 0.5, 2.5, 10.0, "potato")
    wheat = compute_frost_risk(1.8, 0.5, 2.5, 10.0, "wheat")
    assert potato["riskScore"] > wheat["riskScore"]


def test_growth_stage_sensitivity_flowering_higher_risk():
    veg = compute_frost_risk(4.5, 2.0, 3.0, 15.0, "mustard", growth_stage="vegetative")
    flw = compute_frost_risk(4.5, 2.0, 3.0, 15.0, "mustard", growth_stage="flowering")
    assert flw["riskScore"] > veg["riskScore"]


def test_simulated_cold_wave_triggers_critical_peak():
    curve = generate_simulated_cold_wave()
    assert len(curve) == 12
    assessed = assess_overnight_window(curve, crop_type="potato")
    assert assessed["peak"]["severity"] == "CRITICAL"
    assert assessed["peak"]["tempC"] <= 1.0
    assert len(assessed["timeline"]) == 12


def test_open_meteo_live_fetch_ludhiana():
    points = fetch_overnight_forecast(lat=30.9010, lon=75.8573, hours=12)
    assert len(points) > 0
    first = points[0]
    for key in ("time", "tempC", "dewPointC", "windKmh", "cloudCoverPct"):
        assert key in first


@mock_aws
def test_dynamodb_plots_and_alerts_idempotency(monkeypatch):
    monkeypatch.delenv("DYNAMODB_ENDPOINT", raising=False)
    monkeypatch.delenv("LOCALSTACK_ENDPOINT", raising=False)
    os.environ["AWS_ACCESS_KEY_ID"] = "testing"
    os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"

    db = FrostWatchDB(region_name="ap-south-1")
    db.ensure_tables()

    plot = db.create_plot(
        {
            "farmerName": "Harpreet Singh",
            "cropType": "potato",
            "locationName": "Ludhiana, Punjab",
            "lat": 30.901,
            "lon": 75.8573,
            "contact": "harpreet@example.com",
            "language": "hi",
        }
    )
    assert plot["plotId"]
    plots = db.list_plots()
    assert len(plots) == 1
    assert plots[0]["farmerName"] == "Harpreet Singh"
    assert isinstance(plots[0]["lat"], float)

    fetched = db.get_plot(plot["plotId"])
    assert fetched is not None
    assert fetched["cropType"] == "potato"

    assert db.has_alert_for_date(plot["plotId"], "2026-12-17") is False

    db.record_alert(
        {
            "plotId": plot["plotId"],
            "dateKey": "2026-12-17",
            "locationName": "Ludhiana, Punjab",
            "cropType": "potato",
            "riskScore": 92,
            "severity": "CRITICAL",
            "minTempC": 0.6,
            "dewPointC": -0.5,
            "windKmh": 1.5,
            "actionsEn": ["Apply light evening irrigation."],
            "actionsHi": ["शाम को हल्की सिंचाई करें।"],
            "simulated": True,
        }
    )

    assert db.has_alert_for_date(plot["plotId"], "2026-12-17") is True
    assert db.has_alert_for_date(plot["plotId"], "2026-12-17", severity="CRITICAL") is True
    assert db.has_alert_for_date(plot["plotId"], "2026-12-18") is False

    alerts = db.list_alerts(plot_id=plot["plotId"])
    assert len(alerts) == 1
    assert alerts[0]["riskScore"] == 92
