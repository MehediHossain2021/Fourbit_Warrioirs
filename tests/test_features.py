
from app.core.sessions import NightState
from app.features.calculator import build_facts


def make_session():
    session = NightState(session_id="feature-test")

    session.accounts = {
        "ACC001": {
            "customer_id": "CUST001",
            "balance": 100000,
        }
    }

    return session


def test_sim_swap_minutes():
    session = make_session()

    session.history = [
        {
            "seq": 2,
            "type": "SIM_SWAP",
            "account_id": "ACC001",
            "ts": "2026-12-10T09:30:00Z",
        }
    ]

    event = {
        "seq": 3,
        "type": "TRANSFER",
        "account_id": "ACC001",
        "amount": 60000,
        "ts": "2026-12-10T10:00:00Z",
    }

    facts = build_facts(session, event)

    assert facts["mins_since_sim_swap"] == 30


def test_new_payee_detection():
    session = make_session()

    event = {
        "seq": 2,
        "type": "TRANSFER",
        "account_id": "ACC001",
        "amount": 60000,
        "counterparty": {"account_id": "ACC002"},
        "ts": "2026-12-10T10:00:00Z",
    }

    facts = build_facts(session, event)

    assert facts["counterparty"]["is_new"] is True


def test_previous_payee_is_not_new():
    session = make_session()

    session.history = [
        {
            "seq": 2,
            "type": "TRANSFER",
            "account_id": "ACC001",
            "counterparty": {"account_id": "ACC002"},
            "ts": "2026-12-10T09:00:00Z",
        }
    ]

    event = {
        "seq": 3,
        "type": "TRANSFER",
        "account_id": "ACC001",
        "counterparty": {"account_id": "ACC002"},
        "ts": "2026-12-10T10:00:00Z",
    }

    facts = build_facts(session, event)

    assert facts["counterparty"]["is_new"] is False


def test_outgoing_payment_count():
    session = make_session()

    session.history = [
        {
            "seq": 2,
            "type": "BILL_PAY",
            "account_id": "ACC001",
            "ts": "2026-12-10T09:55:00Z",
        },
        {
            "seq": 3,
            "type": "CARD_TXN",
            "account_id": "ACC001",
            "ts": "2026-12-10T09:58:00Z",
        },
    ]

    event = {
        "seq": 4,
        "type": "TRANSFER",
        "account_id": "ACC001",
        "ts": "2026-12-10T10:00:00Z",
    }

    facts = build_facts(session, event)

    assert facts["out_count_10m"] == 2


def test_failed_login_count():
    session = make_session()

    session.history = [
        {
            "seq": 2,
            "type": "LOGIN",
            "account_id": "ACC001",
            "success": False,
            "ts": "2026-12-10T09:30:00Z",
        },
        {
            "seq": 3,
            "type": "LOGIN",
            "account_id": "ACC001",
            "status": "FAILED",
            "ts": "2026-12-10T09:40:00Z",
        },
        {
            "seq": 4,
            "type": "LOGIN",
            "account_id": "ACC001",
            "success": True,
            "ts": "2026-12-10T09:45:00Z",
        },
    ]

    event = {
        "seq": 5,
        "type": "TRANSFER",
        "account_id": "ACC001",
        "ts": "2026-12-10T10:00:00Z",
    }

    facts = build_facts(session, event)

    assert facts["failed_logins_45m"] == 2
