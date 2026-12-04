import tomllib
from fastapi.testclient import TestClient
from stellar_sdk import StrKey
from app.config import get_anchor_keypair, get_settings
from app.main import app

client = TestClient(app)


def test_stellar_toml_discovery():
    response = client.get("/.well-known/stellar.toml")
    assert response.status_code == 200
    assert response.headers.get("content-type", "").startswith("text/plain")
    assert response.headers.get("access-control-allow-origin") == "*"
    assert "GET" in response.headers.get("access-control-allow-methods", "")
    assert "x-request-id" in response.headers.get("access-control-expose-headers", "").lower()
    assert response.headers.get("x-request-id")

    parsed = tomllib.loads(response.text)
    settings = get_settings()
    signing_key = get_anchor_keypair().public_key

    assert parsed["VERSION"] == "2.0.0"
    assert parsed["NETWORK_PASSPHRASE"] == settings.stellar_network_passphrase
    assert parsed["SIGNING_KEY"] == signing_key
    assert StrKey.is_valid_ed25519_public_key(parsed["SIGNING_KEY"])
    assert parsed["WEB_AUTH_ENDPOINT"] == f"http://{settings.anchor_home_domain}/auth"
    assert parsed["TRANSFER_SERVER_SEP0024"] == f"http://{settings.anchor_home_domain}/sep24"
    assert parsed["KYC_SERVER"] == f"http://{settings.anchor_home_domain}/sep12"
    assert parsed["ANCHOR_QUOTE_SERVER"] == f"http://{settings.anchor_home_domain}/sep38"

    codes = {c["code"] for c in parsed["CURRENCIES"]}
    assert {"USDC", "XLM"}.issubset(codes)


def test_stellar_toml_options_preflight_headers():
    response = client.options("/.well-known/stellar.toml")
    assert response.status_code == 200
    assert response.headers.get("content-type", "").startswith("text/plain")
    assert response.headers.get("access-control-allow-origin") == "*"
    allow_methods = response.headers.get("access-control-allow-methods", "")
    assert "GET" in allow_methods and "OPTIONS" in allow_methods
    assert "X-Request-ID" in response.headers.get("access-control-allow-headers", "")
    assert response.headers.get("x-request-id")