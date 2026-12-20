"""Autonomous FrostWatch Agent built with AWS Strands Agents (100% free-tier compatible)."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any

from strands import tool

from backend.db import FrostWatchDB
from backend.frost_math import assess_overnight_window
from backend.notifier import FrostNotifier
from backend.weather_client import fetch_overnight_forecast, generate_simulated_cold_wave

IST = timezone(timedelta(hours=5, minutes=30))


@tool
def get_plot_weather_tool(lat: float, lon: float, simulated: bool = False) -> list[dict[str, Any]]:
    """Fetch the 12-hour overnight weather forecast or generate a simulated cold wave."""
    if simulated:
        return generate_simulated_cold_wave()
    return fetch_overnight_forecast(lat=lat, lon=lon, hours=12)


@tool
def assess_frost_window_tool(
    hourly_points: list[dict[str, Any]],
    crop_type: str,
    growth_stage: str = "vegetative",
) -> dict[str, Any]:
    """Score each overnight hour for radiation/advection frost risk and find the peak risk hour."""
    return assess_overnight_window(hourly_points, crop_type=crop_type, growth_stage=growth_stage)


def _try_strands_llm_summary(plot: dict[str, Any], peak: dict[str, Any], decision: str) -> str | None:
    """Optionally enrich the reasoning summary using a free local Ollama model via Strands Agents."""
    if os.getenv("STRANDS_USE_OLLAMA", "").lower() not in {"1", "true", "yes"}:
        return None
    try:
        from strands import Agent
        from strands.models.ollama import OllamaModel

        model = OllamaModel(
            host=os.getenv("OLLAMA_HOST", "http://localhost:11434"),
            model_id=os.getenv("OLLAMA_MODEL", "llama3.2"),
        )
        agent = Agent(
            model=model,
            tools=[get_plot_weather_tool, assess_frost_window_tool],
            system_prompt=(
                "You are FrostWatch, an agricultural frost-action advisor for North Indian farmers. "
                "Summarize the frost decision in 2 concise sentences."
            ),
        )
        prompt = (
            f"Plot: {plot.get('locationName')} ({plot.get('cropType')}). "
            f"Peak risk: {peak['riskScore']}/100 ({peak['severity']}) at {peak['time']}, "
            f"Temp {peak['tempC']}C, DewPoint {peak['dewPointC']}C, Wind {peak['windKmh']} km/h. "
            f"Decision: {decision}."
        )
        return str(agent(prompt)).strip()
    except Exception:
        return None


def _build_deterministic_summary(plot: dict[str, Any], peak: dict[str, Any], decision: str) -> str:
    """Produce a clear, auditable agent reasoning summary without paid LLM calls."""
    loc = plot.get("locationName", "Plot")
    crop = peak.get("cropName", plot.get("cropType", "crop"))
    score = peak["riskScore"]
    sev = peak["severity"]
    temp = peak["tempC"]
    dew = peak["dewPointC"]
    wind = peak["windKmh"]
    peak_time = peak.get("time", "tonight")

    if decision == "NO_ACTION_NEEDED":
        return (
            f"Checked 12h overnight forecast for {loc} ({crop}). "
            f"Peak frost risk is {score}/100 ({sev}) at {peak_time} "
            f"(Temp {temp:.1f}C, Dew {dew:.1f}C, Wind {wind:.1f} km/h). No intervention required."
        )
    if decision == "SKIPPED_ALREADY_ALERTED":
        return (
            f"Detected {sev} frost risk ({score}/100 at {peak_time}) for {loc} ({crop}), "
            f"but an alert was already dispatched for this date. Skipped duplicate notification."
        )
    return (
        f"Detected {sev} {peak['frostType']} risk ({score}/100) for {loc} ({crop}) peaking at {peak_time} "
        f"(Temp {temp:.1f}C, Dew {dew:.1f}C, Wind {wind:.1f} km/h). "
        f"Dispatched bilingual mitigation alert."
    )


def evaluate_plot(
    plot: dict[str, Any],
    db: FrostWatchDB,
    notifier: FrostNotifier | None = None,
    simulated: bool = False,
    force_alert: bool = False,
) -> dict[str, Any]:
    """Run the autonomous FrostWatch Strands tool pipeline for a single farm plot."""
    hourly_points = get_plot_weather_tool(
        lat=float(plot["lat"]),
        lon=float(plot["lon"]),
        simulated=simulated,
    )
    assessed = assess_frost_window_tool(
        hourly_points=hourly_points,
        crop_type=plot.get("cropType", "potato"),
        growth_stage=plot.get("growthStage", "vegetative"),
    )
    peak = assessed["peak"]

    now_ist = datetime.now(IST)
    date_key = str(peak.get("time", now_ist.strftime("%Y-%m-%d")))[:10]

    severity = peak["severity"]
    delivery: dict[str, Any] | None = None

    if severity == "LOW":
        decision = "NO_ACTION_NEEDED"
    elif not force_alert and db.has_alert_for_date(plot["plotId"], date_key, severity=severity):
        decision = "SKIPPED_ALREADY_ALERTED"
    else:
        decision = "ALERT_SENT"
        active_notifier = notifier or FrostNotifier()
        delivery = active_notifier.send_alert(plot, peak, simulated=simulated)
        summary = _try_strands_llm_summary(plot, peak, decision) or _build_deterministic_summary(
            plot, peak, decision
        )
        db.record_alert(
            {
                "plotId": plot["plotId"],
                "ownerId": plot.get("ownerId", "public"),
                "dateKey": date_key,
                "locationName": plot.get("locationName", ""),
                "cropType": plot.get("cropType", "potato"),
                "riskScore": peak["riskScore"],
                "severity": severity,
                "frostType": peak["frostType"],
                "minTempC": peak["tempC"],
                "dewPointC": peak["dewPointC"],
                "windKmh": peak["windKmh"],
                "actionsEn": peak["actionsEn"],
                "actionsHi": peak["actionsHi"],
                "agentSummary": summary,
                "simulated": simulated,
                "deliveryStatus": delivery.get("sns", "LOGGED"),
            }
        )
        return {
            "plotId": plot["plotId"],
            "locationName": plot.get("locationName", ""),
            "cropType": plot.get("cropType", "potato"),
            "simulated": simulated,
            "decision": decision,
            "peak": peak,
            "timeline": assessed["timeline"],
            "agentSummary": summary,
            "delivery": delivery,
        }

    summary = _try_strands_llm_summary(plot, peak, decision) or _build_deterministic_summary(
        plot, peak, decision
    )
    return {
        "plotId": plot["plotId"],
        "locationName": plot.get("locationName", ""),
        "cropType": plot.get("cropType", "potato"),
        "simulated": simulated,
        "decision": decision,
        "peak": peak,
        "timeline": assessed["timeline"],
        "agentSummary": summary,
        "delivery": delivery,
    }
