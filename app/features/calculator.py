
from datetime import datetime, timezone
from math import ceil
from typing import Any


OUTGOING_TYPES = {
    "TRANSFER",
    "MFS_CASHOUT",
    "CARD_TXN",
    "BILL_PAY",
}

OUTGOING_WINDOWS = (10, 15, 20, 25, 30)
FAILED_LOGIN_WINDOWS = (20, 30, 45, 60)

FAILURE_VALUES = {
    "FAILED",
    "FAILURE",
    "INVALID",
    "UNSUCCESSFUL",
    "DENIED",
}

SUCCESS_VALUES = {
    "SUCCESS",
    "SUCCESSFUL",
    "PASSED",
    "APPROVED",
}


def get_value(data: dict[str, Any], path: str) -> Any:
    value: Any = data

    for part in path.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]

    return value


def parse_timestamp(value: str | int | float | datetime) -> datetime:
    if isinstance(value, datetime):
        result = value
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        result = datetime.fromtimestamp(value / 1000, tz=timezone.utc)
    elif isinstance(value, str):
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        raise ValueError("Invalid timestamp format")

    if result.tzinfo is None:
        result = result.replace(tzinfo=timezone.utc)

    return result


def events_in_window(history, current_ts, minutes):
    now = parse_timestamp(current_ts)

    return [
        event for event in history
        if 0 <= (
            now - parse_timestamp(event["ts"])
        ).total_seconds() <= minutes * 60
    ]


def count_matching_events(
    history,
    current_ts,
    minutes,
    event_types=None,
):
    events = events_in_window(history, current_ts, minutes)

    if event_types is not None:
        events = [
            event for event in events
            if event.get("type") in event_types
        ]

    return len(events)


def is_failed_login(event):
    if event.get("type") != "LOGIN":
        return False

    if event.get("success") is False:
        return True

    if event.get("success") is True:
        return False

    for field in ("status", "result", "outcome"):
        value = event.get(field)

        if isinstance(value, str):
            normalized = value.strip().upper()

            if normalized in FAILURE_VALUES:
                return True

            if normalized in SUCCESS_VALUES:
                return False

    return False


def get_recipient_id(event):
    counterparty = event.get("counterparty")

    if not isinstance(counterparty, dict):
        return None

    for field in ("account_id", "beneficiary_id", "payee_id"):
        value = counterparty.get(field)

        if isinstance(value, str) and value.strip():
            return value.strip()

    return None


def get_latest_sim_swap(customer_history):
    swaps = [
        item for item in customer_history
        if item.get("type") == "SIM_SWAP"
    ]

    if not swaps:
        return None

    return max(
        swaps,
        key=lambda item: parse_timestamp(item["ts"])
    )


def build_facts(session: Any, event: dict[str, Any]) -> dict[str, Any]:
    current_ts = parse_timestamp(event["ts"])
    account_id = event.get("account_id")
    account = session.accounts.get(account_id, {})
    customer_id = account.get("customer_id")

    history = [
        item for item in session.history
        if item.get("seq", 0) < event.get("seq", 0)
    ]

    customer_history = [
        item for item in history
        if customer_id is not None
        and session.accounts.get(
            item.get("account_id"), {}
        ).get("customer_id") == customer_id
    ]

    account_history = [
        item for item in history
        if item.get("account_id") == account_id
    ]

    facts = {
        "event": event,
        "account": account,
        "account_id": account_id,
        "customer_id": customer_id,
        "amount": event.get("amount"),
        "type": event.get("type"),
        "seq": event.get("seq"),
        "ts": event.get("ts"),
        "balance": account.get("balance"),
        "is_frozen": account_id in session.frozen_accounts,
        "account_frozen": account_id in session.frozen_accounts,
        "history": history,
        "customer_history": customer_history,
        "account_history": account_history,
    }

    # Calculate outgoing payments for all compiler-supported windows.
    feature_facts = {}

    for minutes in OUTGOING_WINDOWS:
        count = count_matching_events(
            account_history,
            current_ts,
            minutes,
            OUTGOING_TYPES,
        )

        feature_facts[f"out_count_{minutes}m"] = count

        if minutes == 10:
            facts["outgoing_count_10m"] = count

            customer_count = count_matching_events(
                customer_history,
                current_ts,
                minutes,
                OUTGOING_TYPES,
            )

            facts["customer_outgoing_count_10m"] = customer_count

    # Calculate time since the customer's latest SIM swap.
    latest_swap = get_latest_sim_swap(customer_history)

    minutes_since_swap = None

    if latest_swap is not None:
        elapsed = (
            current_ts - parse_timestamp(latest_swap["ts"])
        ).total_seconds()

        if elapsed >= 0:
            minutes_since_swap = ceil(elapsed / 60)

    feature_facts["mins_since_sim_swap"] = minutes_since_swap

    # Calculate failed login counts.
    failed_logins = [
        item for item in customer_history
        if is_failed_login(item)
    ]

    for minutes in FAILED_LOGIN_WINDOWS:
        matching = events_in_window(
            failed_logins,
            current_ts,
            minutes,
        )

        feature_facts[f"failed_logins_{minutes}m"] = len(matching)

    # Detect whether this transfer recipient has been paid before.
    counterparty = event.get("counterparty")

    if isinstance(counterparty, dict):
        counterparty_facts = dict(counterparty)
    else:
        counterparty_facts = {}

    recipient_id = get_recipient_id(event)

    if event.get("type") == "TRANSFER" and recipient_id is not None:
        previous_recipients = {
            get_recipient_id(item)
            for item in customer_history
            if item.get("type") == "TRANSFER"
            and get_recipient_id(item) is not None
        }

        counterparty_facts["is_new"] = (
            recipient_id not in previous_recipients
        )

    facts["counterparty"] = counterparty_facts

    # IMPORTANT: The rule compiler expects calculated features
    # under the nested "f" object, e.g. f.mins_since_sim_swap.
    facts["f"] = feature_facts

    # Preserve flat aliases for compatibility with existing code.
    facts.update(feature_facts)

    return facts
