"""Pure classification of a consumed batch into insertable rows and rejects."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from app.schemas.telemetry import (
    TelemetryMessage,
    TelemetryValidationError,
    ValidationContext,
    validate_telemetry,
)


@dataclass(frozen=True)
class Rejected:
    index: int
    reason: str


@dataclass(frozen=True)
class ClassifiedBatch:
    valid_rows: list[dict[str, Any]] = field(default_factory=list)
    # Batch index of the message each valid row came from (same order as valid_rows)
    valid_indices: list[int] = field(default_factory=list)
    rejected: list[Rejected] = field(default_factory=list)


def to_raw_row(message: TelemetryMessage) -> dict[str, Any]:
    row = message.model_dump()
    row["status_flag"] = message.status_flag.value
    return row


def classify_batch(bodies: Sequence[bytes], context: ValidationContext) -> ClassifiedBatch:
    """Validate every body; duplicates (turbine_id, timestamp) keep the first occurrence.

    Duplicates are not rejects: the same sample may legitimately arrive twice
    (redelivery, simulator restart) and is simply ignored, as ON CONFLICT would.
    """
    result = ClassifiedBatch()
    seen: set[tuple[Any, Any]] = set()
    for index, raw in enumerate(bodies):
        try:
            message = validate_telemetry(raw, context)
        except TelemetryValidationError as exc:
            result.rejected.append(Rejected(index=index, reason=exc.reason))
            continue
        key = (message.turbine_id, message.timestamp)
        if key not in seen:
            seen.add(key)
            result.valid_rows.append(to_raw_row(message))
            result.valid_indices.append(index)
    return result
