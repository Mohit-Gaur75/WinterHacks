"""Free multi-channel frost alert dispatcher (Amazon SNS + optional ntfy.sh push)."""

from __future__ import annotations

import os
from typing import Any

import boto3
import requests

NTFY_BASE_URL = "https://ntfy.sh"


def format_bilingual_alert(plot: dict[str, Any], assessment: dict[str, Any], simulated: bool = False) -> str:
    """Format a clear English + Hindi frost mitigation message."""
    tag = "[SIMULATED COLD WAVE] " if simulated else ""
    location = plot.get("locationName", "Unknown Location")
    crop = assessment.get("cropName", plot.get("cropType", "Crop"))
    severity = assessment.get("severity", "MODERATE")
    score = assessment.get("riskScore", 0)
    temp_c = assessment.get("tempC", assessment.get("minTempC", 0.0))
    dew_c = assessment.get("dewPointC", 0.0)
    wind_kmh = assessment.get("windKmh", 0.0)

    actions_en = "\n".join(f"- {a}" for a in assessment.get("actionsEn", []))
    actions_hi = "\n".join(f"- {a}" for a in assessment.get("actionsHi", []))

    return (
        f"{tag}FrostWatch {severity} Alert ({score}/100) - {location}\n"
        f"Crop: {crop}\n"
        f"Forecast: {temp_c:.1f}C | Dew Point: {dew_c:.1f}C | Wind: {wind_kmh:.1f} km/h\n\n"
        f"Recommended Actions (EN):\n{actions_en}\n\n"
        f"सुझाव (HI):\n{actions_hi}"
    )


class FrostNotifier:
    """Dispatches frost alerts via Amazon SNS (LocalStack/AWS) and free ntfy.sh push."""

    def __init__(
        self,
        topic_arn: str | None = None,
        endpoint_url: str | None = None,
        region_name: str | None = None,
        ntfy_topic: str | None = None,
    ) -> None:
        self.topic_arn = topic_arn or os.getenv("ALERT_TOPIC_ARN", "")
        self.ntfy_topic = ntfy_topic or os.getenv("NTFY_TOPIC", "")
        endpoint = endpoint_url or os.getenv("SNS_ENDPOINT") or os.getenv("LOCALSTACK_ENDPOINT")
        region = region_name or os.getenv("AWS_REGION", "ap-south-1")

        kwargs: dict[str, Any] = {"region_name": region}
        if endpoint:
            kwargs["endpoint_url"] = endpoint
            kwargs.setdefault("aws_access_key_id", os.getenv("AWS_ACCESS_KEY_ID", "test"))
            kwargs.setdefault("aws_secret_access_key", os.getenv("AWS_SECRET_ACCESS_KEY", "test"))
        self.sns = boto3.client("sns", **kwargs)

    def send_alert(
        self,
        plot: dict[str, Any],
        assessment: dict[str, Any],
        simulated: bool = False,
    ) -> dict[str, Any]:
        """Publish alert to configured free channels and return delivery status."""
        message = format_bilingual_alert(plot, assessment, simulated=simulated)
        subject = f"FrostWatch {assessment.get('severity', 'ALERT')}: {plot.get('locationName', 'Farm Plot')}"[:100]

        results: dict[str, Any] = {"sns": "SKIPPED", "ntfy": "SKIPPED", "message": message}

        if self.topic_arn:
            resp = self.sns.publish(
                TopicArn=self.topic_arn,
                Subject=subject,
                Message=message,
            )
            results["sns"] = f"SENT:{resp.get('MessageId', 'ok')}"

        if self.ntfy_topic:
            priority = "urgent" if assessment.get("severity") == "CRITICAL" else "default"
            resp = requests.post(
                f"{NTFY_BASE_URL}/{self.ntfy_topic}",
                data=message.encode("utf-8"),
                headers={
                    "Title": subject,
                    "Priority": priority,
                    "Tags": "snowflake,warning",
                },
                timeout=8,
            )
            resp.raise_for_status()
            results["ntfy"] = "SENT"

        return results
