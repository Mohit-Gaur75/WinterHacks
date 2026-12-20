"""AWS Lambda API Gateway handler for FrostWatch (also used by local_server.py)."""

from __future__ import annotations

import json
from typing import Any

from backend.db import FrostWatchDB
from backend.frost_agent import evaluate_plot
from backend.frost_math import assess_overnight_window
from backend.monitor_handler import lambda_handler as run_monitor_batch
from backend.notifier import FrostNotifier
from backend.weather_client import fetch_overnight_forecast

DISTRICT_PRESETS = [
    {"locationName": "Ludhiana, Punjab", "lat": 30.9010, "lon": 75.8573, "defaultCrop": "potato"},
    {"locationName": "Agra, Uttar Pradesh", "lat": 27.1767, "lon": 78.0081, "defaultCrop": "potato"},
    {"locationName": "Karnal, Haryana", "lat": 29.6857, "lon": 76.9905, "defaultCrop": "wheat"},
    {"locationName": "Sikar, Rajasthan", "lat": 27.6094, "lon": 75.1398, "defaultCrop": "mustard"},
    {"locationName": "Nalanda, Bihar", "lat": 25.1357, "lon": 85.4430, "defaultCrop": "peas"},
    {"locationName": "Meerut, Uttar Pradesh", "lat": 28.9845, "lon": 77.7064, "defaultCrop": "mustard"},
]

CORS_HEADERS = {
    "Content-Type": "application/json",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET,POST,DELETE,OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type,Authorization,X-Owner-Id",
}


def _response(status_code: int, body: Any) -> dict[str, Any]:
    return {
        "statusCode": status_code,
        "headers": CORS_HEADERS,
        "body": json.dumps(body, ensure_ascii=False),
    }


def _parse_body(event: dict[str, Any]) -> dict[str, Any]:
    raw = event.get("body")
    if not raw:
        return {}
    if isinstance(raw, dict):
        return raw
    return json.loads(raw)


def _get_owner_id(event: dict[str, Any], body: dict[str, Any] | None = None) -> str | None:
    query = event.get("queryStringParameters") or {}
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    val = query.get("ownerId") or (body or {}).get("ownerId") or headers.get("x-owner-id")
    return str(val).strip() if val else None


def lambda_handler(
    event: dict[str, Any],
    context: Any = None,
    db: FrostWatchDB | None = None,
    notifier: FrostNotifier | None = None,
) -> dict[str, Any]:
    """Handle API Gateway proxy requests for /plots, /alerts, /simulate, /presets, /forecast."""
    method = (event.get("httpMethod") or "GET").upper()
    path = (event.get("path") or "/").rstrip("/") or "/"

    if method == "OPTIONS":
        return _response(200, {"ok": True})

    active_db = db or FrostWatchDB()
    active_notifier = notifier or FrostNotifier()
    query = event.get("queryStringParameters") or {}

    try:
        if method == "GET" and path == "/presets":
            return _response(200, {"presets": DISTRICT_PRESETS})

        if method == "GET" and path == "/plots":
            owner_id = _get_owner_id(event)
            return _response(200, {"plots": active_db.list_plots(owner_id=owner_id)})

        if method == "POST" and path == "/plots":
            body = _parse_body(event)
            required = ("farmerName", "cropType", "locationName", "lat", "lon")
            missing = [k for k in required if body.get(k) in (None, "")]
            if missing:
                return _response(400, {"error": f"Missing required fields: {', '.join(missing)}"})
            owner_id = _get_owner_id(event, body)
            if owner_id:
                body["ownerId"] = owner_id
            plot = active_db.create_plot(body)
            return _response(201, {"plot": plot})

        if method == "GET" and path == "/alerts":
            plot_id = query.get("plotId")
            owner_id = _get_owner_id(event)
            return _response(200, {"alerts": active_db.list_alerts(plot_id=plot_id, owner_id=owner_id)})

        if method == "GET" and path == "/forecast":
            plot_id = query.get("plotId")
            if not plot_id:
                return _response(400, {"error": "plotId query parameter is required"})
            plot = active_db.get_plot(plot_id)
            if not plot:
                return _response(404, {"error": "Plot not found"})
            owner_id = _get_owner_id(event)
            if owner_id and plot.get("ownerId") != owner_id:
                return _response(403, {"error": "Forbidden: this plot belongs to another user"})
            points = fetch_overnight_forecast(float(plot["lat"]), float(plot["lon"]), hours=12)
            assessed = assess_overnight_window(
                points,
                crop_type=plot.get("cropType", "potato"),
                growth_stage=plot.get("growthStage", "vegetative"),
            )
            return _response(200, {"plot": plot, **assessed})

        if method == "POST" and path == "/simulate":
            body = _parse_body(event)
            plot_id = body.get("plotId")
            if not plot_id:
                return _response(400, {"error": "plotId is required"})
            plot = active_db.get_plot(plot_id)
            if not plot:
                return _response(404, {"error": "Plot not found"})
            owner_id = _get_owner_id(event, body)
            if owner_id and plot.get("ownerId") != owner_id:
                return _response(403, {"error": "Forbidden: this plot belongs to another user"})
            result = evaluate_plot(
                plot=plot,
                db=active_db,
                notifier=active_notifier,
                simulated=True,
                force_alert=bool(body.get("forceAlert", True)),
            )
            return _response(200, result)

        if method == "GET" and path == "/monitor/status":
            return _response(
                200,
                {
                    "active": True,
                    "mode": "eventbridge-schedule",
                    "lastRunAt": None,
                    "checked": 0,
                    "alertsSent": 0,
                },
            )

        if method == "POST" and path == "/monitor":
            body = _parse_body(event)
            owner_id = _get_owner_id(event, body)
            summary = run_monitor_batch(
                {"simulated": bool(body.get("simulated", False)), "ownerId": owner_id},
                db=active_db,
                notifier=active_notifier,
            )
            return _response(200, summary)

        if method == "DELETE" and path == "/plots":
            plot_id = query.get("plotId")
            if not plot_id:
                return _response(400, {"error": "plotId query parameter is required"})
            owner_id = _get_owner_id(event)
            deleted = active_db.delete_plot(plot_id, owner_id=owner_id)
            if not deleted:
                return _response(404, {"error": "Plot not found"})
            return _response(200, {"deleted": True, "plotId": plot_id})

        return _response(404, {"error": f"Route not found: {method} {path}"})
    except PermissionError as exc:
        return _response(403, {"error": str(exc)})
    except json.JSONDecodeError:
        return _response(400, {"error": "Invalid JSON body"})
    except Exception as exc:
        return _response(500, {"error": str(exc)})
