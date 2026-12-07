import time
import tomllib
from decimal import Decimal

import jwt
import pytest
from fastapi.testclient import TestClient
from stellar_sdk import Keypair, TransactionEnvelope

from app.config import get_anchor_keypair, get_settings
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_chaos_and_traffic():
    client.post("/admin/chaos/reset")
    client.delete("/admin/traffic")
    yield
    client.post("/admin/chaos/reset")
    client.delete("/admin/traffic")


def _authenticate_sep10(
    user_kp: Keypair | None = None,
    *,
    network_passphrase: str | None = None,
) -> tuple[Keypair, str, dict[str, str]]:
    kp = user_kp or Keypair.random()
    passphrase = network_passphrase or get_settings().stellar_network_passphrase

    challenge_res = client.get("/auth", params={"account": kp.public_key})
    assert challenge_res.status_code == 200
    challenge_data = challenge_res.json()
    assert challenge_data["network_passphrase"] == passphrase

    tx_env = TransactionEnvelope.from_xdr(
        challenge_data["transaction"],
        network_passphrase=passphrase,
    )
    tx_env.sign(kp)

    token_res = client.post("/auth", json={"transaction": tx_env.to_xdr()})
    assert token_res.status_code == 200
    token = token_res.json()["token"]
    return kp, token, {"Authorization": f"Bearer {token}"}


