"""Domain enumerations shared by schemas, models and domain logic (SPEC §3, §4, §5)."""

from enum import StrEnum


class StatusFlag(StrEnum):
    OPERATING = "OPERATING"
    STOPPED = "STOPPED"
    MAINTENANCE = "MAINTENANCE"
    CURTAILED = "CURTAILED"
    FAULT = "FAULT"


class FilterReason(StrEnum):
    STORM = "storm"
    LOW_WIND = "low_wind"
    STATUS = "status"
    FAULT = "fault"
    INSUFFICIENT_SAMPLES = "insufficient_samples"


class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class EventStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"
