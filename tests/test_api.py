import pytest
from pydantic import ValidationError

from app.schemas.events import EventRequest
from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_decide_rejects_missing_fields():
    response = client.post("/decide", json={})

    assert response.status_code == 422


def test_decide_rejects_empty_session_id():
    response = client.post(
        "/decide",
        json={
            "session_id": "",
            "seq": 1,
            "ts": 1000,
            "type": "SESSION_START"
        }
    )

    assert response.status_code == 422


def test_decide_rejects_invalid_sequence():
    response = client.post(
        "/decide",
        json={
            "session_id": "session-001",
            "seq": 0,
            "ts": 1000,
            "type": "SESSION_START"
        }
    )

    assert response.status_code == 422


def test_decide_rejects_string_timestamp():
    response = client.post(
        "/decide",
        json={
            "session_id": "session-001",
            "seq": 1,
            "ts": "invalid",
            "type": "SESSION_START"
        }
    )

    assert response.status_code == 422
def test_event_schema_preserves_extra_fields():
    event = EventRequest.model_validate({
        "session_id": "session-001",
        "seq": 2,
        "ts": 2000,
        "type": "TRANSFER",
        "amount": 5000,
        "currency": "BDT"
    })

    data = event.model_dump()

    assert data["amount"] == 5000
    assert data["currency"] == "BDT"


def test_event_schema_rejects_boolean_sequence():
    with pytest.raises(ValidationError):
        EventRequest.model_validate({
            "session_id": "session-001",
            "seq": True,
            "ts": "2026-12-10T21:30:00+06:00",
            "type": "TRANSFER"
        })