def test_full_sep_deposit_lifecycle_end_to_end():
    settings = get_settings()

    # 1. SEP-1 Discovery
    toml_res = client.get("/.well-known/stellar.toml")
    assert toml_res.status_code == 200
    assert toml_res.headers.get("content-type", "").startswith("text/plain")
    assert toml_res.headers.get("access-control-allow-origin") == "*"
    stellar_toml = tomllib.loads(toml_res.text)

    signing_key = stellar_toml["SIGNING_KEY"]
    network_passphrase = stellar_toml["NETWORK_PASSPHRASE"]
    assert signing_key == get_anchor_keypair().public_key
    assert network_passphrase == settings.stellar_network_passphrase
    assert stellar_toml["WEB_AUTH_ENDPOINT"].endswith("/auth")
    assert stellar_toml["TRANSFER_SERVER_SEP0024"].endswith("/sep24")
    assert stellar_toml["KYC_SERVER"].endswith("/sep12")
    assert stellar_toml["ANCHOR_QUOTE_SERVER"].endswith("/sep38")

    # 2. SEP-10 Challenge, Signing, and JWT Issuance
    user_kp, token, auth_headers = _authenticate_sep10(
        network_passphrase=network_passphrase
    )
    claims = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    assert claims["sub"] == user_kp.public_key

    # 3. SEP-12 KYC Customer Onboarding (GET -> PUT -> GET)
    kyc_initial = client.get("/sep12/customer", headers=auth_headers)
    assert kyc_initial.status_code == 200
    assert kyc_initial.json()["status"] == "NEEDS_INFO"

    kyc_put = client.put(
        "/sep12/customer",
        json={
            "first_name": "Amara",
            "last_name": "Okafor",
            "email_address": "amara.okafor@sepbox.dev",
        },
        headers=auth_headers,
    )
    assert kyc_put.status_code == 202
    customer_id = kyc_put.json()["id"]
    assert customer_id

    kyc_verified = client.get("/sep12/customer", headers=auth_headers)
    assert kyc_verified.status_code == 200
    assert kyc_verified.json()["id"] == customer_id
    assert kyc_verified.json()["status"] == "ACCEPTED"

    # 4. SEP-38 Indicative Price & Firm Quote
    usdc_asset = f"stellar:USDC:{signing_key}"
    price_res = client.get(
        "/sep38/price",
        params={
            "sell_asset": "iso4217:NGN",
            "buy_asset": usdc_asset,
            "sell_amount": "160000",
            "context": "sep24",
        },
    )
    assert price_res.status_code == 200
    price_body = price_res.json()
    assert Decimal(price_body["sell_amount"]) == Decimal("160000.0000000")
    assert Decimal(price_body["buy_amount"]) == Decimal("99.5000000")
    assert Decimal(price_body["fee"]["total"]) == Decimal("800.0000000")

    quote_res = client.post(
        "/sep38/quote",
        json={
            "context": "sep24",
            "sell_asset": "iso4217:NGN",
            "buy_asset": usdc_asset,
            "sell_amount": "160000",
        },
        headers=auth_headers,
    )
    assert quote_res.status_code == 201
    quote = quote_res.json()
    assert quote["id"]
    assert Decimal(quote["buy_amount"]) == Decimal("99.5000000")

    # 5. SEP-24 Quoted Deposit Creation, State Transitions, and Lookup
    deposit_init = client.post(
        "/sep24/transactions/deposit/interactive",
        json={"asset_code": "USDC", "quote_id": quote["id"]},
        headers=auth_headers,
    )
    assert deposit_init.status_code == 200
    init_body = deposit_init.json()
    assert init_body["type"] == "interactive_customer_info_needed"
    tx_id = init_body["id"]

    created_tx = client.get(
        "/sep24/transaction", params={"id": tx_id}, headers=auth_headers
    )
    assert created_tx.status_code == 200
    assert created_tx.json()["transaction"]["status"] == "incomplete"
    assert created_tx.json()["transaction"]["quote_id"] == quote["id"]

    for expected_status in (
        "pending_user_transfer_start",
        "pending_anchor",
        "pending_stellar",
        "completed",
    ):
        adv_res = client.post(
            f"/sep24/transactions/{tx_id}/advance", headers=auth_headers
        )
        assert adv_res.status_code == 200
        assert adv_res.json()["transaction"]["status"] == expected_status

    final_tx_res = client.get(
        "/sep24/transaction", params={"id": tx_id}, headers=auth_headers
    )
    assert final_tx_res.status_code == 200
    final_tx = final_tx_res.json()["transaction"]
    assert final_tx["kind"] == "deposit"
    assert final_tx["status"] == "completed"
    assert final_tx["completed_at"] is not None
    assert len(final_tx["stellar_transaction_id"]) == 64
    assert Decimal(final_tx["amount_in"]) == Decimal("160000.0000000")
    assert Decimal(final_tx["amount_out"]) == Decimal("99.5000000")

    listed_res = client.get(
        "/sep24/transactions", params={"asset_code": "USDC"}, headers=auth_headers
    )
    assert listed_res.status_code == 200
    assert any(item["id"] == tx_id for item in listed_res.json()["transactions"])


def test_full_sep_withdrawal_lifecycle_end_to_end():
    _, _, auth_headers = _authenticate_sep10()
    _, _, other_headers = _authenticate_sep10()

    withdraw_init = client.post(
        "/sep24/transactions/withdraw/interactive",
        json={"asset_code": "XLM", "amount": "250"},
        headers=auth_headers,
    )
    assert withdraw_init.status_code == 200
    init_body = withdraw_init.json()
    assert init_body["type"] == "interactive_customer_info_needed"
    tx_id = init_body["id"]

    initial_lookup = client.get(
        "/sep24/transaction", params={"id": tx_id}, headers=auth_headers
    )
    assert initial_lookup.status_code == 200
    initial_tx = initial_lookup.json()["transaction"]
    assert initial_tx["kind"] == "withdrawal"
    assert initial_tx["status"] == "incomplete"
    assert initial_tx["asset_code"] == "XLM"
    assert initial_tx["withdraw_anchor_account"] == get_anchor_keypair().public_key
    assert initial_tx["withdraw_memo"].isdigit()
    assert initial_tx["withdraw_memo_type"] == "id"
    assert Decimal(initial_tx["amount_in"]) == Decimal("250.0000000")
    assert Decimal(initial_tx["amount_fee"]) == Decimal("1.2500000")
    assert Decimal(initial_tx["amount_out"]) == Decimal("248.7500000")

    for expected_status in (
        "pending_user_transfer_start",
        "pending_anchor",
        "pending_external",
        "completed",
    ):
        adv_res = client.post(
            f"/sep24/transactions/{tx_id}/advance", headers=auth_headers
        )
        assert adv_res.status_code == 200
        assert adv_res.json()["transaction"]["status"] == expected_status

    completed_lookup = client.get(
        "/sep24/transaction", params={"id": tx_id}, headers=auth_headers
    )
    assert completed_lookup.status_code == 200
    completed_tx = completed_lookup.json()["transaction"]
    assert completed_tx["status"] == "completed"
    assert completed_tx["completed_at"] is not None
    assert len(completed_tx["stellar_transaction_id"]) == 64

    # Cross-account isolation on SEP-24 transaction lookup
    assert (
        client.get(
            "/sep24/transaction", params={"id": tx_id}, headers=other_headers
        ).status_code
        == 404
    )


