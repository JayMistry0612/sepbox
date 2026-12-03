import time
import pytest
from fastapi.testclient import TestClient
from app import chaos
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_chaos_between_tests():
    client.post("/admin/chaos/reset")
    yield
    client.post("/admin/chaos/reset")


def test_chaos_disabled_by_default():
    cfg = client.get("/admin/chaos").json()
    assert cfg["enabled"] is False
    assert client.get("/sep24/info").status_code == 200


def test_chaos_injects_http_errors_while_protecting_control_plane():
    put_res = client.put(
        "/admin/chaos",
        json={
            "enabled": True,
            "target_prefix": "/sep24",
            "error_rate": 1.0,
            "error_status": 503,
            "error_message": "Simulated anchor outage",
        },
    )
    assert put_res.status_code == 200

    faulted = client.get("/sep24/info")
    assert faulted.status_code == 503
    assert faulted.headers.get("x-sepbox-chaos-injected") == "true"
    assert faulted.json()["chaos_injected"] is True

    # Control plane and non-matching routes remain healthy
    assert client.get("/health").status_code == 200
    assert client.get("/admin/chaos").status_code == 200
    assert client.get("/sep38/info").status_code == 200

    stats = client.get("/admin/chaos").json()["stats"]
    assert stats["injected_errors"] == 1


def test_chaos_injects_corrupt_json_payload():
    client.put(
        "/admin/chaos",
        json={
            "enabled": True,
            "target_prefix": "/sep38",
            "corrupt_json": True,
        },
    )

    res = client.get("/sep38/info")
    assert res.status_code == 200
    assert res.headers.get("x-sepbox-chaos-injected") == "true"
    with pytest.raises(ValueError):
        res.json()


def test_chaos_injects_latency():
    client.put(
        "/admin/chaos",
        json={
            "enabled": True,
            "target_prefix": "/sep24",
            "latency_ms": 80,
            "error_rate": 0.0,
        },
    )

    start = time.perf_counter()
    res = client.get("/sep24/info")
    elapsed_ms = (time.perf_counter() - start) * 1000.0

    assert res.status_code == 200
    assert res.headers.get("x-sepbox-chaos-latency-ms") == "80"
    assert elapsed_ms >= 60.0


def test_chaos_reset_restores_normal_traffic():
    client.put(
        "/admin/chaos",
        json={"enabled": True, "target_prefix": "/sep", "error_rate": 1.0, "error_status": 500},
    )
    assert client.get("/sep24/info").status_code == 500

    reset = client.post("/admin/chaos/reset")
    assert reset.status_code == 200
    assert reset.json()["enabled"] is False
    assert reset.json()["stats"]["injected_errors"] == 0
    assert client.get("/sep24/info").status_code == 200


def test_chaos_injects_429_and_protects_admin_and_ready_routes():
    put_res = client.put(
        "/admin/chaos",
        json={
            "enabled": True,
            "target_prefix": "/sep24",
            "error_rate": 1.0,
            "error_status": 429,
            "error_message": "Rate limit simulated",
        },
    )
    assert put_res.status_code == 200

    faulted = client.get("/sep24/info")
    assert faulted.status_code == 429
    assert faulted.headers.get("x-sepbox-chaos-injected") == "true"
    assert faulted.json() == {
        "error": "Rate limit simulated",
        "chaos_injected": True,
    }

    for safe_path in (
        "/ready",
        "/health",
        "/admin/info",
        "/admin/overview",
        "/admin/traffic",
        "/admin/chaos",
        "/sep38/info",
    ):
        res = client.get(safe_path)
        assert res.status_code == 200, f"Expected 200 on {safe_path}, got {res.status_code}"
        assert "x-sepbox-chaos-injected" not in res.headers


def test_chaos_broad_slash_and_normalized_paths_cannot_break_control_plane():
    client.put(
        "/admin/chaos",
        json={
            "enabled": True,
            "target_prefix": "/",
            "error_rate": 1.0,
            "error_status": 503,
            "corrupt_json": True,
        },
    )

    # SEP endpoints are corrupted
    faulted = client.get("/sep24/info")
    assert faulted.status_code == 200
    assert faulted.headers.get("x-sepbox-chaos-injected") == "true"
    assert faulted.text == '{"sepbox_chaos": "truncated_json'

    # Protected endpoints never get chaos-injected even with target_prefix="/"
    for protected in ("/ready", "/health", "/admin/info", "/admin/chaos", "/admin/traffic", "/admin/overview"):
        res = client.get(protected)
        assert res.status_code == 200
        assert "x-sepbox-chaos-injected" not in res.headers

    # Path-normalization unit checks prevent double-slash or traversal bypasses
    assert chaos._is_protected_path("//ready") is True
    assert chaos._is_protected_path("/sep24/../ready") is True
    assert chaos._is_protected_path("/admin") is True
    assert chaos._is_protected_path("//admin/info") is True
    assert chaos._is_protected_path("/redoc") is True
    assert chaos._is_protected_path("/sep24/info") is False


def test_chaos_normalizes_target_prefix_and_rejects_blank_fields():
    normalized = client.put(
        "/admin/chaos",
        json={"enabled": True, "target_prefix": " sep24 ", "error_rate": 1.0, "error_status": 503},
    )
    assert normalized.status_code == 200
    assert normalized.json()["target_prefix"] == "/sep24"
    assert client.get("/sep24/info").status_code == 503

    blank_prefix = client.put(
        "/admin/chaos",
        json={"enabled": True, "target_prefix": "   "},
    )
    assert blank_prefix.status_code == 422

    blank_msg = client.put(
        "/admin/chaos",
        json={"enabled": True, "target_prefix": "/sep24", "error_message": "   "},
    )
    assert blank_msg.status_code == 422