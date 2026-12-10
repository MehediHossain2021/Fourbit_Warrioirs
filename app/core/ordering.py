
import time
from typing import Any


def get_next_seq(session: Any) -> int:
    return session.next_seq


def is_duplicate(session: Any, seq: int) -> bool:
    return seq in session.responses


def check_sequence(session: Any, seq: int) -> str:
    if seq in session.received_payloads:
        return "DUPLICATE"

    if seq < session.next_seq:
        return "STALE"

    if seq == session.next_seq:
        return "EXPECTED"

    return "FUTURE"


def register_event(
    session: Any,
    seq: int,
    event: dict[str, Any]
) -> str:
    with session.lock:
        status = check_sequence(session, seq)

        if status == "DUPLICATE":
            if same_event_payload(session.received_payloads[seq], event):
                   return "DUPLICATE"
            return "PAYLOAD_MISMATCH"

        if status == "STALE":
            return "STALE_SEQ"

        session.received_payloads[seq] = event.copy()

        if status == "FUTURE":
            session.pending_events[seq] = event.copy()

            if session.gap_started_at is None:
                session.gap_started_at = time.monotonic()

            return "BUFFERED"

        return "EXPECTED"


def get_next_pending(session: Any):
    with session.lock:
        return session.pending_events.get(session.next_seq)


def pop_next_pending(session: Any):
    with session.lock:
        return session.pending_events.pop(session.next_seq, None)


def advance_sequence(session: Any) -> None:
    with session.lock:
        session.next_seq += 1

        if session.next_seq in session.pending_events:
            session.gap_started_at = None
        elif session.pending_events:
            if session.gap_started_at is None:
                session.gap_started_at = time.monotonic()
        else:
            session.gap_started_at = None


def advance_gap_if_expired(session: Any) -> bool:
    """
    Skip a missing sequence slot after the configured gap timeout.
    The next available buffered event can then be processed.
    """
    with session.lock:
        if not session.pending_events:
            session.gap_started_at = None
            return False

        if session.next_seq in session.pending_events:
            session.gap_started_at = None
            return False

        if session.gap_started_at is None:
            session.gap_started_at = time.monotonic()
            return False

        elapsed_ms = (
            time.monotonic() - session.gap_started_at
        ) * 1000

        if elapsed_ms < session.gap_timeout_ms:
            return False

        next_available = min(session.pending_events)

        if next_available <= session.next_seq:
            return False

        session.next_seq = next_available
        session.gap_started_at = None

        return True

def same_event_payload(first: dict, second: dict) -> bool:
    first_payload = first.copy()
    second_payload = second.copy()

    first_payload.pop("received_at", None)
    second_payload.pop("received_at", None)

    return first_payload == second_payload
