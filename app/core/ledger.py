
from datetime import datetime
from zoneinfo import ZoneInfo
from typing import Any


INCOMING_TYPES = {"SALARY_CREDIT", "REMITTANCE_IN"}
OUTGOING_TYPES = {
    "BILL_PAY",
    "CARD_TXN",
    "MFS_CASHOUT",
    "TRANSFER",
}


def get_available_balance(session: Any, account_id: str) -> int:
    account = session.accounts.get(account_id)

    if account is None:
        raise ValueError("UNKNOWN_ACCOUNT")

    return account["balance"]


def hold_hour_key(event: dict) -> str:
    timestamp = datetime.fromisoformat(
        event["ts"].replace("Z", "+00:00")
    )
    dhaka_time = timestamp.astimezone(ZoneInfo("Asia/Dhaka"))

    return dhaka_time.strftime("%Y-%m-%d-%H")


def can_accept_hold(session: Any, event: dict) -> bool:
    capacity = session.hold_capacity_per_hour

    if capacity <= 0:
        return False

    hour = hold_hour_key(event)
    used = session.hold_usage.get(hour, 0)

    return used < capacity


def credit_account(
    session: Any,
    account_id: str,
    amount: int
) -> int:
    if account_id not in session.accounts:
        raise ValueError("UNKNOWN_ACCOUNT")

    if amount <= 0:
        raise ValueError("INVALID_AMOUNT")

    session.accounts[account_id]["balance"] += amount

    return session.accounts[account_id]["balance"]



def apply_money_effect(
    session: Any,
    event: dict,
    decision: dict | str
) -> int:
    account_id = event["account_id"]
    amount = event.get("amount", 0)

    if account_id not in session.accounts:
        raise ValueError("UNKNOWN_ACCOUNT")

    if (
        not isinstance(amount, (int, float))
        or isinstance(amount, bool)
        or amount <= 0
    ):
        raise ValueError("INVALID_AMOUNT")

    account = session.accounts[account_id]
    event_type = event.get("type")

    decision_name = (
        decision["decision"]
        if isinstance(decision, dict)
        else decision
    )

    # Incoming money always credits the account.
    if event_type in INCOMING_TYPES:
        return credit_account(session, account_id, amount)

    if account_id in session.frozen_accounts:
        raise ValueError("ACCOUNT_FROZEN")

    if account["balance"] < amount:
        raise ValueError("INSUFFICIENT_FUNDS")

    # Validate internal receiver before changing sender balance.
    receiver_id = None

    if (
        event_type == "TRANSFER"
        and event.get("rail") == "INTERNAL"
        and decision_name in {"APPROVE", "HOLD"}
    ):
        counterparty = event.get("counterparty") or {}
        receiver_id = counterparty.get("account_id")

        if receiver_id not in session.accounts:
            raise ValueError("UNKNOWN_ACCOUNT")

    if decision_name == "DECLINE":
        return account["balance"]

    if decision_name == "APPROVE":
        account["balance"] -= amount

        if receiver_id is not None:
            session.accounts[receiver_id]["balance"] += amount

        return account["balance"]

    if decision_name == "HOLD":
        if not can_accept_hold(session, event):
            return apply_money_effect(session, event, "APPROVE")

        account["balance"] -= amount

        seq = event["seq"]

        session.holds[seq] = {
            "event": event.copy(),
            "account_id": account_id,
            "amount": amount,
            "status": "OPEN",
        }

        hour = hold_hour_key(event)
        session.hold_usage[hour] = (
            session.hold_usage.get(hour, 0) + 1
        )

        return account["balance"]

    raise ValueError("INVALID_DECISION")

    account_id = event["account_id"]
    amount = event.get("amount", 0)

    if account_id not in session.accounts:
        raise ValueError("UNKNOWN_ACCOUNT")

    if not isinstance(amount, (int, float)) or isinstance(amount, bool):
        raise ValueError("INVALID_AMOUNT")

    if amount <= 0:
        raise ValueError("INVALID_AMOUNT")

    account = session.accounts[account_id]
    event_type = event.get("type")

    if isinstance(decision, dict):
        decision_name = decision["decision"]
    else:
        decision_name = decision

    # Incoming money always credits the account.
    if event_type in INCOMING_TYPES:
        return credit_account(session, account_id, amount)

    # Frozen accounts cannot send money.
    if account_id in session.frozen_accounts:
        raise ValueError("ACCOUNT_FROZEN")

    # Insufficient balance must never create a negative balance.
    if account["balance"] < amount:
        raise ValueError("INSUFFICIENT_FUNDS")

    if decision_name == "DECLINE":
        return account["balance"]

    if decision_name == "APPROVE":
        account["balance"] -= amount

        if event_type == "TRANSFER":
            counterparty = event.get("counterparty", {})

            if event.get("rail") == "INTERNAL":
                receiver_id = counterparty.get("account_id")

                if receiver_id not in session.accounts:
                    raise ValueError("UNKNOWN_ACCOUNT")

                session.accounts[receiver_id]["balance"] += amount

            counterparty["confirmed_fraud"] = (
                counterparty.get("confirmed_fraud", False)
            )

        return account["balance"]

    if decision_name == "HOLD":
        # Capacity overflow converts HOLD into APPROVE.
        if not can_accept_hold(session, event):
            return apply_money_effect(session, event, "APPROVE")

        account["balance"] -= amount

        seq = event["seq"]

        session.holds[seq] = {
            "event": event.copy(),
            "account_id": account_id,
            "amount": amount,
            "status": "OPEN",
        }

        hour = hold_hour_key(event)
        session.hold_usage[hour] = (
            session.hold_usage.get(hour, 0) + 1
        )

        return account["balance"]

    raise ValueError("INVALID_DECISION")


def apply_analyst_verdict(
    session: Any,
    event: dict
) -> bool:
    ref_seq = event["ref_seq"]
    verdict = event["verdict"]

    hold = session.holds.get(ref_seq)

    if hold is None or hold["status"] != "OPEN":
        return False

    original_event = hold["event"]
    account_id = hold["account_id"]
    amount = hold["amount"]

    if verdict == "FRAUD":
        session.accounts[account_id]["balance"] += amount

        if original_event.get("type") == "TRANSFER":
            counterparty = original_event.get("counterparty", {})
            counterparty["confirmed_fraud"] = True

    elif verdict == "LEGIT":
        if (
            original_event.get("type") == "TRANSFER"
            and original_event.get("rail") == "INTERNAL"
        ):
            receiver_id = original_event["counterparty"]["account_id"]

            if receiver_id not in session.accounts:
                raise ValueError("UNKNOWN_ACCOUNT")

            session.accounts[receiver_id]["balance"] += amount

    else:
        raise ValueError("INVALID_VERDICT")

    hold["status"] = verdict

    return True


def freeze_account(session: Any, account_id: str) -> None:
    if account_id not in session.accounts:
        raise ValueError("UNKNOWN_ACCOUNT")

    session.frozen_accounts.add(account_id)
