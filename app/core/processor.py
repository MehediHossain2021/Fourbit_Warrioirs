
from copy import deepcopy
from typing import Any

from app.core.ordering import (
    register_event,
    advance_sequence,
    get_next_pending,
    pop_next_pending,
)
from app.core.ledger import (
    apply_money_effect,
    apply_analyst_verdict,
    freeze_account,
    get_available_balance,
    can_accept_hold,
    INCOMING_TYPES,
)
from app.features.calculator import build_facts


MONEY_TYPES = {
    "BILL_PAY",
    "CARD_TXN",
    "MFS_CASHOUT",
    "TRANSFER",
}

SUPPORTED_TYPES = {
    "ANALYST_VERDICT",
    "BENEFICIARY_ADD",
    "BILL_PAY",
    "CARD_TXN",
    "DEVICE_CHANGE",
    "LOGIN",
    "MFS_CASHOUT",
    "PASSWORD_RESET",
    "REMITTANCE_IN",
    "RULES_UPDATE",
    "SALARY_CREDIT",
    "SESSION_END",
    "SIM_SWAP",
    "TRANSFER",
}
from app.core.ordering import same_event_payload

def make_response(
    event: dict,
    decision: str,
    reason_codes: list | None = None,
    matched_rules: list | None = None,
    balance_after: int | None = None,
    actions: list | None = None,
) -> dict:
    return {
        "seq": event.get("seq"),
        "decision": decision,
        "reason_codes": reason_codes or [],
        "matched_rules": matched_rules or [],
        "balance_after": balance_after,
        "actions": actions or [],
    }


def evaluate_event(session: Any, event: dict) -> dict:
    """Process one valid event after sequence ordering."""

    event_type = event["type"]
    account_id = event.get("account_id")

    if event_type not in SUPPORTED_TYPES:
        return make_response(
            event, "ERROR", ["UNKNOWN_TYPE"]
        )

    # Incoming credits bypass the rules engine.
    if event_type in INCOMING_TYPES:
        try:
            balance = apply_money_effect(session, event, "APPROVE")
            return make_response(
                event, "APPROVE",
                ["INCOMING_CREDIT"],
                balance_after=balance,
            )
        except ValueError as exc:
            return make_response(event, "ERROR", [str(exc)])

    # Analyst verdict resolves an existing hold.
    if event_type == "ANALYST_VERDICT":
        try:
            applied = apply_analyst_verdict(session, event)
            return make_response(
                event,
                "ACK",
                ["VERDICT_APPLIED" if applied else "NO_OPEN_HOLD"],
            )
        except (ValueError, KeyError) as exc:
            return make_response(event, "ERROR", [str(exc)])

    # Rules update compiles and replaces the active ruleset.
    if event_type == "RULES_UPDATE":
        try:
            from app.rules.compiler import compile_rules

            new_ruleset = event.get("rules")
            if new_ruleset is None:
                return make_response(
                    event, "ERROR", ["MISSING_FIELD"]
                )

            compiled = compile_rules(new_ruleset)
            session.ruleset = compiled

            return make_response(
                event, "ACK", ["RULES_UPDATED"]
            )
        except ImportError:
            return make_response(
                event, "ERROR", ["RULE_ENGINE_NOT_AVAILABLE"]
            )
        except Exception as exc:
            return make_response(
                event, "ERROR", ["COMPILATION_FAILED"]
            )

    if event_type == "SESSION_END":
        return make_response(event, "ACK", ["SESSION_ENDED"])

    # Validate account for account-related events.
    if account_id is not None and account_id not in session.accounts:
        return make_response(event, "ERROR", ["UNKNOWN_ACCOUNT"])

    # Money-out events cannot use frozen accounts.
    if event_type in MONEY_TYPES:
        if account_id in session.frozen_accounts:
            return make_response(
                event,
                "DECLINE",
                ["ACCOUNT_FROZEN"],
                balance_after=get_available_balance(session, account_id),
            )

        amount = event.get("amount")
        if (
            not isinstance(amount, (int, float))
            or isinstance(amount, bool)
            or amount <= 0
        ):
            return make_response(event, "ERROR", ["INVALID_FIELD"])

        if get_available_balance(session, account_id) < amount:
            return make_response(
                event,
                "DECLINE",
                ["INSUFFICIENT_FUNDS"],
                balance_after=get_available_balance(session, account_id),
            )

    # Evaluate rules.
    try:
        from app.rules.engine import evaluate_rules

        if session.ruleset is None:
            return make_response(
                event, "ERROR", ["RULESET_NOT_INITIALIZED"]
            )

        facts = build_facts(session, event)
        result = evaluate_rules(session.ruleset, facts)

    except ImportError:
        return make_response(
            event, "ERROR", ["RULE_ENGINE_NOT_AVAILABLE"]
        )
    except Exception:
        return make_response(
            event, "ERROR", ["RULE_EVALUATION_FAILED"]
        )

    decision = result["decision"]
    reason_codes = list(result.get("reason_codes", []))
    matched_rules = list(result.get("matched_rules", []))
    actions = []

    # HOLD capacity overflow becomes APPROVE.
    if decision == "HOLD" and event_type in MONEY_TYPES:
        if not can_accept_hold(session, event):
            decision = "APPROVE"
            reason_codes.append("HOLD_CAPACITY_EXCEEDED")

    # Apply account balance changes.
    balance_after = None

    if event_type in MONEY_TYPES:
        try:
            balance_after = apply_money_effect(
                session, event, decision
            )
        except ValueError as exc:
            return make_response(event, "ERROR", [str(exc)])

    # Apply requested account freeze.
    if result.get("freeze_requested") and account_id:
        freeze_account(session, account_id)
        actions.append("FREEZE_ACCOUNT")

    return make_response(
        event,
        decision,
        reason_codes,
        matched_rules,
        balance_after,
        actions,
    )


