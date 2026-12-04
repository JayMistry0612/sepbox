import time

import jwt
import pytest
from fastapi.testclient import TestClient
import stellar_sdk.sep.stellar_web_authentication as sep10_sdk
from stellar_sdk import Keypair, TransactionEnvelope
from stellar_sdk.sep.stellar_web_authentication import build_challenge_transaction

from app.config import get_anchor_keypair, get_settings
from app.main import app

client = TestClient(app)


def test_sep10_full_auth_flow_json():
    user_kp = Keypair.random()
    settings = get_settings()

    challenge_res = client.get("/auth", params={"account": user_kp.public_key})
    assert challenge_res.status_code == 200
    challenge_data = challenge_res.json()
    assert challenge_data["network_passphrase"] == settings.stellar_network_passphrase

    tx_env = TransactionEnvelope.from_xdr(
        challenge_data["transaction"],
        network_passphrase=settings.stellar_network_passphrase,
    )
    tx_env.sign(user_kp)

    token_res = client.post("/auth", json={"transaction": tx_env.to_xdr()})
    assert token_res.status_code == 200
    token = token_res.json()["token"]

    claims = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    assert claims["sub"] == user_kp.public_key
    assert claims["iss"] == f"http://{settings.anchor_home_domain}/auth"
    assert claims["jti"] == tx_env.hash_hex()


