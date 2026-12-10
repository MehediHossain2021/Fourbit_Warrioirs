
from datetime import datetime
from zoneinfo import ZoneInfo
from typing import Any


INCOMING_TYPES = {"SALARY_CREDIT", "REMITTANCE_IN"}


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


def apply_money_effect(
    session: Any,
    event: dict,
    decision: dict | str
) -> int:
    """
    Apply APPROVE, HOLD or DECLINE to a money-out event.
    Returns the sender's available balance after the event.
    """
    account_id = event["account_id"]
    amount = event["amount"]
    account = session.accounts[account_id]

    if isinstance(decision, dict):
        decision_name = decision["decision"]
    else:
        decision_name = decision

    if decision_name == "DECLINE":
        return account["balance"]

    if decision_name == "APPROVE":
        account["balance"] -= amount

        if (
            event.get("type") == "TRANSFER"
            and event.get("rail") == "INTERNAL"
        ):
            receiver_id = event["counterparty"]["account_id"]
            session.accounts[receiver_id]["balance"] += amount

        return account["balance"]

    if decision_name == "HOLD":
        if not can_accept_hold(session, event):
            raise ValueError("HOLD_CAPACITY_EXCEEDED")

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
    """
    Resolve a previously held money event.
    FRAUD releases the reservation.
    LEGIT captures it permanently.
    """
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

    elif verdict == "LEGIT":
        if (
            original_event.get("type") == "TRANSFER"
            and original_event.get("rail") == "INTERNAL"
        ):
            receiver_id = original_event["counterparty"]["account_id"]
            session.accounts[receiver_id]["balance"] += amount

    else:
        raise ValueError("INVALID_VERDICT")

    hold["status"] = verdict
    return True


def freeze_account(session: Any, account_id: str) -> None:
    session.frozen_accounts.add(account_id)
