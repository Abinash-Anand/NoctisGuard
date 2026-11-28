"""Caregiver notifier (runs on a server in production).

In the prototype the alert goes to the caregiver phone mock-up in the front end (a `caregiver.alert` message).
In production this is where a push notification / SMS / call would be sent. It's the only place that would change.
"""
from __future__ import annotations

from typing import Any


class CaregiverNotifier:
    def __init__(self, caregiver: dict[str, Any]) -> None:
        self.caregiver = caregiver
        self.sent: list[dict[str, Any]] = []

    def notify(self, alert_payload: dict[str, Any]) -> dict[str, Any]:
        """Record and pass on an alert; returns the payload to send to the caregiver's device."""
        self.sent.append(alert_payload)
        return alert_payload
