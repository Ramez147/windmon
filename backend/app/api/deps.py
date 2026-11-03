from collections.abc import Iterator
from typing import TYPE_CHECKING, Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import Connection

if TYPE_CHECKING:
    from app.api.main import AppState


def get_state(request: Request) -> "AppState":
    return request.app.state.windmon  # type: ignore[no-any-return]


def get_connection(state: Annotated["AppState", Depends(get_state)]) -> Iterator[Connection]:
    with state.engine.connect() as connection:
        yield connection


def check_limit(limit: int, state: "AppState") -> int:
    if limit > state.settings.api_max_limit:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"limit must be <= {state.settings.api_max_limit}",
        )
    return limit
