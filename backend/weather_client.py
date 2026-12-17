"""Free weather telemetry client using Open-Meteo (no API key) + Cold-Wave simulator."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import requests

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
IST = timezone(timedelta(hours=5, minutes=30))


def fetch_overnight_forecast(
    lat: float,
    lon: float,
    hours: int = 12,
    timeout_s: int = 10,
) -> list[dict[str, Any]]:
    """Fetch upcoming hourly forecast from Open-Meteo for the given coordinates."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "temperature_2m,dew_point_2m,wind_speed_10m,cloud_cover",
        "timezone": "Asia/Kolkata",
        "forecast_days": 2,
    }
    resp = requests.get(OPEN_METEO_URL, params=params, timeout=timeout_s)
    resp.raise_for_status()
    data = resp.json()

    hourly = data.get("hourly", {})
    times = hourly.get("time", [])
    temps = hourly.get("temperature_2m", [])
    dews = hourly.get("dew_point_2m", [])
    winds = hourly.get("wind_speed_10m", [])
    clouds = hourly.get("cloud_cover", [])

    now_ist = datetime.now(IST).replace(minute=0, second=0, microsecond=0)
    points: list[dict[str, Any]] = []

    for idx, t_str in enumerate(times):
        dt = datetime.fromisoformat(t_str).replace(tzinfo=IST)
        if dt < now_ist:
            continue
        points.append(
            {
                "time": t_str,
                "tempC": float(temps[idx]),
                "dewPointC": float(dews[idx]),
                "windKmh": float(winds[idx]),
                "cloudCoverPct": float(clouds[idx]),
            }
        )
        if len(points) >= hours:
            break

    if not points and times:
        # Fallback to first `hours` points if timezone comparison yields empty
        for idx in range(min(hours, len(times))):
            points.append(
                {
                    "time": times[idx],
                    "tempC": float(temps[idx]),
                    "dewPointC": float(dews[idx]),
                    "windKmh": float(winds[idx]),
                    "cloudCoverPct": float(clouds[idx]),
                }
            )

    return points


def generate_simulated_cold_wave(base_date: datetime | None = None) -> list[dict[str, Any]]:
    """Generate a realistic 12-hour North India radiation-frost cold wave curve."""
    start = (base_date or datetime.now(IST)).replace(hour=19, minute=0, second=0, microsecond=0)
    curve = [
        (9.5, 3.0, 5.5, 15),
        (7.2, 2.2, 4.0, 10),
        (5.4, 1.5, 3.2, 10),
        (3.8, 1.0, 2.5, 5),
        (2.4, 0.5, 2.0, 5),
        (1.6, 0.2, 1.8, 5),
        (1.1, -0.2, 1.5, 5),
        (0.8, -0.4, 1.4, 5),   # Peak frost ~2:00 AM
        (0.6, -0.5, 1.5, 8),   # Peak frost ~3:00 AM
        (1.0, -0.2, 2.0, 10),
        (2.5, 0.5, 3.0, 15),
        (5.0, 1.5, 4.5, 20),
    ]
    points: list[dict[str, Any]] = []
    for offset, (temp, dew, wind, cloud) in enumerate(curve):
        dt = start + timedelta(hours=offset)
        points.append(
            {
                "time": dt.strftime("%Y-%m-%dT%H:%M"),
                "tempC": temp,
                "dewPointC": dew,
                "windKmh": wind,
                "cloudCoverPct": cloud,
            }
        )
    return points
