
from typing import Any


def get_next_seq(session: Any) -> int:
    return session.next_seq


def is_duplicate(session: Any, seq: int) -> bool:
    return seq in session.responses


def check_sequence(session: Any, seq: int) -> str:
    if seq in session.responses:
        return "DUPLICATE"

    if seq in session.received_payloads:
        return "DUPLICATE_PENDING"

    if seq == session.next_seq:
        return "EXPECTED"

    if seq > session.next_seq:
        return "FUTURE"

    return "STALE"


def register_event(
    session: Any,
    seq: int,
    event: dict[str, Any]
) -> str:
    """
    Register an incoming event.

    EXPECTED: event is the next expected sequence.
    FUTURE: event is stored for later processing.
    DUPLICATE: same sequence and same payload.
    PAYLOAD_MISMATCH: same sequence but different payload.
    STALE: sequence is already behind the expected sequence.
    """
    with session.lock:
        status = check_sequence(session, seq)

        if status == "DUPLICATE":
            if session.received_payloads.get(seq) == event:
                return "DUPLICATE"
            return "PAYLOAD_MISMATCH"

        if status == "DUPLICATE_PENDING":
            if session.received_payloads.get(seq) == event:
                return "DUPLICATE"
            return "PAYLOAD_MISMATCH"

        if status == "STALE":
            return "STALE_SEQ"

        session.received_payloads[seq] = event

        if status == "FUTURE":
            session.pending_events[seq] = event
            return "BUFFERED"

        return "EXPECTED"


def get_next_pending(session: Any):
    """Return the next buffered event if available."""
    with session.lock:
        return session.pending_events.get(session.next_seq)


def advance_sequence(session: Any) -> None:
    """Advance sequence after successful processing."""
    with session.lock:
        session.next_seq += 1
