
from dataclasses import dataclass, field
from threading import RLock
from typing import Any


@dataclass
class NightState:
    session_id: str

    accounts: dict[str, dict[str, Any]] = field(default_factory=dict)
    history: list[dict[str, Any]] = field(default_factory=list)

    ruleset: Any = None

    responses: dict[int, dict[str, Any]] = field(default_factory=dict)
    received_payloads: dict[int, dict[str, Any]] = field(default_factory=dict)
    pending_events: dict[int, dict[str, Any]] = field(default_factory=dict)

    frozen_accounts: set[str] = field(default_factory=set)
    holds: dict[int, dict[str, Any]] = field(default_factory=dict)

    hold_usage: dict[str, int] = field(default_factory=dict)
    hold_capacity_per_hour: int = 0

    gap_timeout_ms: int = 1500
    gap_started_at: float | None = None

    next_seq: int = 2

    lock: RLock = field(default_factory=RLock, repr=False)


SESSIONS: dict[str, NightState] = {}
_SESSIONS_LOCK = RLock()


def get_session(session_id: str) -> NightState | None:
    with _SESSIONS_LOCK:
        return SESSIONS.get(session_id)


def create_session(session_id: str) -> NightState:
    with _SESSIONS_LOCK:
        if session_id in SESSIONS:
            raise ValueError("SESSION_ALREADY_EXISTS")

        session = NightState(session_id=session_id)
        SESSIONS[session_id] = session

        return session
