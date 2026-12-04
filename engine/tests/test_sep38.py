from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from stellar_sdk import Keypair, TransactionEnvelope

from app.config import get_anchor_keypair, get_settings
from app.main import app

client = TestClient(app)


def _get_sep10_auth_headers() -> dict[str, str]:
    kp = Keypair.random()
    settings = get_settings()
    challenge_xdr = client.get("/auth", params={"account": kp.public_key}).json()["transaction"]
    tx = TransactionEnvelope.from_xdr(challenge_xdr, settings.stellar_network_passphrase)
    tx.sign(kp)
    token = client.post("/auth", json={"transaction": tx.to_xdr()}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_sep38_info_lists_supported_assets():
    res = client.get("/sep38/info")
    assert res.status_code == 200
    assets = {a["asset"] for a in res.json()["assets"]}
    expected_usdc = f"stellar:USDC:{get_anchor_keypair().public_key}"
    assert {"iso4217:USD", "iso4217:NGN", "stellar:native", expected_usdc}.issubset(assets)


def test_sep38_indicative_prices():
    res = client.get(
        "/sep38/prices",
        params={"sell_asset": "iso4217:USD", "sell_amount": "100"},
    )
    assert res.status_code == 200
    buy_assets = res.json()["buy_assets"]
    assert len(buy_assets) >= 3
    assert all("price" in item and item["decimals"] == 7 for item in buy_assets)


def test_sep38_indicative_price_exact_decimal_math():
    usdc = f"stellar:USDC:{get_anchor_keypair().public_key}"
    res = client.get(
        "/sep38/price",
        params={
            "sell_asset": "iso4217:USD",
            "buy_asset": usdc,
            "sell_amount": "100",
            "context": "sep24",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert Decimal(body["sell_amount"]) == Decimal("100.0000000")
    assert Decimal(body["fee"]["total"]) == Decimal("0.5000000")
    assert Decimal(body["buy_amount"]) == Decimal("99.5000000")
    assert Decimal(body["price"]) == Decimal("1.0000000")

    bad_res = client.get(
        "/sep38/price",
        params={
            "sell_asset": "iso4217:USD",
            "buy_asset": usdc,
            "sell_amount": "100",
            "buy_amount": "99",
            "context": "sep24",
        },
    )
    assert bad_res.status_code == 400


def test_sep38_firm_quote_persists_and_enforces_owner_isolation():
    usdc = f"stellar:USDC:{get_anchor_keypair().public_key}"

    unauth = client.post(
        "/sep38/quote",
        json={
            "context": "sep24",
            "sell_asset": "iso4217:NGN",
            "buy_asset": usdc,
            "sell_amount": "160000",
        },
    )
    assert unauth.status_code == 401

    headers_owner = _get_sep10_auth_headers()
    headers_other = _get_sep10_auth_headers()

    create_res = client.post(
        "/sep38/quote",
        json={
            "context": "sep24",
            "sell_asset": "iso4217:NGN",
            "buy_asset": usdc,
            "sell_amount": "160000",
        },
        headers=headers_owner,
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["id"]
    assert created["expires_at"].endswith("Z")
    assert Decimal(created["buy_amount"]) == Decimal("99.5000000")

    fetch_owner = client.get(f"/sep38/quote/{created['id']}", headers=headers_owner)
    assert fetch_owner.status_code == 200
    assert fetch_owner.json()["id"] == created["id"]

    fetch_other = client.get(f"/sep38/quote/{created['id']}", headers=headers_other)
    assert fetch_other.status_code == 404


def test_sep38_rejects_excessive_quote_duration():
    usdc = f"stellar:USDC:{get_anchor_keypair().public_key}"
    headers = _get_sep10_auth_headers()

    res = client.post(
        "/sep38/quote",
        json={
            "context": "sep24",
            "sell_asset": "iso4217:USD",
            "buy_asset": usdc,
            "buy_amount": "50",
            "expire_after": "2099-01-01T00:00:00Z",
        },
        headers=headers,
    )
    assert res.status_code == 400


def test_sep38_rejects_unsupported_asset_pairs_and_context():
    usdc = f"stellar:USDC:{get_anchor_keypair().public_key}"
    headers = _get_sep10_auth_headers()

    for params in (
        {"sell_asset": "iso4217:EUR", "buy_asset": usdc, "sell_amount": "100", "context": "sep24"},
        {"sell_asset": "iso4217:USD", "buy_asset": "iso4217:EUR", "sell_amount": "100", "context": "sep24"},
        {"sell_asset": "iso4217:USD", "buy_asset": "iso4217:USD", "sell_amount": "100", "context": "sep24"},
        {"sell_asset": "iso4217:USD", "buy_asset": usdc, "sell_amount": "100", "context": "sep12"},
    ):
        price_res = client.get("/sep38/price", params=params)
        assert price_res.status_code == 400
        assert "error" in price_res.json()

        quote_res = client.post("/sep38/quote", json=params, headers=headers)
        assert quote_res.status_code == 400
        assert "error" in quote_res.json()

    assert client.get("/sep38/prices", params={"sell_asset": "iso4217:EUR", "sell_amount": "100"}).status_code == 400
    assert client.get("/sep38/prices", params={"buy_asset": "iso4217:EUR", "buy_amount": "100"}).status_code == 400


@pytest.mark.parametrize(
    "bad_amount",
    ["0", "0.0000000", "-1", "-0.0000001", "0.00000001", "NaN", "Infinity", "-Infinity", "abc", ""],
)
def test_sep38_rejects_non_positive_and_non_finite_amounts(bad_amount: str):
    usdc = f"stellar:USDC:{get_anchor_keypair().public_key}"
    headers = _get_sep10_auth_headers()

    sell_price = client.get(
        "/sep38/price",
        params={"sell_asset": "iso4217:USD", "buy_asset": usdc, "sell_amount": bad_amount, "context": "sep24"},
    )
    assert sell_price.status_code == 400

    buy_price = client.get(
        "/sep38/price",
        params={"sell_asset": "iso4217:USD", "buy_asset": usdc, "buy_amount": bad_amount, "context": "sep24"},
    )
    assert buy_price.status_code == 400

    prices_res = client.get(
        "/sep38/prices",
        params={"sell_asset": "iso4217:USD", "sell_amount": bad_amount},
    )
    assert prices_res.status_code == 400

    quote_res = client.post(
        "/sep38/quote",
        json={"context": "sep24", "sell_asset": "iso4217:USD", "buy_asset": usdc, "buy_amount": bad_amount},
        headers=headers,
    )
    assert quote_res.status_code == 400


def test_sep38_exact_decimal_precision_without_float_drift():
    usdc = f"stellar:USDC:{get_anchor_keypair().public_key}"
    headers = _get_sep10_auth_headers()

    # Values prone to IEEE-754 float representation drift (0.1, 0.3, 19.99, 100.1234567)
    small_res = client.get(
        "/sep38/price",
        params={"sell_asset": "iso4217:USD", "buy_asset": usdc, "sell_amount": "0.3", "context": "sep24"},
    )
    assert small_res.status_code == 200
    small_body = small_res.json()
    assert small_body["sell_amount"] == "0.3000000"
    assert small_body["fee"]["total"] == "0.0015000"
    assert small_body["buy_amount"] == "0.2985000"

    # Cross-asset 7-decimal rounding: 100.1234567 USD -> XLM (unit_price = 0.2500000)
    xlm_res = client.get(
        "/sep38/price",
        params={
            "sell_asset": "iso4217:USD",
            "buy_asset": "stellar:native",
            "sell_amount": "100.1234567",
            "context": "sep24",
        },
    )
    assert xlm_res.status_code == 200
    xlm_body = xlm_res.json()
    assert xlm_body["price"] == "0.2500000"
    assert xlm_body["sell_amount"] == "100.1234567"
    assert xlm_body["fee"]["total"] == "0.5006173"
    assert xlm_body["buy_amount"] == "398.4913576"

    # Reverse quote (buy_amount specified) persisted in Postgres Numeric(24, 7)
    firm_res = client.post(
        "/sep38/quote",
        json={
            "context": "sep24",
            "sell_asset": "iso4217:NGN",
            "buy_asset": usdc,
            "buy_amount": "123.4567891",
        },
        headers=headers,
    )
    assert firm_res.status_code == 201
    firm = firm_res.json()
    assert firm["price"] == "1600.0000000"
    assert firm["buy_amount"] == "123.4567891"
    assert firm["fee"]["total"] == "987.6543128"
    assert firm["sell_amount"] == "198518.5168728"

    fetched = client.get(f"/sep38/quote/{firm['id']}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["sell_amount"] == "198518.5168728"
    assert fetched.json()["buy_amount"] == "123.4567891"