def test_chaos_503_fault_injection_and_recovery_lifecycle():
    _, _, auth_headers = _authenticate_sep10()

    assert client.get("/sep24/info").status_code == 200
    assert client.get("/sep38/info").status_code == 200

    enable_res = client.put(
        "/admin/chaos",
        json={
            "enabled": True,
            "target_prefix": "/sep24",
            "error_rate": 1.0,
            "error_status": 503,
            "error_message": "Simulated SEP-24 outage",
        },
    )
    assert enable_res.status_code == 200
    assert enable_res.json()["enabled"] is True

    # Target prefix routes fail with injected 503 and chaos headers
    faulted_info = client.get("/sep24/info", headers={"X-Request-ID": "e2e-chaos-503"})
    assert faulted_info.status_code == 503
    assert faulted_info.headers.get("x-sepbox-chaos-injected") == "true"
    assert faulted_info.headers.get("x-request-id") == "e2e-chaos-503"
    assert faulted_info.json() == {
        "error": "Simulated SEP-24 outage",
        "chaos_injected": True,
    }

    faulted_deposit = client.post(
        "/sep24/transactions/deposit/interactive",
        json={"asset_code": "USDC", "amount": "50"},
        headers=auth_headers,
    )
    assert faulted_deposit.status_code == 503
    assert faulted_deposit.headers.get("x-sepbox-chaos-injected") == "true"

    # Non-matching SEP routes and protected control-plane routes remain healthy
    for ok_res in (
        client.get("/sep38/info"),
        client.get("/sep12/customer", headers=auth_headers),
        client.get("/.well-known/stellar.toml"),
        client.get("/health"),
        client.get("/ready"),
        client.get("/admin/chaos"),
    ):
        assert ok_res.status_code == 200
        assert "x-sepbox-chaos-injected" not in ok_res.headers

    # Reset chaos and confirm immediate recovery
    reset_res = client.post("/admin/chaos/reset")
    assert reset_res.status_code == 200
    assert reset_res.json()["enabled"] is False

    recovered_info = client.get("/sep24/info")
    assert recovered_info.status_code == 200
    assert "x-sepbox-chaos-injected" not in recovered_info.headers

    recovered_deposit = client.post(
        "/sep24/transactions/deposit/interactive",
        json={"asset_code": "USDC", "amount": "50"},
        headers=auth_headers,
    )
    assert recovered_deposit.status_code == 200
    assert "x-sepbox-chaos-injected" not in recovered_deposit.headers
    assert recovered_deposit.json()["id"]