def test_sep10_full_auth_flow_form_encoded():
    user_kp = Keypair.random()
    settings = get_settings()

    challenge_res = client.get("/auth", params={"account": user_kp.public_key})
    assert challenge_res.status_code == 200

    tx_env = TransactionEnvelope.from_xdr(
        challenge_res.json()["transaction"],
        network_passphrase=settings.stellar_network_passphrase,
    )
    tx_env.sign(user_kp)

    token_res = client.post(
        "/auth",
        data={"transaction": tx_env.to_xdr()},
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert token_res.status_code == 200
    claims = jwt.decode(token_res.json()["token"], settings.jwt_secret, algorithms=["HS256"])
    assert claims["sub"] == user_kp.public_key


def test_sep10_auth_flow_with_memo():
    user_kp = Keypair.random()
    settings = get_settings()

    challenge_res = client.get(
        "/auth",
        params={"account": user_kp.public_key, "memo": "123456789"},
    )
    assert challenge_res.status_code == 200

    tx_env = TransactionEnvelope.from_xdr(
        challenge_res.json()["transaction"],
        network_passphrase=settings.stellar_network_passphrase,
    )
    tx_env.sign(user_kp)

    token_res = client.post("/auth", json={"transaction": tx_env.to_xdr()})
    assert token_res.status_code == 200
    claims = jwt.decode(token_res.json()["token"], settings.jwt_secret, algorithms=["HS256"])
    assert claims["sub"] == f"{user_kp.public_key}:123456789"


def test_sep10_rejects_invalid_account():
    res = client.get("/auth", params={"account": "NOT_A_VALID_KEY"})
    assert res.status_code == 400
    assert "error" in res.json()


def test_sep10_rejects_unsigned_challenge():
    user_kp = Keypair.random()
    challenge_xdr = client.get("/auth", params={"account": user_kp.public_key}).json()["transaction"]

    res = client.post("/auth", json={"transaction": challenge_xdr})
    assert res.status_code == 400
    assert "error" in res.json()


def test_sep10_rejects_wrong_signer():
    user_kp = Keypair.random()
    attacker_kp = Keypair.random()
    settings = get_settings()

    challenge_xdr = client.get("/auth", params={"account": user_kp.public_key}).json()["transaction"]
    tx_env = TransactionEnvelope.from_xdr(
        challenge_xdr,
        network_passphrase=settings.stellar_network_passphrase,
    )
    tx_env.sign(attacker_kp)

    res = client.post("/auth", json={"transaction": tx_env.to_xdr()})
    assert res.status_code == 400
    assert "error" in res.json()


def test_sep10_rejects_malformed_xdr():
    res = client.post("/auth", json={"transaction": "not-valid-base64-xdr"})
    assert res.status_code == 400
    assert "error" in res.json()


@pytest.mark.parametrize(
    "bad_account",
    [
        "",
        "NOT_A_VALID_KEY",
        "G" + "A" * 55,
        Keypair.random().secret,
    ],
)
def test_sep10_rejects_invalid_stellar_account_ids(bad_account: str):
    res = client.get("/auth", params={"account": bad_account})
    assert res.status_code == 400
    assert "error" in res.json()


def test_sep10_rejects_anchor_signing_key_as_client_and_bad_memo_or_domain():
    anchor_pub = get_anchor_keypair().public_key
    res = client.get("/auth", params={"account": anchor_pub})
    assert res.status_code == 400
    assert "error" in res.json()

    user_pub = Keypair.random().public_key
    for bad_memo in ("-1", "abc", "١٢٣", str(2**64)):
        memo_res = client.get("/auth", params={"account": user_pub, "memo": bad_memo})
        assert memo_res.status_code == 400
        assert "error" in memo_res.json()

    for bad_domain in ("", "untrusted.example"):
        domain_res = client.get("/auth", params={"account": user_pub, "home_domain": bad_domain})
        assert domain_res.status_code == 400
        assert "error" in domain_res.json()


def test_sep10_rejects_tampered_client_and_server_signatures():
    user_kp = Keypair.random()
    attacker_kp = Keypair.random()
    settings = get_settings()

    challenge_xdr = client.get("/auth", params={"account": user_kp.public_key}).json()["transaction"]
    tx_env = TransactionEnvelope.from_xdr(
        challenge_xdr,
        network_passphrase=settings.stellar_network_passphrase,
    )
    tx_env.sign(user_kp)

    # Flip a byte in the client signature
    tampered_client = TransactionEnvelope.from_xdr(
        tx_env.to_xdr(),
        network_passphrase=settings.stellar_network_passphrase,
    )
    sig_bytes = bytearray(tampered_client.signatures[-1].signature)
    sig_bytes[0] ^= 0xFF
    tampered_client.signatures[-1].signature = bytes(sig_bytes)
    res_client = client.post("/auth", json={"transaction": tampered_client.to_xdr()})
    assert res_client.status_code == 400
    assert "error" in res_client.json()

    # Forged challenge signed by an attacker server keypair
    forged_xdr = build_challenge_transaction(
        server_secret=attacker_kp.secret,
        client_account_id=user_kp.public_key,
        home_domain=settings.anchor_home_domain,
        web_auth_domain=settings.anchor_home_domain,
        network_passphrase=settings.stellar_network_passphrase,
        timeout=settings.sep10_challenge_timeout,
    )
    forged_env = TransactionEnvelope.from_xdr(
        forged_xdr,
        network_passphrase=settings.stellar_network_passphrase,
    )
    forged_env.sign(user_kp)
    res_forged = client.post("/auth", json={"transaction": forged_env.to_xdr()})
    assert res_forged.status_code == 400
    assert "error" in res_forged.json()


def test_sep10_rejects_expired_challenge_transaction(monkeypatch):
    user_kp = Keypair.random()
    settings = get_settings()

    # Issue a challenge anchored far in the past so its time bounds are already expired
    past_epoch = float(int(time.time()) - 7200)
    with monkeypatch.context() as mp:
        mp.setattr(time, "time", lambda: past_epoch)
        if callable(getattr(sep10_sdk, "time", None)):
            mp.setattr(sep10_sdk, "time", lambda: past_epoch)
        challenge_res = client.get("/auth", params={"account": user_kp.public_key})
    assert challenge_res.status_code == 200

    tx_env = TransactionEnvelope.from_xdr(
        challenge_res.json()["transaction"],
        network_passphrase=settings.stellar_network_passphrase,
    )
    tx_env.sign(user_kp)

    expired_res = client.post("/auth", json={"transaction": tx_env.to_xdr()})
    assert expired_res.status_code == 400
    assert "error" in expired_res.json()


def test_sep10_protected_endpoints_reject_expired_tampered_and_invalid_subject_tokens():
    user_kp = Keypair.random()
    settings = get_settings()
    now = int(time.time())
    issuer = f"http://{settings.anchor_home_domain}/auth"

    expired_token = jwt.encode(
        {"iss": issuer, "sub": user_kp.public_key, "iat": now - 120, "exp": now - 60},
        settings.jwt_secret,
        algorithm="HS256",
    )
    expired_res = client.get("/sep12/customer", headers={"Authorization": f"Bearer {expired_token}"})
    assert expired_res.status_code == 401
    assert "expired" in expired_res.json()["detail"].lower()

    wrong_secret_token = jwt.encode(
        {"iss": issuer, "sub": user_kp.public_key, "iat": now, "exp": now + 300},
        "wrong-jwt-secret-key-at-least-32-bytes-long",
        algorithm="HS256",
    )
    wrong_secret_res = client.get(
        "/sep12/customer",
        headers={"Authorization": f"Bearer {wrong_secret_token}"},
    )
    assert wrong_secret_res.status_code == 401

    no_exp_token = jwt.encode(
        {"iss": issuer, "sub": user_kp.public_key, "iat": now},
        settings.jwt_secret,
        algorithm="HS256",
    )
    assert client.get("/sep12/customer", headers={"Authorization": f"Bearer {no_exp_token}"}).status_code == 401

    bad_subject_token = jwt.encode(
        {"iss": issuer, "sub": "NOT_A_STELLAR_ACCOUNT", "iat": now, "exp": now + 300},
        settings.jwt_secret,
        algorithm="HS256",
    )
    assert (
        client.get("/sep12/customer", headers={"Authorization": f"Bearer {bad_subject_token}"}).status_code
        == 401
    )

    bad_issuer_token = jwt.encode(
        {"iss": "https://evil.example/auth", "sub": user_kp.public_key, "iat": now, "exp": now + 300},
        settings.jwt_secret,
        algorithm="HS256",
    )
    assert (
        client.get("/sep12/customer", headers={"Authorization": f"Bearer {bad_issuer_token}"}).status_code
        == 401
    )

    # Tampered signature on an otherwise valid token
    valid_challenge = client.get("/auth", params={"account": user_kp.public_key}).json()["transaction"]
    tx_env = TransactionEnvelope.from_xdr(valid_challenge, settings.stellar_network_passphrase)
    tx_env.sign(user_kp)
    valid_token = client.post("/auth", json={"transaction": tx_env.to_xdr()}).json()["token"]
    header_part, payload_part, sig_part = valid_token.split(".")
    flipped_sig = ("A" if sig_part[0] != "A" else "B") + sig_part[1:]
    tampered_token = f"{header_part}.{payload_part}.{flipped_sig}"
    assert (
        client.get("/sep12/customer", headers={"Authorization": f"Bearer {tampered_token}"}).status_code
        == 401
    )