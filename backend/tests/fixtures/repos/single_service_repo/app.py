"""Fixture single-service application for Stage 06 static due diligence."""

import httpx


def handle_triage(symptom_text: str) -> dict[str, str]:
    resp = httpx.post("https://example.invalid/triage", json={"text": symptom_text}, timeout=5.0)
    return {"status": str(resp.status_code)}