def test_chaos_corrupt_json_injection_and_recovery():
    baseline = client.get("/sep38/info")
    assert baseline.status_code == 200
    assert "assets" in baseline.json()

    enable_res = client.put(
        "/admin/chaos",
        json={
            "enabled": True,
            "target_prefix": "/sep38",
            "corrupt_json": True,
        },
    )
    assert enable_res.status_code == 200

    corrupt_info = client.get("/sep38/info")
    assert corrupt_info.status_code == 200
    assert corrupt_info.headers.get("x-sepbox-chaos-injected") == "true"
    with pytest.raises(ValueError):
        corrupt_info.json()

    corrupt_price = client.get(
        "/sep38/price",
        params={
            "sell_asset": "iso4217:USD",
            "buy_asset": "stellar:native",
            "sell_amount": "10",
            "context": "sep24",
        },
    )
    assert corrupt_price.status_code == 200
    assert corrupt_price.headers.get("x-sepbox-chaos-injected") == "true"
    with pytest.raises(ValueError):
        corrupt_price.json()

    # Non-matching route remains unaffected
    sep24_res = client.get("/sep24/info")
    assert sep24_res.status_code == 200
    assert "x-sepbox-chaos-injected" not in sep24_res.headers
    assert "deposit" in sep24_res.json()

    # Reset and confirm valid JSON payloads immediately resume
    reset_res = client.post("/admin/chaos/reset")
    assert reset_res.status_code == 200
    assert reset_res.json()["corrupt_json"] is False

    recovered_info = client.get("/sep38/info")
    assert recovered_info.status_code == 200
    assert "x-sepbox-chaos-injected" not in recovered_info.headers
    assert "assets" in recovered_info.json()


def test_sep10_auth_guardrails_on_protected_sep12_and_sep24_routes():
    user_kp, valid_token, _ = _authenticate_sep10()
    settings = get_settings()
    now = int(time.time())
    issuer = f"http://{settings.anchor_home_domain}/auth"

    header_part, payload_part, sig_part = valid_token.split(".")
    flipped_sig = ("A" if sig_part[0] != "A" else "B") + sig_part[1:]
    tampered_token = f"{header_part}.{payload_part}.{flipped_sig}"

    expired_token = jwt.encode(
        {"iss": issuer, "sub": user_kp.public_key, "iat": now - 120, "exp": now - 10},
        settings.jwt_secret,
        algorithm="HS256",
    )
    wrong_secret_token = jwt.encode(
        {"iss": issuer, "sub": user_kp.public_key, "iat": now, "exp": now + 300},
        "wrong-jwt-secret-key-at-least-32-bytes-long",
        algorithm="HS256",
    )
    bad_subject_token = jwt.encode(
        {"iss": issuer, "sub": "INVALID_STELLAR_KEY", "iat": now, "exp": now + 300},
        settings.jwt_secret,
        algorithm="HS256",
    )

    bad_header_sets: list[dict[str, str]] = [
        {},
        {"Authorization": "Basic dXNlcjpwYXNz"},
        {"Authorization": "Bearer "},
        {"Authorization": "Bearer not.a.jwt"},
        {"Authorization": f"Bearer {tampered_token}"},
        {"Authorization": f"Bearer {expired_token}"},
        {"Authorization": f"Bearer {wrong_secret_token}"},
        {"Authorization": f"Bearer {bad_subject_token}"},
    ]

    for bad_headers in bad_header_sets:
        assert client.get("/sep12/customer", headers=bad_headers).status_code == 401
        assert (
            client.put(
                "/sep12/customer",
                json={"first_name": "Ada"},
                headers=bad_headers,
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/sep24/transactions/deposit/interactive",
                json={"asset_code": "USDC", "amount": "50"},
                headers=bad_headers,
            ).status_code
            == 401
        )
        assert (
            client.post(
                "/sep24/transactions/withdraw/interactive",
                json={"asset_code": "XLM", "amount": "50"},
                headers=bad_headers,
            ).status_code
            == 401
        )
        assert (
            client.get(
                "/sep24/transaction",
                params={"id": "nonexistent"},
                headers=bad_headers,
            ).status_code
            == 401
        )
        assert (
            client.get(
                "/sep24/transactions",
                params={"asset_code": "USDC"},
                headers=bad_headers,
            ).status_code
            == 401
        )
