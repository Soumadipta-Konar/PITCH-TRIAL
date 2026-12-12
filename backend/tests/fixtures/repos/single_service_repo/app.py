"""Fixture single-service application for static due-diligence tests."""

import httpx


def handle_triage(symptom_text: str) -> dict[str, str]:
    resp = httpx.post("https://example.invalid/triage", json={"text": symptom_text}, timeout=5.0)
    return {"status": str(resp.status_code)}
