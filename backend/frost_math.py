"""Meteorological frost-risk scoring engine for North Indian winter crops."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class CropProfile:
    name: str
    critical_temp_c: float
    moderate_temp_c: float
    actions_en: tuple[str, ...]
    actions_hi: tuple[str, ...]


CROP_PROFILES: dict[str, CropProfile] = {
    "potato": CropProfile(
        name="Potato (आलू)",
        critical_temp_c=2.0,
        moderate_temp_c=4.5,
        actions_en=(
            "Apply light evening irrigation (4–5 cm) before 8:00 PM to raise soil thermal mass.",
            "Burn dry crop residue/mulch on the upwind (north-west) field bunds between 2:00–5:00 AM.",
            "Cover young ridges with straw or poly-sheet if feasible.",
        ),
        actions_hi=(
            "रात 8 बजे से पहले हल्की सिंचाई (4–5 सेमी) करें ताकि मिट्टी की गर्मी बनी रहे।",
            "उत्तर-पश्चिम दिशा की मेड़ पर रात 2 से 5 बजे के बीच सूखी घास/पुआल से हल्का धुआं करें।",
            "संभव हो तो नई मेड़ों को पुआल या पॉली-शीट से ढकें।",
        ),
    ),
    "mustard": CropProfile(
        name="Mustard (सरसों)",
        critical_temp_c=1.5,
        moderate_temp_c=4.0,
        actions_en=(
            "Provide light irrigation this evening if soil is dry—especially during flowering/podding.",
            "Use smoke barriers along the north-west boundary before 3:00 AM.",
        ),
        actions_hi=(
            "यदि खेत सूखा है तो आज शाम हल्की सिंचाई करें—विशेषकर फूल व फली अवस्था में।",
            "रात 3 बजे से पहले उत्तर-पश्चिम सीमा पर धुएं की आड़ बनाएं।",
        ),
    ),
    "peas": CropProfile(
        name="Peas (मटर)",
        critical_temp_c=1.8,
        moderate_temp_c=4.2,
        actions_en=(
            "Irrigate lightly before sunset to buffer overnight temperature drop.",
            "Place windbreaks or straw mulch along exposed rows.",
        ),
        actions_hi=(
            "सूर्यास्त से पहले हल्की सिंचाई करें ताकि रात में तापमान गिरने का असर कम हो।",
            "खुली कतारों के किनारे पुआल या हवा-रोक लगाएं।",
        ),
    ),
    "wheat": CropProfile(
        name="Wheat Seedlings (गेहूं)",
        critical_temp_c=0.5,
        moderate_temp_c=3.0,
        actions_en=(
            "Young wheat tolerates light chill, but apply light irrigation if temperature nears 0°C.",
            "Avoid urea top-dressing until the cold-wave spell passes.",
        ),
        actions_hi=(
            "गेहूं हल्की ठंड सह सकता है, पर तापमान 0°C के पास जाने पर हल्की सिंचाई करें।",
            "शीतलहर निकलने तक यूरिया का छिड़काव टालें।",
        ),
    ),
}


STAGE_SENSITIVITY_OFFSET_C: dict[str, float] = {
    "flowering": 0.8,
    "seedling": 0.5,
    "tuber": 0.2,
    "vegetative": 0.0,
}


def get_crop_profile(crop_type: str) -> CropProfile:
    """Return the CropProfile for a crop key, defaulting to potato if unknown."""
    return CROP_PROFILES.get((crop_type or "potato").strip().lower(), CROP_PROFILES["potato"])


def compute_frost_risk(
    temp_c: float,
    dew_point_c: float,
    wind_kmh: float,
    cloud_cover_pct: float,
    crop_type: str = "potato",
    growth_stage: str = "vegetative",
) -> dict[str, Any]:
    """Compute a 0–100 frost risk score and severity for a single hour's telemetry.

    Radiation frost in North India typically occurs when air temperature drops near
    or below the crop's threshold under clear skies (low cloud cover) and calm winds,
    especially when the dew point is low (dry air cools rapidly overnight).
    """
    profile = get_crop_profile(crop_type)
    stage_key = (growth_stage or "vegetative").strip().lower()
    stage_offset = STAGE_SENSITIVITY_OFFSET_C.get(stage_key, 0.0)
    critical_temp = profile.critical_temp_c + stage_offset
    moderate_temp = profile.moderate_temp_c + stage_offset

    # 1. Temperature component (0–55 points)
    if temp_c <= critical_temp:
        temp_score = 55.0
    elif temp_c <= moderate_temp:
        span = max(0.5, moderate_temp - critical_temp)
        ratio = (moderate_temp - temp_c) / span
        temp_score = 25.0 + ratio * 30.0
    elif temp_c <= moderate_temp + 3.0:
        ratio = (moderate_temp + 3.0 - temp_c) / 3.0
        temp_score = ratio * 20.0
    else:
        temp_score = 0.0

    # 2. Dew point component (0–20 points): low dew point (< 2°C) accelerates radiational cooling
    if dew_point_c <= 0.5:
        dew_score = 20.0
    elif dew_point_c <= 3.0:
        dew_score = 12.0
    elif dew_point_c <= 5.0:
        dew_score = 5.0
    else:
        dew_score = 0.0

    # 3. Calm wind component (0–15 points): < 6 km/h lets cold air pool at crop canopy
    if wind_kmh <= 4.0:
        wind_score = 15.0
    elif wind_kmh <= 8.0:
        wind_score = 8.0
    else:
        wind_score = 2.0

    # 4. Clear sky component (0–10 points): low cloud cover maximizes heat loss
    if cloud_cover_pct <= 20.0:
        cloud_score = 10.0
    elif cloud_cover_pct <= 50.0:
        cloud_score = 5.0
    else:
        cloud_score = 0.0

    raw_score = temp_score + dew_score + wind_score + cloud_score
    # If temperature is warm (> moderate + 4°C), cap score low regardless of clear sky
    if temp_c > moderate_temp + 4.0:
        raw_score = min(raw_score, 15.0)

    risk_score = int(round(max(0.0, min(100.0, raw_score))))

    if risk_score >= 70:
        severity = "CRITICAL"
    elif risk_score >= 40:
        severity = "MODERATE"
    else:
        severity = "LOW"

    if severity == "LOW":
        frost_type = "NONE"
    elif wind_kmh <= 8.0 and cloud_cover_pct <= 40.0:
        frost_type = "RADIATION_FROST"
    else:
        frost_type = "ADVECTION_COLD_WAVE"

    reasons: list[str] = []
    if temp_c <= moderate_temp:
        reasons.append(f"Air temp {temp_c:.1f}°C is near/below {profile.name} ({stage_key}) threshold ({critical_temp:.1f}°C).")
    if dew_point_c <= 3.0:
        reasons.append(f"Low dew point ({dew_point_c:.1f}°C) increases rapid overnight cooling.")
    if wind_kmh <= 6.0 and cloud_cover_pct <= 35.0:
        reasons.append(f"Calm wind ({wind_kmh:.1f} km/h) and clear sky ({cloud_cover_pct:.0f}% clouds) trap cold air at canopy level.")

    return {
        "riskScore": risk_score,
        "severity": severity,
        "frostType": frost_type,
        "cropName": profile.name,
        "reasons": reasons,
        "actionsEn": list(profile.actions_en) if severity != "LOW" else ["No frost action needed tonight."],
        "actionsHi": list(profile.actions_hi) if severity != "LOW" else ["आज रात पाले से बचाव के लिए किसी विशेष उपाय की आवश्यकता नहीं है।"],
    }


def assess_overnight_window(
    hourly_points: list[dict[str, Any]],
    crop_type: str = "potato",
    growth_stage: str = "vegetative",
) -> dict[str, Any]:
    """Evaluate a sequence of hourly forecast dicts and return the peak risk + timeline."""
    if not hourly_points:
        raise ValueError("hourly_points must not be empty")

    timeline: list[dict[str, Any]] = []
    peak_entry: dict[str, Any] | None = None

    for pt in hourly_points:
        assessment = compute_frost_risk(
            temp_c=float(pt["tempC"]),
            dew_point_c=float(pt["dewPointC"]),
            wind_kmh=float(pt["windKmh"]),
            cloud_cover_pct=float(pt["cloudCoverPct"]),
            crop_type=crop_type,
            growth_stage=growth_stage,
        )
        enriched = {**pt, **assessment}
        timeline.append(enriched)
        if peak_entry is None or (
            enriched["riskScore"],
            -float(enriched["tempC"]),
        ) > (
            peak_entry["riskScore"],
            -float(peak_entry["tempC"]),
        ):
            peak_entry = enriched

    assert peak_entry is not None
    return {
        "peak": peak_entry,
        "timeline": timeline,
    }
