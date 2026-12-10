
from fastapi import APIRouter, HTTPException

from app.schemas.events import EventRequest

router = APIRouter()


@router.get("/health")
def health_check():
    return {"status": "ok"}


@router.post("/decide")
def decide_event(event: EventRequest):
    try:
        from app.core.processor import process_event
    except ImportError:
        raise HTTPException(
            status_code=503,
            detail="Backend processor is not available yet"
        )

    try:
        result = process_event(event.model_dump())
        return result

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc)
        )
