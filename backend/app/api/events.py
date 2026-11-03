import uuid
from typing import TYPE_CHECKING, Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import Connection

from app.api.deps import check_limit, get_connection, get_state
from app.core.enums import EventStatus, Severity
from app.repositories import read
from app.schemas.api import Diagnosis, EventDetail, EventSummary, Page

if TYPE_CHECKING:
    from app.api.main import AppState

router = APIRouter(tags=["events"])

Conn = Annotated[Connection, Depends(get_connection)]
State = Annotated["AppState", Depends(get_state)]


@router.get("/events", response_model=Page[EventSummary])
def list_events(
    connection: Conn,
    state: State,
    turbine_id: uuid.UUID | None = None,
    severity: Severity | None = None,
    status_: Annotated[EventStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[EventSummary]:
    """Newest first."""
    check_limit(limit, state)
    rows, total = read.events(
        connection,
        turbine_id=turbine_id,
        severity=severity,
        status=status_,
        limit=limit,
        offset=offset,
    )
    return Page[EventSummary](
        items=[EventSummary.model_validate(r, from_attributes=True) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/events/{event_id}", response_model=EventDetail)
def get_event(event_id: uuid.UUID, connection: Conn) -> EventDetail:
    row = read.event(connection, event_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"event {event_id} not found")
    summary = EventSummary.model_validate(row, from_attributes=True)
    return EventDetail(
        **summary.model_dump(),
        diagnoses=[
            Diagnosis.model_validate(d, from_attributes=True)
            for d in read.diagnoses(connection, event_id)
        ],
    )
