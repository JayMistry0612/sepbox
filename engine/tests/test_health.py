import logging

import pytest
from fastapi.testclient import TestClient

from app.db import get_db
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_chaos_between_tests():
    client.post("/admin/chaos/reset")
    yield
    client.post("/admin/chaos/reset")


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"
    assert data["stellar_network"] == "Test SDF Network ; September 2015"
    assert data["anchor_signing_public_key"].startswith("G")
    assert len(data["anchor_signing_public_key"]) == 56


def test_ready_returns_ok_with_live_db_latency():
    response = client.get("/ready")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ready"
    assert data["service"] == "sepbox-engine"
    db_check = data["checks"]["database"]
    assert db_check["status"] == "ok"
    assert isinstance(db_check["latency_ms"], (int, float))
    assert db_check["latency_ms"] >= 0


def test_ready_returns_503_when_database_unreachable(caplog):
    class BrokenSession:
        def execute(self, *_args, **_kwargs):
            raise RuntimeError("connection refused")

    def override_get_db():
        yield BrokenSession()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with caplog.at_level(logging.ERROR, logger="sepbox.main"):
            response = client.get("/ready")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "checks": {
            "database": {
                "status": "error",
                "detail": "database_unreachable",
            }
        },
        "service": "sepbox-engine",
    }
    assert "database unreachable" in caplog.text.lower()


def test_ready_bypasses_chaos_503_fault_injection():
    put_res = client.put(
        "/admin/chaos",
        json={
            "enabled": True,
            "target_prefix": "/",
            "error_rate": 1.0,
            "error_status": 503,
            "error_message": "Simulated total outage",
        },
    )
    assert put_res.status_code == 200

    # Non-protected routes receive the injected 503
    faulted = client.get("/sep24/info")
    assert faulted.status_code == 503
    assert faulted.headers.get("x-sepbox-chaos-injected") == "true"

    # /ready bypasses chaos fault injection cleanly
    ready_res = client.get("/ready")
    assert ready_res.status_code == 200
    assert ready_res.json()["status"] == "ready"
    assert "x-sepbox-chaos-injected" not in ready_res.headers


def test_ready_returns_503_on_unexpected_select_result():
    class OddResult:
        def scalar(self):
            return 0

    class OddSession:
        def execute(self, *_args, **_kwargs):
            return OddResult()

    def override_get_db():
        yield OddSession()

    app.dependency_overrides[get_db] = override_get_db
    try:
        response = client.get("/ready")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"
    assert response.json()["checks"]["database"]["detail"] == "database_unreachable"


def test_ready_and_health_bypass_corrupt_json_and_latency_chaos():
    put_res = client.put(
        "/admin/chaos",
        json={
            "enabled": True,
            "target_prefix": "/",
            "latency_ms": 500,
            "error_rate": 1.0,
            "error_status": 503,
            "corrupt_json": True,
        },
    )
    assert put_res.status_code == 200

    ready_res = client.get("/ready")
    assert ready_res.status_code == 200
    assert ready_res.json()["status"] == "ready"
    assert "x-sepbox-chaos-injected" not in ready_res.headers

    health_res = client.get("/health")
    assert health_res.status_code == 200
    assert health_res.json()["status"] == "ok"
    assert "x-sepbox-chaos-injected" not in health_res.headers

