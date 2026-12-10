
from dataclasses import dataclass, field
from threading import RLock
from typing import Any


@dataclass
class NightState:
    session_id: str

    # Account information
    accounts: dict[str, dict[str, Any]] = field(default_factory=dict)

    # Events processed in sequence order
    history: list[dict[str, Any]] = field(default_factory=list)

    # Current compiled ruleset
    ruleset: Any = None

    # Cached responses for duplicate events
    responses: dict[int, dict[str, Any]] = field(default_factory=dict)

        # Original payloads received for each sequence number
    received_payloads: dict[int, dict[str, Any]] = field(default_factory=dict)

    # Events waiting for earlier sequence numbers
    pending_events: dict[int, dict[str, Any]] = field(default_factory=dict)

    # Frozen account IDs
    frozen_accounts: set[str] = field(default_factory=set)

    # Pending held transactions
    holds: dict[str, dict[str, Any]] = field(default_factory=dict)

        # Number of holds already used in each Dhaka-clock hour
    hold_usage: dict[str, int] = field(default_factory=dict)

    # Maximum holds allowed per hour
    hold_capacity_per_hour: int = 0

    # Next expected event sequence
    next_seq: int = 2

    # Protect session state from concurrent updates
    lock: RLock = field(default_factory=RLock, repr=False)


# Each session has its own independent state.
SESSIONS: dict[str, NightState] = {}




def get_session(session_id: str) -> NightState | None:
    """Return an existing session, or None if not found."""
    return SESSIONS.get(session_id)


def create_session(session_id: str) -> NightState:
    """Create a new independent session."""
    if session_id in SESSIONS:
        raise ValueError("SESSION_ALREADY_EXISTS")

    session = NightState(session_id=session_id)
    SESSIONS[session_id] = session

    return session
