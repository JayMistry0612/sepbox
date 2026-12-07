import tomllib
import uuid

import pytest
from fastapi.testclient import TestClient
from stellar_sdk import Keypair, TransactionEnvelope

from app import inspector
from app.config import get_anchor_keypair, get_settings
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_state():
    client.post("/admin/chaos/reset")
    client.delete("/admin/traffic")
    yield
    client.post("/admin/chaos/reset")
    client.delete("/admin/traffic")


def _get_sep10_auth_headers() -> dict[str, str]:
    kp = Keypair.random()
    settings = get_settings()
    challenge_xdr = client.get("/auth", params={"account": kp.public_key}).json()["transaction"]
    tx = TransactionEnvelope.from_xdr(challenge_xdr, settings.stellar_network_passphrase)
    tx.sign(kp)
    token = client.post("/auth", json={"transaction": tx.to_xdr()}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_replay_captured_get_sep1_and_sep10_requests():
    # 1. SEP-1 text/plain GET
    toml_res = client.get("/.well-known/stellar.toml", headers={"X-Request-ID": "trace-sep1-get"})
    assert toml_res.status_code == 200

    replay_toml = client.post("/admin/traffic/trace-sep1-get/replay")
    assert replay_toml.status_code == 200
    body = replay_toml.json()
    assert body["original_request_id"] == "trace-sep1-get"
    assert body["replayed_request_id"] != "trace-sep1-get"
    uuid.UUID(body["replayed_request_id"])
    assert body["replayed_entry_id"] is not None
    assert body["method"] == "GET"
    assert body["path"] == "/.well-known/stellar.toml"
    assert body["status_code"] == 200
    assert body["duration_ms"] >= 0
    assert body["chaos_injected"] is False
    assert body["is_json"] is False
    assert tomllib.loads(body["body"])["SIGNING_KEY"] == get_anchor_keypair().public_key

    # 2. SEP-10 GET with query parameters, replayed by traffic entry id
    kp = Keypair.random()
    auth_res = client.get("/auth", params={"account": kp.public_key, "memo": "42"})
    assert auth_res.status_code == 200

    events = client.get("/admin/traffic", params={"prefix": "/auth"}).json()["events"]
    assert len(events) == 1
    entry_id = events[0]["id"]

    replay_auth = client.post(f"/admin/traffic/{entry_id}/replay")
    assert replay_auth.status_code == 200
    auth_body = replay_auth.json()
    assert auth_body["original_entry_id"] == entry_id
    assert auth_body["path"] == "/auth"
    assert f"account={kp.public_key}" in auth_body["query"]
    assert "memo=42" in auth_body["query"]
    assert auth_body["status_code"] == 200
    assert auth_body["is_json"] is True
    assert "transaction" in auth_body["body"]

    # Confirm the newly replayed request was captured in the traffic buffer
    after_events = client.get("/admin/traffic").json()["events"]
    assert any(evt["id"] == auth_body["replayed_entry_id"] for evt in after_events)


def test_replay_captured_post_request_with_json_body_and_auth_header():
    auth_headers = _get_sep10_auth_headers()
    client.delete("/admin/traffic")

    create_res = client.post(
        "/sep24/transactions/deposit/interactive",
        json={"asset_code": "USDC", "amount": "125"},
        headers={
            **auth_headers,
            "X-Request-ID": "trace-post-deposit",
            "Host": "custom.local:8000",
            "Connection": "keep-alive",
        },
    )
    assert create_res.status_code == 200
    first_tx_id = create_res.json()["id"]

    replay_res = client.post("/admin/traffic/trace-post-deposit/replay")
    assert replay_res.status_code == 200
    data = replay_res.json()
    assert data["original_request_id"] == "trace-post-deposit"
    assert data["method"] == "POST"
    assert data["path"] == "/sep24/transactions/deposit/interactive"
    assert data["status_code"] == 200
    assert data["is_json"] is True
    assert data["body"]["type"] == "interactive_customer_info_needed"
    assert data["body"]["id"] != first_tx_id
    assert data["replayed_entry_id"] is not None

    # Verify the replayed POST actually created a real SEP-24 transaction under the authenticated user
    lookup = client.get(
        "/sep24/transaction",
        params={"id": data["body"]["id"]},
        headers=auth_headers,
    )
    assert lookup.status_code == 200
    assert lookup.json()["transaction"]["amount_in"] == "125.0000000"


def test_replay_hits_active_chaos_fault_and_recovers_after_reset():
    # Capture clean requests before enabling chaos
    sep24_res = client.get("/sep24/info", headers={"X-Request-ID": "clean-sep24"})
    sep38_res = client.get("/sep38/info", headers={"X-Request-ID": "clean-sep38"})
    assert sep24_res.status_code == 200
    assert sep38_res.status_code == 200

    # Enable 503 chaos on /sep24 and replay
    client.put(
        "/admin/chaos",
        json={
            "enabled": True,
            "target_prefix": "/sep24",
            "error_rate": 1.0,
            "error_status": 503,
            "error_message": "Replay hit chaos 503",
        },
    )

    fault_replay = client.post("/admin/traffic/clean-sep24/replay")
    assert fault_replay.status_code == 200
    fault_data = fault_replay.json()
    assert fault_data["status_code"] == 503
    assert fault_data["chaos_injected"] is True
    assert fault_data["headers"].get("x-sepbox-chaos-injected") == "true"
    assert fault_data["is_json"] is True
    assert fault_data["body"] == {
        "error": "Replay hit chaos 503",
        "chaos_injected": True,
    }

    logged = client.get(
        "/admin/traffic", params={"request_id": fault_data["replayed_request_id"]}
    ).json()
    assert logged["count"] == 1
    assert logged["events"][0]["id"] == fault_data["replayed_entry_id"]
    assert logged["events"][0]["status_code"] == 503
    assert logged["events"][0]["chaos_injected"] is True

    # Enable corrupt_json on /sep38 and replay
    client.put(
        "/admin/chaos",
        json={
            "enabled": True,
            "target_prefix": "/sep38",
            "corrupt_json": True,
        },
    )
    corrupt_replay = client.post("/admin/traffic/clean-sep38/replay")
    assert corrupt_replay.status_code == 200
    corrupt_data = corrupt_replay.json()
    assert corrupt_data["status_code"] == 200
    assert corrupt_data["chaos_injected"] is True
    assert corrupt_data["is_json"] is False
    assert "truncated_json" in corrupt_data["body"]

    # Reset chaos and verify replay succeeds cleanly again
    client.post("/admin/chaos/reset")
    recovered_replay = client.post("/admin/traffic/clean-sep24/replay")
    assert recovered_replay.status_code == 200
    recovered_data = recovered_replay.json()
    assert recovered_data["status_code"] == 200
    assert recovered_data["chaos_injected"] is False
    assert "deposit" in recovered_data["body"]


def test_replay_returns_404_for_unknown_request_id():
    res = client.post("/admin/traffic/does-not-exist/replay")
    assert res.status_code == 404
    assert res.json()["detail"] == "Traffic event not found"


@pytest.mark.parametrize(
    "unsafe_path",
    [
        "https://evil.example/steal",
        "http://169.254.169.254/latest/meta-data",
        "//evil.example/sep24/info",
        "sep24/info",
        "/\\evil.example/path",
        "/admin/traffic/abc/replay",
        "/admin/traffic/abc/replay/",
        "/admin/traffic//abc/replay",
        "/sep24/../admin/traffic/abc/replay",
        "/admin/traffic/%2e%2e/traffic/abc/replay",
        "/sep24/info\r\nX-Injected: true",
    ],
)
def test_validate_replay_path_rejects_ssrf_and_recursive_paths(unsafe_path: str):
    with pytest.raises(ValueError):
        inspector.validate_replay_path(unsafe_path)


def test_replay_endpoint_rejects_unsafe_stored_paths_and_strips_hop_by_hop_headers():
    unsafe_cases = [
        ("ssrf-external", "GET", "https://evil.example/callback"),
        ("ssrf-scheme-rel", "GET", "//evil.example/callback"),
        ("recursive-replay", "POST", "/admin/traffic/clean-1/replay"),
        ("traversal-replay", "POST", "/sep24/../admin/traffic/clean-1/replay"),
        ("bad-method", "TRACE", "/sep24/info"),
    ]
    for req_id, method, path in unsafe_cases:
        entry_id = f"entry-{req_id}"
        with inspector._lock:
            inspector._buffer.appendleft(
                {
                    "id": entry_id,
                    "request_id": req_id,
                    "timestamp": "2026-12-07T00:00:00.000000Z",
                    "method": method,
                    "path": path,
                    "query": "",
                    "status_code": 200,
                    "duration_ms": 1.0,
                    "content_type": "application/json",
                    "chaos_injected": False,
                }
            )
            inspector._replay_store[entry_id] = {
                "method": method,
                "path": path,
                "query": "",
                "headers": [],
                "body": b"",
            }

        res = client.post(f"/admin/traffic/{req_id}/replay")
        assert res.status_code == 400
        assert "error" in res.json()

    # Unit check for hop-by-hop and request-id header stripping
    safe = inspector._extract_safe_headers(
        {
            "Host": "evil.example",
            "Content-Length": "999",
            "Connection": "keep-alive",
            "Transfer-Encoding": "chunked",
            "X-Request-ID": "old-id",
            "Authorization": "Bearer jwt-token",
            "Content-Type": "application/json",
        }
    )
    assert dict(safe) == {
        "Authorization": "Bearer jwt-token",
        "Content-Type": "application/json",
    }
