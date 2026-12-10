
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from app.schemas.events import EventRequest
from app.core.sessions import get_session, create_session
from app.core.ordering import same_event_payload

router = APIRouter()


@router.get("/health")
def health_check():
    return {"status": "ok"}


@router.post("/decide")
def decide_event(event: EventRequest):
    data = event.model_dump()
    session_id = data["session_id"]
    seq = data["seq"]

    # SESSION_START initializes a new session.
    if data["type"] == "SESSION_START":
        if seq != 1:
            raise HTTPException(
                status_code=422,
                detail={"error": "INVALID_SEQUENCE"}
            )

        existing = get_session(session_id)

        if existing is not None:
            if 1 in existing.received_payloads:
                if same_event_payload(
                    existing.received_payloads[1], data
                ):
                    cached = existing.responses[1]

                    if cached.get("error") == "COMPILATION_FAILED":
                        return JSONResponse(
                            status_code=422,
                            content=cached
                        )

                    return cached

                raise HTTPException(
                    status_code=409,
                    detail={"error": "PAYLOAD_MISMATCH"}
                )

            raise HTTPException(
                status_code=409,
                detail={"error": "SESSION_ALREADY_EXISTS"}
            )

        config = data.get("config")

        if not isinstance(config, dict):
            raise HTTPException(
                status_code=422,
                detail={"error": "INVALID_FIELD"}
            )

        accounts = config.get("accounts")
        rules = config.get("rules")
        hold_capacity = config.get("hold_capacity_per_hour")
        gap_timeout = config.get("gap_timeout_ms")

        if (
            not isinstance(accounts, list)
            or not isinstance(rules, dict)
            or not isinstance(hold_capacity, int)
            or isinstance(hold_capacity, bool)
            or hold_capacity < 0
            or not isinstance(gap_timeout, int)
            or isinstance(gap_timeout, bool)
            or gap_timeout <= 0
        ):
            raise HTTPException(
                status_code=422,
                detail={"error": "INVALID_FIELD"}
            )

        prepared_accounts = {}

        for account in accounts:
            if not isinstance(account, dict):
                raise HTTPException(
                    status_code=422,
                    detail={"error": "INVALID_FIELD"}
                )

            account_id = account.get("account_id")
            customer_id = account.get("customer_id")
            balance = account.get("balance")

            if (
                not isinstance(account_id, str)
                or not account_id
                or not isinstance(customer_id, str)
                or not customer_id
                or not isinstance(balance, int)
                or isinstance(balance, bool)
                or balance < 0
                or account_id in prepared_accounts
            ):
                raise HTTPException(
                    status_code=422,
                    detail={"error": "INVALID_FIELD"}
                )

            prepared_accounts[account_id] = {
                "customer_id": customer_id,
                "balance": balance
            }

        try:
            from app.rules.compiler import compile_rules

            session = create_session(session_id)

        except ValueError:
            raise HTTPException(
                status_code=409,
                detail={"error": "SESSION_ALREADY_EXISTS"}
            )

        session.accounts = prepared_accounts
        session.hold_capacity_per_hour = hold_capacity
        session.gap_timeout_ms = gap_timeout
        session.night_start = config.get("night_start")
        session.night_end = config.get("night_end")

        session.received_payloads[1] = data.copy()
        session.history.append(data.copy())

        try:
            session.ruleset = compile_rules(rules)

        except Exception:
            failure = {"error": "COMPILATION_FAILED"}
            session.responses[1] = failure

            return JSONResponse(
                status_code=422,
                content=failure
            )

        response = {
            "seq": 1,
            "decision": "ACK",
            "reason_codes": ["NONE"],
            "matched_rules": [],
            "balance_after": None,
            "actions": []
        }

        session.responses[1] = response
        return response

    # All subsequent events require an initialized session.
    session = get_session(session_id)

    if session is None:
        raise HTTPException(
            status_code=409,
            detail={"error": "SESSION_NOT_FOUND"}
        )

    try:
        from app.core.processor import process_event

        result = process_event(session, data)

    except ImportError:
        raise HTTPException(
            status_code=503,
            detail={"error": "BACKEND_NOT_AVAILABLE"}
        )

    if "COMPILATION_FAILED" in result.get("reason_codes", []):
        return JSONResponse(
            status_code=422,
            content={"error": "COMPILATION_FAILED"}
        )

    if "PAYLOAD_MISMATCH" in result.get("reason_codes", []):
        raise HTTPException(
            status_code=409,
            detail={"error": "PAYLOAD_MISMATCH"}
        )

    if "STALE_SEQ" in result.get("reason_codes", []):
        raise HTTPException(
            status_code=409,
            detail={"error": "STALE_SEQ"}
        )

    return result
