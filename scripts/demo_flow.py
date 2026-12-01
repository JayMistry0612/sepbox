"""End-to-end live Stellar protocol runner for SEPBox.

Executes a full cryptographic lifecycle against a running SEPBox Anchor Engine:
  1. SEP-1  Discovery (`/.well-known/stellar.toml`)
  2. SEP-10 Ed25519 challenge-response authentication (`/auth`)
  3. SEP-12 Stateful KYC onboarding (`NEEDS_INFO` -> `ACCEPTED`)
  4. SEP-38 Indicative FX price + persisted firm quote (`NGN` -> `USDC`)
  5. SEP-24 Quoted interactive deposit + XLM withdrawal state machines

Run inside the engine container (zero host Python setup required):
  docker compose cp scripts/demo_flow.py engine:/tmp/demo_flow.py
  docker compose exec engine python /tmp/demo_flow.py
  docker compose exec engine python /tmp/demo_flow.py --json
  docker compose exec engine python /tmp/demo_flow.py --skip-withdraw
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
from typing import Any

import httpx
import tomllib
from stellar_sdk import Keypair, TransactionEnvelope


def step(title: str, *, json_mode: bool = False) -> None:
    if not json_mode:
        print(f"\n=== {title} ===")


def require_status(
    resp: httpx.Response,
    expected: int | tuple[int, ...],
    label: str,
    *,
    json_mode: bool = False,
) -> None:
    allowed = (expected,) if isinstance(expected, int) else expected
    if resp.status_code not in allowed:
        out = sys.stderr if json_mode else sys.stdout
        print(
            f"[FAIL] {label}: expected HTTP {allowed}, got {resp.status_code}", file=out
        )
        print(resp.text, file=out)
        sys.exit(1)


def run_demo(
    base_url: str,
    ngn_amount: str,
    xlm_withdraw_amount: str,
    json_mode: bool = False,
    skip_withdraw: bool = False,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    base_url = base_url.rstrip("/")
    user_kp = Keypair.random()

    def log(msg: str = "") -> None:
        if not json_mode:
            print(msg)

    def log_step(title: str) -> None:
        step(title, json_mode=json_mode)

    def check_status(
        resp: httpx.Response, expected: int | tuple[int, ...], label: str
    ) -> None:
        require_status(resp, expected, label, json_mode=json_mode)

    log(f"SEPBox Anchor URL : {base_url}")
    log(f"Ephemeral Wallet  : {user_kp.public_key}")

    client_cm = (
        contextlib.nullcontext(client)
        if client is not None
        else httpx.Client(base_url=base_url, timeout=10.0)
    )
    with client_cm as active_client:
        # 1. SEP-1 Discovery
        log_step("1. SEP-1 Anchor Discovery (/.well-known/stellar.toml)")
        toml_res = active_client.get("/.well-known/stellar.toml")
        check_status(toml_res, 200, "GET /.well-known/stellar.toml")
        stellar_toml = tomllib.loads(toml_res.text)
        signing_key = stellar_toml["SIGNING_KEY"]
        network_passphrase = stellar_toml["NETWORK_PASSPHRASE"]
        log(f"Network           : {network_passphrase}")
        log(f"Anchor Signing Key: {signing_key}")

        # 2. SEP-10 Real Ed25519 Web Authentication
        log_step("2. SEP-10 Cryptographic Login (/auth)")
        ch_res = active_client.get("/auth", params={"account": user_kp.public_key})
        check_status(ch_res, 200, "GET /auth")
        challenge_xdr = ch_res.json()["transaction"]

        tx_env = TransactionEnvelope.from_xdr(
            challenge_xdr, network_passphrase=network_passphrase
        )
        tx_env.sign(user_kp)

        token_res = active_client.post("/auth", json={"transaction": tx_env.to_xdr()})
        check_status(token_res, 200, "POST /auth")
        jwt_token = token_res.json()["token"]
        auth_headers = {"Authorization": f"Bearer {jwt_token}"}
        log(f"JWT Issued        : {jwt_token[:28]}... (HS256 verified)")

        # 3. SEP-12 Stateful KYC Onboarding
        log_step("3. SEP-12 KYC Lifecycle (/sep12/customer)")
        kyc_initial = active_client.get("/sep12/customer", headers=auth_headers)
        check_status(kyc_initial, 200, "GET /sep12/customer (initial)")
        log(f"Initial Status    : {kyc_initial.json()['status']}")

        kyc_put = active_client.put(
            "/sep12/customer",
            json={
                "first_name": "Amara",
                "last_name": "Okafor",
                "email_address": "amara.okafor@sepbox.dev",
            },
            headers=auth_headers,
        )
        check_status(kyc_put, 202, "PUT /sep12/customer")
        customer_id = kyc_put.json()["id"]

        kyc_verified = active_client.get("/sep12/customer", headers=auth_headers)
        check_status(kyc_verified, 200, "GET /sep12/customer (verified)")
        log(f"Customer ID       : {customer_id}")
        log(f"Updated Status    : {kyc_verified.json()['status']}")

        # 4. SEP-38 FX Price & Firm Quote
        log_step("4. SEP-38 FX Quote (iso4217:NGN -> stellar:USDC)")
        usdc_asset = f"stellar:USDC:{signing_key}"

        price_res = active_client.get(
            "/sep38/price",
            params={
                "sell_asset": "iso4217:NGN",
                "buy_asset": usdc_asset,
                "sell_amount": ngn_amount,
                "context": "sep24",
            },
        )
        check_status(price_res, 200, "GET /sep38/price")
        indicative = price_res.json()
        log(
            f"Indicative Quote  : {indicative['sell_amount']} NGN -> "
            f"{indicative['buy_amount']} USDC (fee: {indicative['fee']['total']} NGN)"
        )

        quote_res = active_client.post(
            "/sep38/quote",
            json={
                "context": "sep24",
                "sell_asset": "iso4217:NGN",
                "buy_asset": usdc_asset,
                "sell_amount": ngn_amount,
            },
            headers=auth_headers,
        )
        check_status(quote_res, 201, "POST /sep38/quote")
        quote = quote_res.json()
        log(f"Firm Quote ID     : {quote['id']} (expires {quote['expires_at']})")

        # 5. SEP-24 Quoted Interactive Deposit
        log_step("5. SEP-24 Quoted Deposit State Machine")
        dep_init = active_client.post(
            "/sep24/transactions/deposit/interactive",
            json={"asset_code": "USDC", "quote_id": quote["id"]},
            headers=auth_headers,
        )
        check_status(dep_init, 200, "POST /sep24/transactions/deposit/interactive")
        deposit_id = dep_init.json()["id"]
        log(f"Deposit TX ID     : {deposit_id}")

        deposit_states: list[str] = ["incomplete"]
        for _ in range(4):
            adv = active_client.post(
                f"/sep24/transactions/{deposit_id}/advance", headers=auth_headers
            )
            check_status(adv, 200, "POST /sep24/transactions/{id}/advance (deposit)")
            deposit_states.append(adv.json()["transaction"]["status"])

        dep_final = active_client.get(
            "/sep24/transaction", params={"id": deposit_id}, headers=auth_headers
        )
        check_status(dep_final, 200, "GET /sep24/transaction (deposit)")
        dep_tx = dep_final.json()["transaction"]
        log(f"Transitions       : {' -> '.join(deposit_states)}")
        log(f"Stellar TX Hash   : {dep_tx['stellar_transaction_id']}")

        result: dict[str, Any] = {
            "wallet_public_key": user_kp.public_key,
            "customer_id": customer_id,
            "quote_id": quote["id"],
            "deposit_id": deposit_id,
            "deposit_states": deposit_states,
        }

        # 6. SEP-24 Interactive Withdrawal
        if not skip_withdraw:
            log_step("6. SEP-24 Withdrawal State Machine (XLM)")
            wd_init = active_client.post(
                "/sep24/transactions/withdraw/interactive",
                json={"asset_code": "XLM", "amount": xlm_withdraw_amount},
                headers=auth_headers,
            )
            check_status(wd_init, 200, "POST /sep24/transactions/withdraw/interactive")
            withdraw_id = wd_init.json()["id"]

            wd_states: list[str] = ["incomplete"]
            for _ in range(4):
                adv = active_client.post(
                    f"/sep24/transactions/{withdraw_id}/advance", headers=auth_headers
                )
                check_status(
                    adv, 200, "POST /sep24/transactions/{id}/advance (withdrawal)"
                )
                wd_states.append(adv.json()["transaction"]["status"])

            wd_final = active_client.get(
                "/sep24/transaction", params={"id": withdraw_id}, headers=auth_headers
            )
            check_status(wd_final, 200, "GET /sep24/transaction (withdrawal)")
            wd_tx = wd_final.json()["transaction"]
            log(f"Withdrawal TX ID  : {withdraw_id}")
            log(f"Anchor Memo (ID)  : {wd_tx['withdraw_memo']}")
            log(f"Transitions       : {' -> '.join(wd_states)}")

            result["withdraw_id"] = withdraw_id
            result["withdraw_states"] = wd_states

            log(
                "\n[OK] Full SEP-1 -> SEP-10 -> SEP-12 -> SEP-38 -> SEP-24 lifecycle completed."
            )
        else:
            log(
                "\n[OK] Full SEP-1 -> SEP-10 -> SEP-12 -> SEP-38 -> SEP-24 deposit flow completed."
            )

        log(
            "Open http://localhost:3000 to inspect every captured request in the workbench."
        )

        if json_mode:
            print(json.dumps(result, indent=2))

        return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run a live end-to-end Stellar SEP flow against SEPBox."
    )
    parser.add_argument(
        "--base-url",
        default="http://localhost:8000",
        help="Base URL of the running SEPBox engine (default: http://localhost:8000)",
    )
    parser.add_argument(
        "--ngn-amount",
        default="160000",
        help="NGN sell_amount for the SEP-38 -> SEP-24 quoted deposit (default: 160000)",
    )
    parser.add_argument(
        "--xlm-amount",
        default="250",
        help="XLM amount for the SEP-24 withdrawal flow (default: 250)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Suppress step banners and print a single valid JSON object to stdout",
    )
    parser.add_argument(
        "--skip-withdraw",
        action="store_true",
        help="Run only the deposit flow (skip SEP-24 withdrawal)",
    )
    args = parser.parse_args()
    run_demo(
        base_url=args.base_url,
        ngn_amount=args.ngn_amount,
        xlm_withdraw_amount=args.xlm_amount,
        json_mode=args.json,
        skip_withdraw=args.skip_withdraw,
    )


if __name__ == "__main__":
    main()
