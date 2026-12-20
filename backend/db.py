"""DynamoDB repository for FrostWatchPlots and FrostWatchAlerts (LocalStack & AWS compatible)."""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key

IST = timezone(timedelta(hours=5, minutes=30))

PLOTS_TABLE = os.getenv("PLOTS_TABLE", "FrostWatchPlots")
ALERTS_TABLE = os.getenv("ALERTS_TABLE", "FrostWatchAlerts")


def _to_dynamodb_safe(obj: Any) -> Any:
    """Convert floats recursively to Decimal for DynamoDB."""
    if isinstance(obj, float):
        return Decimal(str(round(obj, 4)))
    if isinstance(obj, dict):
        return {k: _to_dynamodb_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_to_dynamodb_safe(v) for v in obj]
    return obj


def _from_dynamodb(obj: Any) -> Any:
    """Convert DynamoDB Decimals back to int/float for JSON serialization."""
    if isinstance(obj, Decimal):
        return int(obj) if obj % 1 == 0 else float(obj)
    if isinstance(obj, dict):
        return {k: _from_dynamodb(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_from_dynamodb(v) for v in obj]
    return obj


class FrostWatchDB:
    """Thin DynamoDB wrapper supporting LocalStack, moto, and AWS Free Tier."""

    def __init__(
        self,
        endpoint_url: str | None = None,
        region_name: str | None = None,
        plots_table: str = PLOTS_TABLE,
        alerts_table: str = ALERTS_TABLE,
    ) -> None:
        endpoint = endpoint_url or os.getenv("DYNAMODB_ENDPOINT") or os.getenv("LOCALSTACK_ENDPOINT")
        region = region_name or os.getenv("AWS_REGION", "ap-south-1")
        kwargs: dict[str, Any] = {"region_name": region}
        if endpoint:
            kwargs["endpoint_url"] = endpoint
            kwargs.setdefault("aws_access_key_id", os.getenv("AWS_ACCESS_KEY_ID", "test"))
            kwargs.setdefault("aws_secret_access_key", os.getenv("AWS_SECRET_ACCESS_KEY", "test"))
        self.dynamodb = boto3.resource("dynamodb", **kwargs)
        self.plots_table_name = plots_table
        self.alerts_table_name = alerts_table

    def ensure_tables(self) -> None:
        """Create tables if missing (useful for LocalStack and tests)."""
        existing = {t.name for t in self.dynamodb.tables.all()}
        if self.plots_table_name not in existing:
            self.dynamodb.create_table(
                TableName=self.plots_table_name,
                BillingMode="PAY_PER_REQUEST",
                AttributeDefinitions=[{"AttributeName": "plotId", "AttributeType": "S"}],
                KeySchema=[{"AttributeName": "plotId", "KeyType": "HASH"}],
            ).wait_until_exists()
        if self.alerts_table_name not in existing:
            self.dynamodb.create_table(
                TableName=self.alerts_table_name,
                BillingMode="PAY_PER_REQUEST",
                AttributeDefinitions=[
                    {"AttributeName": "plotId", "AttributeType": "S"},
                    {"AttributeName": "alertTimestamp", "AttributeType": "S"},
                ],
                KeySchema=[
                    {"AttributeName": "plotId", "KeyType": "HASH"},
                    {"AttributeName": "alertTimestamp", "KeyType": "RANGE"},
                ],
            ).wait_until_exists()

    def create_plot(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Insert a new farm plot and return the stored record."""
        plot_id = payload.get("plotId") or str(uuid.uuid4())
        item = {
            "plotId": plot_id,
            "ownerId": (payload.get("ownerId") or "public").strip(),
            "farmerName": payload["farmerName"],
            "cropType": payload["cropType"].strip().lower(),
            "growthStage": payload.get("growthStage", "vegetative"),
            "locationName": payload["locationName"],
            "lat": float(payload["lat"]),
            "lon": float(payload["lon"]),
            "contact": payload.get("contact", ""),
            "language": payload.get("language", "hi"),
            "createdAt": datetime.now(IST).isoformat(),
        }
        table = self.dynamodb.Table(self.plots_table_name)
        table.put_item(Item=_to_dynamodb_safe(item))
        return item

    def list_plots(self, owner_id: str | None = None) -> list[dict[str, Any]]:
        """Return registered plots, optionally scoped to a single ownerId."""
        table = self.dynamodb.Table(self.plots_table_name)
        resp = table.scan()
        items = [_from_dynamodb(item) for item in resp.get("Items", [])]
        if owner_id:
            items = [item for item in items if item.get("ownerId") == owner_id]
        return items

    def get_plot(self, plot_id: str) -> dict[str, Any] | None:
        """Fetch a single plot by ID."""
        table = self.dynamodb.Table(self.plots_table_name)
        resp = table.get_item(Key={"plotId": plot_id})
        item = resp.get("Item")
        return _from_dynamodb(item) if item else None

    def delete_plot(self, plot_id: str, owner_id: str | None = None) -> bool:
        """Delete a plot by ID, enforcing owner_id if provided. Returns True if it existed."""
        existing = self.get_plot(plot_id)
        if not existing:
            return False
        if owner_id and existing.get("ownerId") != owner_id:
            raise PermissionError("Forbidden: this plot belongs to another user.")
        table = self.dynamodb.Table(self.plots_table_name)
        table.delete_item(Key={"plotId": plot_id})
        return True

    def has_alert_for_date(self, plot_id: str, date_key: str, severity: str | None = None) -> bool:
        """Check if an alert was already recorded for this plot on `date_key` (idempotency)."""
        table = self.dynamodb.Table(self.alerts_table_name)
        resp = table.query(KeyConditionExpression=Key("plotId").eq(plot_id))
        for item in resp.get("Items", []):
            if item.get("dateKey") == date_key:
                if severity is None or item.get("severity") == severity:
                    return True
        return False

    def record_alert(self, alert: dict[str, Any]) -> dict[str, Any]:
        """Persist a frost alert record."""
        now_ist = datetime.now(IST)
        record = {
            "plotId": alert["plotId"],
            "ownerId": alert.get("ownerId", "public"),
            "alertTimestamp": alert.get("alertTimestamp") or now_ist.isoformat(),
            "dateKey": alert.get("dateKey") or now_ist.strftime("%Y-%m-%d"),
            "locationName": alert.get("locationName", ""),
            "cropType": alert.get("cropType", "potato"),
            "riskScore": int(alert["riskScore"]),
            "severity": alert["severity"],
            "frostType": alert.get("frostType", "RADIATION_FROST"),
            "minTempC": float(alert["minTempC"]),
            "dewPointC": float(alert["dewPointC"]),
            "windKmh": float(alert["windKmh"]),
            "actionsEn": alert.get("actionsEn", []),
            "actionsHi": alert.get("actionsHi", []),
            "agentSummary": alert.get("agentSummary", ""),
            "simulated": bool(alert.get("simulated", False)),
            "deliveryStatus": alert.get("deliveryStatus", "LOGGED"),
        }
        table = self.dynamodb.Table(self.alerts_table_name)
        table.put_item(Item=_to_dynamodb_safe(record))
        return record

    def list_alerts(self, plot_id: str | None = None, owner_id: str | None = None) -> list[dict[str, Any]]:
        """List alerts, optionally filtered by plot_id and/or owner_id, newest first."""
        table = self.dynamodb.Table(self.alerts_table_name)
        if plot_id:
            resp = table.query(KeyConditionExpression=Key("plotId").eq(plot_id), ScanIndexForward=False)
            items = [_from_dynamodb(item) for item in resp.get("Items", [])]
        else:
            resp = table.scan()
            items = [_from_dynamodb(item) for item in resp.get("Items", [])]
            items.sort(key=lambda x: x.get("alertTimestamp", ""), reverse=True)
        if owner_id:
            items = [item for item in items if item.get("ownerId") == owner_id]
        return items
