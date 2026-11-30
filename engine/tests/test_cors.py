import pytest
from fastapi.testclient import TestClient
from stellar_sdk import Keypair, TransactionEnvelope

from app.config import get_anchor_keypair, get_settings
from app.main import app, create_app

client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_chaos_between_tests():
    client.post("/admin/chaos/reset")
    yield
    client.post("/admin/chaos/reset")


def _get_sep10_auth_headers(origin: str = "https://demo-wallet.stellar.org") -> dict[str, str]:
    kp = Keypair.random()
    settings = get_settings()
    challenge_res = client.get(
        "/auth",
        params={"account": kp.public_key},
        headers={"Origin": origin},
    )
    assert challenge_res.status_code == 200
    assert challenge_res.headers.get("access-control-allow-origin") == origin

    tx = TransactionEnvelope.from_xdr(
        challenge_res.json()["transaction"],
        settings.stellar_network_passphrase,
    )
    tx.sign(kp)

    token_res = client.post(
        "/auth",
        json={"transaction": tx.to_xdr()},
        headers={"Origin": origin, "Content-Type": "application/json"},
    )
    assert token_res.status_code == 200
    assert token_res.headers.get("access-control-allow-origin") == origin
    assert "x-request-id" in token_res.headers.get("access-control-expose-headers", "").lower()

    return {"Authorization": f"Bearer {token_res.json()['token']}"}


@pytest.mark.parametrize(
    "origin",
    [
        "https://demo-wallet.stellar.org",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
    ],
)
def test_stellar_toml_cors_preflight_and_get(origin: str):
    preflight = client.options(
        "/.well-known/stellar.toml",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "Authorization, Content-Type",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == origin
    assert "GET" in preflight.headers.get("access-control-allow-methods", "")
    allowed_headers = preflight.headers.get("access-control-allow-headers", "").lower()
    assert "authorization" in allowed_headers
    assert "content-type" in allowed_headers

    direct_options = client.options(
        "/.well-known/stellar.toml",
        headers={"Origin": origin},
    )
    assert direct_options.status_code == 200
    assert direct_options.headers.get("access-control-allow-origin") == origin
    assert "text/plain" in direct_options.headers.get("content-type", "").lower()

    get_res = client.get("/.well-known/stellar.toml", headers={"Origin": origin})
    assert get_res.status_code == 200
    assert get_res.headers.get("content-type", "").lower() == "text/plain; charset=utf-8"
    assert get_res.headers.get("access-control-allow-origin") == origin
    exposed = get_res.headers.get("access-control-expose-headers", "").lower()
    assert "x-request-id" in exposed
    assert get_res.headers.get("x-request-id")


@pytest.mark.parametrize("origin", ["https://demo-wallet.stellar.org", "http://localhost:3000"])
@pytest.mark.parametrize(
    ("path", "method"),
    [
        ("/auth", "POST"),
        ("/sep24/transactions/deposit/interactive", "POST"),
        ("/sep38/quote", "POST"),
    ],
)
def test_sep_endpoints_preflight_allows_authorization_and_content_type(
    origin: str, path: str, method: str
):
    preflight = client.options(
        path,
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "Authorization, Content-Type",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == origin
    allowed_headers = preflight.headers.get("access-control-allow-headers", "").lower()
    assert "authorization" in allowed_headers
    assert "content-type" in allowed_headers


def test_sep_endpoints_accept_authorization_across_cors_and_preserve_chaos_middleware():
    origin = "https://demo-wallet.stellar.org"
    auth_headers = _get_sep10_auth_headers(origin=origin)
    cors_auth_headers = {**auth_headers, "Origin": origin}

    usdc_asset = f"stellar:USDC:{get_anchor_keypair().public_key}"
    quote_res = client.post(
        "/sep38/quote",
        json={
            "context": "sep24",
            "sell_asset": "iso4217:USD",
            "buy_asset": usdc_asset,
            "sell_amount": "50",
        },
        headers=cors_auth_headers,
    )
    assert quote_res.status_code == 201
    assert quote_res.headers.get("access-control-allow-origin") == origin
    assert "x-request-id" in quote_res.headers.get("access-control-expose-headers", "").lower()

    sep24_res = client.get(
        "/sep24/transactions",
        params={"asset_code": "USDC"},
        headers=cors_auth_headers,
    )
    assert sep24_res.status_code == 200
    assert sep24_res.headers.get("access-control-allow-origin") == origin
    assert "x-request-id" in sep24_res.headers.get("access-control-expose-headers", "").lower()

    # Arm chaos on /sep24 and ensure preflight + CORS headers continue working cleanly
    chaos_res = client.put(
        "/admin/chaos",
        json={"enabled": True, "target_prefix": "/sep24", "error_rate": 1.0, "error_status": 503},
    )
    assert chaos_res.status_code == 200

    preflight = client.options(
        "/sep24/transactions/deposit/interactive",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Authorization, Content-Type",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == origin

    faulted = client.post(
        "/sep24/transactions/deposit/interactive",
        json={"asset_code": "USDC", "amount": "25"},
        headers=cors_auth_headers,
    )
    assert faulted.status_code == 503
    assert faulted.headers.get("x-sepbox-chaos-injected") == "true"
    assert faulted.headers.get("access-control-allow-origin") == origin
    exposed = faulted.headers.get("access-control-expose-headers", "").lower()
    assert "x-request-id" in exposed
    assert "x-sepbox-chaos-injected" in exposed


def test_sepbox_cors_origins_env_override(monkeypatch):
    monkeypatch.setenv("SEPBOX_CORS_ORIGINS", "https://custom-wallet.example, http://localhost:5173")
    get_settings.cache_clear()
    try:
        custom_client = TestClient(create_app())

        allowed = custom_client.get(
            "/sep24/info",
            headers={"Origin": "https://custom-wallet.example"},
        )
        assert allowed.status_code == 200
        assert allowed.headers.get("access-control-allow-origin") == "https://custom-wallet.example"

        disallowed = custom_client.options(
            "/sep24/info",
            headers={
                "Origin": "https://demo-wallet.stellar.org",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert disallowed.status_code == 400
    finally:
        monkeypatch.delenv("SEPBOX_CORS_ORIGINS", raising=False)
        get_settings.cache_clear()
