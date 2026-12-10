
from datetime import datetime, timezone
from typing import Any


OUTGOING_TYPES = {
    "TRANSFER",
    "MFS_CASHOUT",
    "CARD_TXN",
    "BILL_PAY",
}


def get_value(data: dict[str, Any], path: str) -> Any:
    """Read a nested value such as customer.id."""
    value: Any = data

    for part in path.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]

    return value


def parse_timestamp(value: str | int | float | datetime) -> datetime:
    """Convert an ISO timestamp or Unix timestamp into a timezone-aware datetime."""
    if isinstance(value, datetime):
        result = value
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        # Integer timestamps are interpreted as milliseconds.
        result = datetime.fromtimestamp(value / 1000, tz=timezone.utc)
    elif isinstance(value, str):
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        raise ValueError("Invalid timestamp format")

    if result.tzinfo is None:
        result = result.replace(tzinfo=timezone.utc)

    return result


def events_in_window(
    history: list[dict[str, Any]],
    current_ts: str | int | float | datetime,
    minutes: int,
) -> list[dict[str, Any]]:
    """Return events inside the inclusive time window."""
    now = parse_timestamp(current_ts)

    return [
        event
        for event in history
        if 0 <= (now - parse_timestamp(event["ts"])).total_seconds()
        <= minutes * 60
    ]


def count_matching_events(
    history: list[dict[str, Any]],
    current_ts: str | int | float | datetime,
    minutes: int,
    event_types: set[str] | None = None,
) -> int:
    """Count matching historical events inside a time window."""
    events = events_in_window(history, current_ts, minutes)

    if event_types is not None:
        events = [event for event in events if event.get("type") in event_types]

    return len(events)


def build_facts(session: Any, event: dict[str, Any]) -> dict[str, Any]:
    """Build event facts and historical features for rule evaluation."""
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
        if session.accounts.get(item.get("account_id"), {}).get("customer_id")
        == customer_id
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

    facts["outgoing_count_10m"] = count_matching_events(
        account_history, current_ts, 10, OUTGOING_TYPES
    )

    facts["customer_outgoing_count_10m"] = count_matching_events(
        customer_history, current_ts, 10, OUTGOING_TYPES
    )

    return facts
