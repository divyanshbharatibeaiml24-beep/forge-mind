from __future__ import annotations

from fastapi.testclient import TestClient
from backend.app import app


def test_api_health_state_and_settings():
    client = TestClient(app)

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    h = r_health.json()
    assert "repository_connected" in h
    assert "nvidia_api_configured" in h
    assert "docker_available" in h
    assert "harbor_available" in h

    r_state = client.get("/api/state")
    assert r_state.status_code == 200
    body = r_state.json()
    assert "state" in body and "kpis" in body
    assert body["kpis"]["generated_tasks"] <= 5

    r_settings = client.get("/api/settings/nvidia")
    assert r_settings.status_code == 200
    assert "available_models" in r_settings.json()