def _process_and_store(session: Any, event: dict) -> dict:
    """Evaluate an event, update history and cache its response."""

    response = evaluate_event(session, event)

    session.history.append(deepcopy(event))

    seq = event["seq"]
    session.responses[seq] = deepcopy(response)

    return response


def process_event(session: Any, event: dict) -> dict:
    """
    Process an event in sequence order.

    Future events are buffered.
    Completed duplicate events return their cached response.
    """

    if not isinstance(event, dict):
        return {"decision": "ERROR", "reason_codes": ["INVALID_FIELD"]}

    seq = event.get("seq")

    if not isinstance(seq, int) or isinstance(seq, bool) or seq < 1:
        return {"decision": "ERROR", "reason_codes": ["INVALID_FIELD"]}

    with session.lock:
        # Return the exact cached response for completed duplicates.
        if seq in session.responses:
            if same_event_payload(
    session.received_payloads.get(seq, {}),
    event
):
             return deepcopy(session.responses[seq])

            return {
                "seq": seq,
                "decision": "ERROR",
                "reason_codes": ["PAYLOAD_MISMATCH"],
            }

        status = register_event(session, seq, event)

        if status == "PAYLOAD_MISMATCH":
            return {
                "seq": seq,
                "decision": "ERROR",
                "reason_codes": ["PAYLOAD_MISMATCH"],
            }

        if status == "STALE_SEQ":
            return {
                "seq": seq,
                "decision": "ERROR",
                "reason_codes": ["STALE_SEQ"],
            }

        if status == "DUPLICATE":
            return {
                "seq": seq,
                "decision": "BUFFERED",
                "reason_codes": [],
            }

        if status == "BUFFERED":
            return {
                "seq": seq,
                "decision": "BUFFERED",
                "reason_codes": [],
            }

        # Process the expected event.
        response = _process_and_store(session, event)
        advance_sequence(session)

        # Process any immediately following buffered events.
        while True:
            next_event = get_next_pending(session)

            if next_event is None:
                break

            next_event = pop_next_pending(session)

            if next_event is None:
                break

            _process_and_store(session, next_event)
            advance_sequence(session)

        return response
