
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


def parse_timestamp(value: str | datetime) -> datetime:
    """Convert an ISO timestamp into a timezone-aware datetime."""
    if isinstance(value, datetime):
        result = value
    else:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))

    if result.tzinfo is None:
        result = result.replace(tzinfo=timezone.utc)

    return result


def events_in_window(
    history: list[dict[str, Any]],
    current_ts: str | datetime,
    minutes: int,
) -> list[dict[str, Any]]:
    """Return events inside the inclusive time window."""
    now = parse_timestamp(current_ts)
    matching = []

    for old_event in history:
        try:
            old_ts = parse_timestamp(old_event["ts"])
        except (KeyError, TypeError, ValueError):
            continue

        difference = (now - old_ts).total_seconds()

        if 0 <= difference <= minutes * 60:
            matching.append(old_event)

    return matching


def count_matching_events(
    history: list[dict[str, Any]],
    current_ts: datetime,
    minutes: int,
    event_types: set[str],
    key_path: str,
    key_value: Any,
    extra_condition=None,
) -> int:
    """Count matching earlier events in an inclusive time window."""
    if key_value is None:
        return 0

    count = 0

    for old_event in history:
        if old_event.get("type") not in event_types:
            continue

        if get_value(old_event, key_path) != key_value:
            continue

        if extra_condition is not None and not extra_condition(old_event):
            continue

        try:
            old_ts = parse_timestamp(old_event["ts"])
        except (KeyError, TypeError, ValueError):
            continue

        difference = (current_ts - old_ts).total_seconds()

        if 0 <= difference <= minutes * 60:
            count += 1

    return count


def get_amount(event: dict[str, Any]) -> float | None:
    """Return a valid numeric amount, or None."""
    amount = event.get("amount")

    if isinstance(amount, bool) or not isinstance(amount, (int, float)):
        return None

    return amount


def matching_amounts(
    history: list[dict[str, Any]],
    current_ts: datetime,
    minutes: int,
    event_types: set[str],
    account_id: Any,
    include_current: dict[str, Any] | None = None,
) -> list[float]:
    """Collect amounts from matching events in the time window."""
    if account_id is None:
        return []

    amounts = []

    candidates = list(history)

    if include_current is not None:
        candidates.append(include_current)

    for item in candidates:
        if item.get("type") not in event_types:
            continue

        if item.get("account_id") != account_id:
            continue

        try:
            item_ts = parse_timestamp(item["ts"])
        except (KeyError, TypeError, ValueError):
            continue

        difference = (current_ts - item_ts).total_seconds()

        if not 0 <= difference <= minutes * 60:
            continue

        amount = get_amount(item)

        if amount is not None:
            amounts.append(amount)

    return amounts


