import pytest
from fastapi.testclient import TestClient
from stellar_sdk import Keypair

from app.config import DEFAULT_SOROBAN_CONTRACT_ID, get_settings
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_chaos_and_settings_cache():
    client.post("/admin/chaos/reset")
    get_settings.cache_clear()
    yield
    client.post("/admin/chaos/reset")
    get_settings.cache_clear()


def test_admin_info_returns_expected_metadata_and_default_contract_id():
    response = client.get("/admin/info")
    assert response.status_code == 200

    data = response.json()
    assert set(data.keys()) == {
        "service",
        "version",
        "network_passphrase",
        "supported_seps",
        "soroban_vault",
        "cors_origins",
    }
    assert data["service"] == "sepbox-engine"
    assert data["version"] == "0.1.0"
    assert data["network_passphrase"] == "Test SDF Network ; September 2015"
    assert data["supported_seps"] == ["SEP-1", "SEP-10", "SEP-12", "SEP-24", "SEP-38"]
    assert data["soroban_vault"] == {
        "network": "testnet",
        "contract_id": DEFAULT_SOROBAN_CONTRACT_ID,
    }
    assert isinstance(data["cors_origins"], list)
    assert "http://localhost:3000" in data["cors_origins"]


def test_admin_info_reflects_custom_soroban_contract_id_and_cors_origins(monkeypatch):
    custom_contract = "CCUSTOMSOROBANVAULTCONTRACTID00000000000000000000000000"
    monkeypatch.setenv("SOROBAN_CONTRACT_ID", custom_contract)
    monkeypatch.setenv(
        "SEPBOX_CORS_ORIGINS",
        "https://custom-wallet.example, http://localhost:5173",
    )
    get_settings.cache_clear()

    response = client.get("/admin/info")
    assert response.status_code == 200
    data = response.json()
    assert data["soroban_vault"] == {
        "network": "testnet",
        "contract_id": custom_contract,
    }
    assert data["cors_origins"] == [
        "https://custom-wallet.example",
        "http://localhost:5173",
    ]

    # Blank SOROBAN_CONTRACT_ID falls back to default testnet contract ID
    monkeypatch.setenv("SOROBAN_CONTRACT_ID", "")
    get_settings.cache_clear()
    fallback_response = client.get("/admin/info")
    assert fallback_response.status_code == 200
    assert fallback_response.json()["soroban_vault"]["contract_id"] == DEFAULT_SOROBAN_CONTRACT_ID


def test_admin_info_redacts_all_secrets(monkeypatch):
    signing_seed = Keypair.random().secret
    jwt_secret = "super-secret-jwt-value-do-not-leak-123456"
    db_password = "super-secret-db-password-987654"
    db_url = f"postgresql+psycopg://sepbox:{db_password}@db:5432/sepbox"
    webhook_secret = "whsec_super_secret_webhook_token_123456"

    sub_res = client.post(
        "/admin/webhooks",
        json={
            "url": "https://example.com/webhooks/sepbox",
            "secret": webhook_secret,
            "events": ["sep24.transaction.updated"],
        },
    )
    assert sub_res.status_code == 201
    sub_id = sub_res.json()["id"]

    try:
        monkeypatch.setenv("ANCHOR_SIGNING_SEED", signing_seed)
        monkeypatch.setenv("JWT_SECRET", jwt_secret)
        monkeypatch.setenv("DATABASE_URL", db_url)
        get_settings.cache_clear()

        response = client.get("/admin/info")
        assert response.status_code == 200

        body_text = response.text
        for sensitive_value in (
            signing_seed,
            jwt_secret,
            db_password,
            db_url,
            webhook_secret,
        ):
            assert sensitive_value not in body_text

        data = response.json()
        for forbidden_key in (
            "anchor_signing_seed",
            "jwt_secret",
            "database_url",
            "webhook_secret",
            "secret",
            "password",
            "seed",
        ):
            assert forbidden_key not in data
    finally:
        client.delete(f"/admin/webhooks/{sub_id}")


def test_admin_info_bypasses_chaos_503_fault_injection():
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

    faulted = client.get("/sep24/info")
    assert faulted.status_code == 503
    assert faulted.headers.get("x-sepbox-chaos-injected") == "true"

    info_res = client.get("/admin/info")
    assert info_res.status_code == 200
    assert info_res.json()["service"] == "sepbox-engine"
    assert "x-sepbox-chaos-injected" not in info_res.headers
