"""AWS Lambda EventBridge Scheduler handler for autonomous overnight frost checks."""

from __future__ import annotations

from typing import Any

from backend.db import FrostWatchDB
from backend.frost_agent import evaluate_plot
from backend.notifier import FrostNotifier


def lambda_handler(
    event: dict[str, Any] | None = None,
    context: Any = None,
    db: FrostWatchDB | None = None,
    notifier: FrostNotifier | None = None,
) -> dict[str, Any]:
    """Scan all registered plots and run the Strands FrostWatch evaluation pipeline."""
    event = event or {}
    active_db = db or FrostWatchDB()
    active_notifier = notifier or FrostNotifier()
    simulated = bool(event.get("simulated", False))
    owner_id = event.get("ownerId") or None

    plots = active_db.list_plots(owner_id=owner_id)
    summary = {
        "checked": len(plots),
        "alertsSent": 0,
        "skippedDuplicate": 0,
        "noActionNeeded": 0,
        "errors": [],
        "results": [],
    }

    for plot in plots:
        try:
            res = evaluate_plot(
                plot=plot,
                db=active_db,
                notifier=active_notifier,
                simulated=simulated,
            )
            decision = res["decision"]
            if decision == "ALERT_SENT":
                summary["alertsSent"] += 1
            elif decision == "SKIPPED_ALREADY_ALERTED":
                summary["skippedDuplicate"] += 1
            else:
                summary["noActionNeeded"] += 1
            summary["results"].append(
                {
                    "plotId": res["plotId"],
                    "locationName": res["locationName"],
                    "decision": decision,
                    "riskScore": res["peak"]["riskScore"],
                    "severity": res["peak"]["severity"],
                }
            )
        except Exception as exc:
            summary["errors"].append({"plotId": plot.get("plotId"), "error": str(exc)})

    return summary