def build_facts(session, event):
    """Build event facts and historical features."""
    history = list(session.history)
    features: dict[str, Any] = {}

    try:
        current_ts = parse_timestamp(event["ts"])
    except (KeyError, TypeError, ValueError):
        return {
            "event": event,
            "history": history,
            "f": features,
        }

    customer_id = get_value(event, "customer.id")
    account_id = event.get("account_id")

    failed_condition = lambda old: old.get("success") is False

    # Failed LOGIN features.
    if customer_id is not None:
        features["failed_25m"] = count_matching_events(
            history, current_ts, 25,
            {"LOGIN"}, "customer.id", customer_id,
            failed_condition
        )

        for minutes in (20, 30, 45, 60):
            name = f"failed_logins_{minutes}m"
            features[name] = count_matching_events(
                history, current_ts, minutes,
                {"LOGIN"}, "customer.id", customer_id,
                failed_condition
            )

    # Outgoing transaction count features.
    if account_id is not None:
        for minutes in (10, 15, 20, 25, 30):
            name = f"out_count_{minutes}m"
            features[name] = count_matching_events(
                history, current_ts, minutes,
                OUTGOING_TYPES, "account_id", account_id
            )

        features["out_cnt_60m"] = count_matching_events(
            history, current_ts, 60,
            OUTGOING_TYPES, "account_id", account_id
        )

        # Outgoing amount sums: current event is excluded.
        for minutes in (15, 30, 60, 90):
            amounts = matching_amounts(
                history, current_ts, minutes,
                OUTGOING_TYPES, account_id
            )
            features[f"out_sum_{minutes}m"] = sum(amounts)

        # This feature includes the current event when it is outgoing.
        current_for_sum = (
            event if event.get("type") in OUTGOING_TYPES else None
        )
        amounts = matching_amounts(
            history, current_ts, 30,
            OUTGOING_TYPES, account_id,
            include_current=current_for_sum
        )
        features["out_sum_30m_inc"] = sum(amounts)

        # Earlier TRANSFERs to a new or not-yet-known payee.
        new_payee_sum = 0.0

        for old_event in history:
            if old_event.get("type") != "TRANSFER":
                continue

            if old_event.get("account_id") != account_id:
                continue

            first_seen = get_value(old_event, "counterparty.first_seen")
            if first_seen is not None:
                continue

            try:
                old_ts = parse_timestamp(old_event["ts"])
            except (KeyError, TypeError, ValueError):
                continue

            difference = (current_ts - old_ts).total_seconds()

            if 0 <= difference <= 90 * 60:
                amount = get_amount(old_event)
                if amount is not None:
                    new_payee_sum += amount

        features["out_new_sum_90m"] = new_payee_sum

        # Maximum earlier TRANSFER amount within 60 minutes.
        transfer_amounts = matching_amounts(
            history, current_ts, 60,
            {"TRANSFER"}, account_id
        )

        if transfer_amounts:
            features["tr_max_60m"] = max(transfer_amounts)

    
    # Card transaction features.
    card_id = event.get("card_id")

    if card_id is not None:
        card_counts = {
            "card_30m": 30,
            "card_cnt_5m": 5,
            "card_count_10m": 10,
            "card_txn_15m": 15,
        }

        for name, minutes in card_counts.items():
            features[name] = count_matching_events(
                history,
                current_ts,
                minutes,
                {"CARD_TXN"},
                "card_id",
                card_id
            )

        # Maximum earlier card transaction amount within 30m.
        card_amounts_30m = matching_amounts(
            history,
            current_ts,
            30,
            {"CARD_TXN"},
            event.get("account_id")
        )

        # Filter by card_id as well.
        card_amounts_30m = []

        for old in history:
            if old.get("type") != "CARD_TXN":
                continue

            if old.get("card_id") != card_id:
                continue

            try:
                old_ts = parse_timestamp(old["ts"])
            except (KeyError, TypeError, ValueError):
                continue

            difference = (current_ts - old_ts).total_seconds()

            if 0 <= difference <= 30 * 60:
                amount = get_amount(old)
                if amount is not None:
                    card_amounts_30m.append(amount)
                if card_amounts_30m:
                   features["card_max_30m"] = max(card_amounts_30m)

        # Maximum card transaction amount within 120m,
        # including the current event when it is CARD_TXN.
        card_candidates = list(history)

        if event.get("type") == "CARD_TXN":
            card_candidates.append(event)

        card_amounts_120m = []

        for item in card_candidates:
            if item.get("type") != "CARD_TXN":
                continue

            if item.get("card_id") != card_id:
                continue

            try:
                item_ts = parse_timestamp(item["ts"])
            except (KeyError, TypeError, ValueError):
                continue

            difference = (current_ts - item_ts).total_seconds()

            if 0 <= difference <= 120 * 60:
                amount = get_amount(item)
                if amount is not None:
                    card_amounts_120m.append(amount)

        if card_amounts_120m:
            features["card_max_120m"] = max(card_amounts_120m)

        # Earlier small card transactions within 10m.
        features["small_card_10m"] = count_matching_events(
            history,
            current_ts,
            10,
            {"CARD_TXN"},
            "card_id",
            card_id,
            lambda old: (
                get_amount(old) is not None
                and get_amount(old) <= 100
            )
        )

    # Cashout features.
    if customer_id is not None:
        features["cash_count_60m"] = count_matching_events(
            history,
            current_ts,
            60,
            {"MFS_CASHOUT"},
            "customer.id",
            customer_id
        )

    if account_id is not None:
        features["cashouts_10m"] = count_matching_events(
            history,
            current_ts,
            10,
            {"MFS_CASHOUT"},
            "account_id",
            account_id
        )

        # Maximum earlier cashout amount within 45m.
        cash_amounts = matching_amounts(
            history,
            current_ts,
            45,
            {"MFS_CASHOUT"},
            account_id
        )

        if cash_amounts:
            features["cash_max_45m"] = max(cash_amounts)

    # Device-based features.
    device_id = event.get("device_id")

    if device_id is not None:
        device_events_60m = events_in_window(
            history, current_ts, 60
        )

        # Large outgoing transactions on the same device.
        features["dev_big_60m"] = sum(
            1
            for old in device_events_60m
            if old.get("device_id") == device_id
            and old.get("type") in {"TRANSFER", "MFS_CASHOUT"}
            and (get_amount(old) or 0) >= 10000
        )

        # Failed logins on the same device.
        device_events_30m = events_in_window(
            history, current_ts, 30
        )

        features["dev_fail_30m"] = sum(
            1
            for old in device_events_30m
            if old.get("device_id") == device_id
            and old.get("type") == "LOGIN"
            and old.get("success") is False
        )

        # Distinct customers using the same device.
        features["dev_people_60m"] = len({
            get_value(old, "customer.id")
            for old in device_events_60m
            if old.get("device_id") == device_id
            and old.get("type") in {"LOGIN", "TRANSFER"}
            and get_value(old, "customer.id") is not None
        })

    # Customer-based device feature.
    if customer_id is not None:
        customer_events_60m = events_in_window(
            history, current_ts, 60
        )

        features["devices_60m"] = len({
            old.get("device_id")
            for old in customer_events_60m
            if old.get("type") == "LOGIN"
            and get_value(old, "customer.id") == customer_id
            and old.get("device_id") is not None
        })

    # Distinct cashout agents on the same account.
    if account_id is not None:
        agent_events_90m = events_in_window(
            history, current_ts, 90
        )

        if event.get("type") == "MFS_CASHOUT":
            agent_events_90m.append(event)

        features["agents_90m"] = len({
            old.get("agent_id")
            for old in agent_events_90m
            if old.get("type") == "MFS_CASHOUT"
            and old.get("account_id") == account_id
            and old.get("agent_id") is not None
        })

    # Latest customer events.
    if customer_id is not None:

        def latest_customer_event(event_type, condition=None):
            latest_event = None
            latest_time = None

            for old in history:
                if old.get("type") != event_type:
                    continue

                if get_value(old, "customer.id") != customer_id:
                    continue

                if condition is not None and not condition(old):
                    continue

                try:
                    old_ts = parse_timestamp(old["ts"])
                except (KeyError, TypeError, ValueError):
                    continue

                if old_ts > current_ts:
                    continue

                if latest_time is None or old_ts >= latest_time:
                    latest_event = old
                    latest_time = old_ts

            return latest_event, latest_time

        # Latest DEVICE_CHANGE.
        change_event, change_ts = latest_customer_event(
            "DEVICE_CHANGE"
        )

        if change_event is not None:
            features["mins_since_device_change"] = int(
                (current_ts - change_ts).total_seconds() // 60
            )

            new_device_id = change_event.get("new_device_id")
            if new_device_id is not None:
                features["new_device"] = new_device_id

        # Latest failed LOGIN.
        fail_event, fail_ts = latest_customer_event(
            "LOGIN",
            lambda old: old.get("success") is False
        )

        if fail_event is not None:
            features["mins_since_fail"] = int(
                (current_ts - fail_ts).total_seconds() // 60
            )

        # Latest successful LOGIN.
        login_event, login_ts = latest_customer_event(
            "LOGIN",
            lambda old: old.get("success") is True
        )

        if login_event is not None:
            features["mins_since_login"] = int(
                (current_ts - login_ts).total_seconds() // 60
            )

        # Latest SIM_SWAP.
        swap_event, swap_ts = latest_customer_event("SIM_SWAP")

        if swap_event is not None:
            features["mins_since_sim_swap"] = int(
                (current_ts - swap_ts).total_seconds() // 60
            )

    # Other account-based features.
    if account_id is not None:

        # Earlier BILL_PAY events within 20 minutes.
        features["bills_20m"] = count_matching_events(
            history, current_ts, 20,
            {"BILL_PAY"}, "account_id", account_id
        )

        # Latest outgoing transaction memo.
        def latest_account_event(event_types):
            latest = None
            latest_ts = None

            for old in history:
                if old.get("type") not in event_types:
                    continue

                if old.get("account_id") != account_id:
                    continue

                try:
                    old_ts = parse_timestamp(old["ts"])
                except (KeyError, TypeError, ValueError):
                    continue

                if old_ts > current_ts:
                    continue

                if latest_ts is None or old_ts >= latest_ts:
                    latest = old
                    latest_ts = old_ts

            return latest, latest_ts

        last_transfer, transfer_ts = latest_account_event(
            {"TRANSFER"}
        )

        if last_transfer is not None and last_transfer.get("memo") is not None:
            features["last_memo"] = last_transfer["memo"]

        last_out, last_out_ts = latest_account_event(
            {"TRANSFER", "MFS_CASHOUT"}
        )

        if last_out is not None and last_out.get("memo") is not None:
            features["last_out_memo"] = last_out["memo"]

        # Minutes since latest outgoing event.
        latest_out, latest_out_ts = latest_account_event(
            OUTGOING_TYPES
        )

        if latest_out_ts is not None:
            features["mins_since_out"] = int(
                (current_ts - latest_out_ts).total_seconds() // 60
            )

        # Earlier customer TRANSFER or LOGIN amount sum.
        if customer_id is not None:
            customer_amounts = []

            for old in history:
                if old.get("type") not in {"TRANSFER", "LOGIN"}:
                    continue

                if get_value(old, "customer.id") != customer_id:
                    continue

                try:
                    old_ts = parse_timestamp(old["ts"])
                except (KeyError, TypeError, ValueError):
                    continue

                difference = (current_ts - old_ts).total_seconds()

                if 0 <= difference <= 60 * 60:
                    amount = get_amount(old)
                    if amount is not None:
                        customer_amounts.append(amount)

            features["cust_amt_60m"] = sum(customer_amounts)

    # Customer-based password reset features.
    if customer_id is not None:
        reset_event = None
        reset_ts = None

        for old in history:
            if old.get("type") != "PASSWORD_RESET":
                continue

            if get_value(old, "customer.id") != customer_id:
                continue

            try:
                old_ts = parse_timestamp(old["ts"])
            except (KeyError, TypeError, ValueError):
                continue

            if old_ts > current_ts:
                continue

            if reset_ts is None or old_ts >= reset_ts:
                reset_event = old
                reset_ts = old_ts

        if reset_event is not None:
            if reset_event.get("method") is not None:
                features["last_reset_method"] = reset_event["method"]

            features["mins_since_reset"] = int(
                (current_ts - reset_ts).total_seconds() // 60
            )

    # Counterparty sender features.
    counterparty_id = get_value(event, "counterparty.account_id")

    if counterparty_id is not None:
        transfer_candidates = list(history)

        # These two features include the current TRANSFER.
        if event.get("type") == "TRANSFER":
            transfer_candidates.append(event)

        def distinct_senders(minutes, include_current):
            candidates = transfer_candidates if include_current else history
            senders = set()

            for old in candidates:
                if old.get("type") != "TRANSFER":
                    continue

                if get_value(old, "counterparty.account_id") != counterparty_id:
                    continue

                if old.get("account_id") is None:
                    continue

                try:
                    old_ts = parse_timestamp(old["ts"])
                except (KeyError, TypeError, ValueError):
                    continue

                difference = (current_ts - old_ts).total_seconds()

                if 0 <= difference <= minutes * 60:
                    senders.add(old["account_id"])

            return len(senders)

        features["payers_60m"] = distinct_senders(60, False)
        features["senders_15m"] = distinct_senders(15, True)
        features["senders_to_cp_60m"] = distinct_senders(60, True)

        # Distinct senders for the same counterparty within 30m.
        features["cp_senders_30m"] = distinct_senders(30, True)


    return {
        "event": event,
        "history": history,
        "f": features,
    }

