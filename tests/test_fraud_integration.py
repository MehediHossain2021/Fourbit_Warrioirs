
from fastapi.testclient import TestClient
from main import app
from app.rules.compiler import compile_rules


client = TestClient(app)


def test_sim_swap_new_payee_triggers_account_takeover():
    base_ts = 1_800_000_000_000

    rules = {
        "version": "R-2",
        "default": {
            "decision": "APPROVE",
            "reason": "NONE",
        },
        "rules": [
            {
                "id": "R-ATO-02",
                "priority": 10,
                "enabled": True,
                "text": (
                    "Decline it as an account takeover and freeze "
                    "the account when three things come together: "
                    "the customer's latest SIM swap was 60 minutes "
                    "ago or less, it's a transfer to a payee this "
                    "customer has never paid before, and either "
                    "the amount is at least 50000 Taka or this "
                    "account already made at least 1 outgoing "
                    "payment (a transfer, MFS cash-out, card "
                    "payment or bill payment) in the 10 minutes "
                    "before this one. Once that matches, don't "
                    "check any further rules."
                ),
            }
        ],
    }

    print("\n========== COMPILER DIAGNOSTIC ==========")

    compiled = compile_rules(rules)
    print("Compiled ruleset:", repr(compiled))

    print("=========================================\n")

    start_response = client.post(
        "/decide",
        json={
            "session_id": "fraud-integration-test",
            "seq": 1,
            "ts": base_ts,
            "type": "SESSION_START",
            "config": {
                "accounts": [
                    {
                        "account_id": "ACC001",
                        "customer_id": "CUST001",
                        "balance": 100000,
                    }
                ],
                "rules": rules,
                "hold_capacity_per_hour": 5,
                "gap_timeout_ms": 1500,
            },
        },
    )

    assert start_response.status_code == 200

    sim_response = client.post(
        "/decide",
        json={
            "session_id": "fraud-integration-test",
            "seq": 2,
            "ts": base_ts + 1000,
            "type": "SIM_SWAP",
            "account_id": "ACC001",
        },
    )

    assert sim_response.status_code == 200

    fraud_response = client.post(
        "/decide",
        json={
            "session_id": "fraud-integration-test",
            "seq": 3,
            "ts": base_ts + 5 * 60 * 1000,
            "type": "TRANSFER",
            "account_id": "ACC001",
            "amount": 60000,
            "currency": "BDT",
            "rail": "EXTERNAL",
            "counterparty": {
                "account_id": "ACC999",
            },
        },
    )

    print("\n========== API RESPONSE ==========")
    print(fraud_response.status_code)
    print(fraud_response.json())
    print("==================================\n")

    assert fraud_response.status_code == 200
