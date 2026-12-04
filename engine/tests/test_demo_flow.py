from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any
from unittest.mock import patch

import httpx
import pytest
from stellar_sdk import Account, Keypair, TransactionBuilder

# Add scripts directory to path to import demo_flow (host repo or Docker /scripts mount)
_TEST_FILE = Path(__file__).resolve()
for _candidate in (
    _TEST_FILE.parent.parent.parent / "scripts",
    _TEST_FILE.parent.parent / "scripts",
    Path("/scripts"),
):
    if (_candidate / "demo_flow.py").is_file():
        _candidate_str = str(_candidate)
        if _candidate_str not in sys.path:
            sys.path.insert(0, _candidate_str)
        break

import demo_flow


@pytest.fixture
def mock_stellar_env():
    server_kp = Keypair.random()
    network_passphrase = "Test SDF Network ; September 2015"
    account = Account(account=server_kp.public_key, sequence=0)
    tx = (
        TransactionBuilder(
            source_account=account,
            network_passphrase=network_passphrase,
            base_fee=100,
        )
        .append_manage_data_op("auth", b"challenge")
        .set_timeout(300)
        .build()
    )
    tx.sign(server_kp)
    challenge_xdr = tx.to_xdr()

    toml_content = (
        f'SIGNING_KEY = "{server_kp.public_key}"\n'
        f'NETWORK_PASSPHRASE = "{network_passphrase}"\n'
    )

    return {
        "server_kp": server_kp,
        "network_passphrase": network_passphrase,
        "challenge_xdr": challenge_xdr,
        "toml_content": toml_content,
    }


def create_mock_transport(
    env: dict[str, Any], call_records: list[dict[str, Any]]
) -> httpx.MockTransport:
    dep_advance_count = 0
    wd_advance_count = 0

    deposit_statuses = [
        "pending_user_transfer_start",
        "pending_anchor",
        "pending_stellar",
        "completed",
    ]
    withdraw_statuses = [
        "pending_user_transfer_start",
        "pending_anchor",
        "pending_stellar",
        "completed",
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal dep_advance_count, wd_advance_count
        call_records.append({"method": request.method, "url": str(request.url)})

        path = request.url.path

        if path == "/.well-known/stellar.toml":
            return httpx.Response(200, text=env["toml_content"])

        if path == "/auth":
            if request.method == "GET":
                return httpx.Response(200, json={"transaction": env["challenge_xdr"]})
            elif request.method == "POST":
                return httpx.Response(
                    200, json={"token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.dummy"}
                )

        if path == "/sep12/customer":
            if request.method == "GET":
                status = "ACCEPTED" if call_records else "NEEDS_INFO"
                return httpx.Response(200, json={"status": status, "id": "cust-uuid-1"})
            elif request.method == "PUT":
                return httpx.Response(
                    202, json={"id": "cust-uuid-1", "status": "ACCEPTED"}
                )

        if path == "/sep38/price":
            return httpx.Response(
                200,
                json={
                    "sell_amount": "160000",
                    "buy_amount": "100.0",
                    "fee": {"total": "1600"},
                },
            )

        if path == "/sep38/quote":
            return httpx.Response(
                201,
                json={
                    "id": "quote-uuid-38",
                    "expires_at": "2026-11-30T16:00:00Z",
                },
            )

        if path == "/sep24/transactions/deposit/interactive":
            return httpx.Response(200, json={"id": "dep-tx-123"})

        if path == "/sep24/transactions/dep-tx-123/advance":
            status = deposit_statuses[min(dep_advance_count, len(deposit_statuses) - 1)]
            dep_advance_count += 1
            return httpx.Response(200, json={"transaction": {"status": status}})

        if path == "/sep24/transactions/withdraw/interactive":
            return httpx.Response(200, json={"id": "wd-tx-456"})

        if path == "/sep24/transactions/wd-tx-456/advance":
            status = withdraw_statuses[
                min(wd_advance_count, len(withdraw_statuses) - 1)
            ]
            wd_advance_count += 1
            return httpx.Response(200, json={"transaction": {"status": status}})

        if path == "/sep24/transaction":
            tx_id = request.url.params.get("id")
            if tx_id == "dep-tx-123":
                return httpx.Response(
                    200,
                    json={
                        "transaction": {
                            "id": "dep-tx-123",
                            "stellar_transaction_id": "0xdeadbeef123456",
                            "status": "completed",
                        }
                    },
                )
            if tx_id == "wd-tx-456":
                return httpx.Response(
                    200,
                    json={
                        "transaction": {
                            "id": "wd-tx-456",
                            "withdraw_memo": "memo-memo-789",
                            "status": "completed",
                        }
                    },
                )

        return httpx.Response(404, text=f"Not found: {path}")

    return httpx.MockTransport(handler)


def test_cli_argument_parsing():
    """Verify CLI argument defaults and flag parsing."""
    with patch("sys.argv", ["demo_flow.py"]), patch("demo_flow.run_demo") as mock_run:
        demo_flow.main()
        mock_run.assert_called_once_with(
            base_url="http://localhost:8000",
            ngn_amount="160000",
            xlm_withdraw_amount="250",
            json_mode=False,
            skip_withdraw=False,
        )

    with (
        patch("sys.argv", ["demo_flow.py", "--json", "--skip-withdraw"]),
        patch("demo_flow.run_demo") as mock_run,
    ):
        demo_flow.main()
        mock_run.assert_called_once_with(
            base_url="http://localhost:8000",
            ngn_amount="160000",
            xlm_withdraw_amount="250",
            json_mode=True,
            skip_withdraw=True,
        )

    with (
        patch(
            "sys.argv",
            [
                "demo_flow.py",
                "--base-url",
                "http://engine:8000",
                "--ngn-amount",
                "50000",
                "--xlm-amount",
                "100",
                "--json",
            ],
        ),
        patch("demo_flow.run_demo") as mock_run,
    ):
        demo_flow.main()
        mock_run.assert_called_once_with(
            base_url="http://engine:8000",
            ngn_amount="50000",
            xlm_withdraw_amount="100",
            json_mode=True,
            skip_withdraw=False,
        )


def test_require_status_handling(capsys):
    """Verify require_status handles match and failure conditions cleanly."""
    resp_200 = httpx.Response(200, text="OK")
    resp_404 = httpx.Response(404, text="Not Found")

    # Should not exit on 200
    demo_flow.require_status(resp_200, 200, "test_ok")
    demo_flow.require_status(resp_200, (200, 201), "test_tuple_ok")

    # Exit on 404 in normal mode -> stdout
    with pytest.raises(SystemExit) as exc_info:
        demo_flow.require_status(resp_404, 200, "test_fail", json_mode=False)
    assert exc_info.value.code == 1
    captured = capsys.readouterr()
    assert "[FAIL] test_fail: expected HTTP (200,), got 404" in captured.out

    # Exit on 404 in json mode -> stderr
    with pytest.raises(SystemExit) as exc_info:
        demo_flow.require_status(resp_404, 200, "test_fail_json", json_mode=True)
    assert exc_info.value.code == 1
    captured = capsys.readouterr()
    assert "[FAIL] test_fail_json: expected HTTP (200,), got 404" in captured.err


def test_step_banner_suppression(capsys):
    """Verify step banners are suppressed in json_mode."""
    demo_flow.step("Sample Step", json_mode=False)
    out = capsys.readouterr().out
    assert "=== Sample Step ===" in out

    demo_flow.step("Sample Step", json_mode=True)
    out_json = capsys.readouterr().out
    assert out_json == ""


def test_run_demo_human_readable_full_flow(mock_stellar_env, capsys):
    """Verify default human-readable mode prints step banners and returns full result."""
    calls = []
    transport = create_mock_transport(mock_stellar_env, calls)
    client = httpx.Client(base_url="http://localhost:8000", transport=transport)

    result = demo_flow.run_demo(
        base_url="http://localhost:8000",
        ngn_amount="160000",
        xlm_withdraw_amount="250",
        json_mode=False,
        skip_withdraw=False,
        client=client,
    )

    captured = capsys.readouterr().out
    assert "=== 1. SEP-1 Anchor Discovery" in captured
    assert "=== 2. SEP-10 Cryptographic Login" in captured
    assert "=== 3. SEP-12 KYC Lifecycle" in captured
    assert "=== 4. SEP-38 FX Quote" in captured
    assert "=== 5. SEP-24 Quoted Deposit State Machine" in captured
    assert "=== 6. SEP-24 Withdrawal State Machine (XLM)" in captured
    assert (
        "[OK] Full SEP-1 -> SEP-10 -> SEP-12 -> SEP-38 -> SEP-24 lifecycle completed."
        in captured
    )

    assert result["wallet_public_key"].startswith("G")
    assert result["customer_id"] == "cust-uuid-1"
    assert result["quote_id"] == "quote-uuid-38"
    assert result["deposit_id"] == "dep-tx-123"
    assert result["deposit_states"] == [
        "incomplete",
        "pending_user_transfer_start",
        "pending_anchor",
        "pending_stellar",
        "completed",
    ]
    assert result["withdraw_id"] == "wd-tx-456"
    assert result["withdraw_states"] == [
        "incomplete",
        "pending_user_transfer_start",
        "pending_anchor",
        "pending_stellar",
        "completed",
    ]


def test_run_demo_json_mode_full_flow(mock_stellar_env, capsys):
    """Verify --json outputs a single valid JSON object with all required keys."""
    calls = []
    transport = create_mock_transport(mock_stellar_env, calls)
    client = httpx.Client(base_url="http://localhost:8000", transport=transport)

    result = demo_flow.run_demo(
        base_url="http://localhost:8000",
        ngn_amount="160000",
        xlm_withdraw_amount="250",
        json_mode=True,
        skip_withdraw=False,
        client=client,
    )

    captured = capsys.readouterr().out
    assert "===" not in captured
    assert "SEPBox Anchor URL" not in captured
    assert "[OK]" not in captured

    # Must be valid JSON parseable directly
    parsed = json.loads(captured)
    assert parsed == result
    assert parsed["wallet_public_key"].startswith("G")
    assert parsed["customer_id"] == "cust-uuid-1"
    assert parsed["quote_id"] == "quote-uuid-38"
    assert parsed["deposit_id"] == "dep-tx-123"
    assert parsed["deposit_states"] == [
        "incomplete",
        "pending_user_transfer_start",
        "pending_anchor",
        "pending_stellar",
        "completed",
    ]
    assert parsed["withdraw_id"] == "wd-tx-456"
    assert parsed["withdraw_states"] == [
        "incomplete",
        "pending_user_transfer_start",
        "pending_anchor",
        "pending_stellar",
        "completed",
    ]


def test_run_demo_skip_withdraw_mode(mock_stellar_env, capsys):
    """Verify --skip-withdraw bypasses withdrawal endpoints and omits withdraw keys."""
    calls = []
    transport = create_mock_transport(mock_stellar_env, calls)
    client = httpx.Client(base_url="http://localhost:8000", transport=transport)

    result = demo_flow.run_demo(
        base_url="http://localhost:8000",
        ngn_amount="160000",
        xlm_withdraw_amount="250",
        json_mode=True,
        skip_withdraw=True,
        client=client,
    )

    captured = capsys.readouterr().out
    parsed = json.loads(captured)
    assert parsed == result

    # Verify withdrawal endpoints were never called
    for call in calls:
        assert "/sep24/transactions/withdraw/interactive" not in call["url"]
        assert "wd-tx-456" not in call["url"]

    # Verify deposit keys exist
    assert "wallet_public_key" in parsed
    assert "customer_id" in parsed
    assert "quote_id" in parsed
    assert "deposit_id" in parsed
    assert "deposit_states" in parsed

    # Verify withdraw keys are NOT present
    assert "withdraw_id" not in parsed
    assert "withdraw_states" not in parsed
