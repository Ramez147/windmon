"""diagnose_event against PostgreSQL: replace in one transaction, idempotent (B8)."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, insert, select

from app.core.config import Settings
from app.models import DiagnosticLog, TelemetryData, UnderperformanceEvent
from app.tasks.analysis import analyze_turbine
from app.tasks.diagnosis import diagnose_event
from tests.integration.test_analysis_job import P_SOLL, T4, clean_t4  # noqa: F401

pytestmark = pytest.mark.integration

BIN0 = datetime(2033, 6, 1, 0, 0, tzinfo=UTC)
STEP = timedelta(minutes=10)


def add(engine: Engine, n: int, start: int = 0, yaw: float = 20.0, temp: float = 60.0) -> None:
    rows: list[dict[str, Any]] = [
        {
            "turbine_id": T4,
            "timestamp": BIN0 + (start + i) * STEP,
            "wind_speed_ms": 8.0,
            "active_power_kw": P_SOLL * 0.83,  # 17 % below the curve
            "pitch_angle_deg": 0.3,
            "generator_temp_c": temp,
            "yaw_error_deg": yaw + 0.1 * (i % 3),
            "status_flag": "OPERATING",
            "sample_count": 60,
            "is_valid": True,
            "filter_reason": None,
        }
        for i in range(n)
    ]
    with engine.begin() as connection:
        connection.execute(insert(TelemetryData), rows)


def event_id(engine: Engine) -> uuid.UUID:
    with engine.connect() as connection:
        return connection.execute(
            select(UnderperformanceEvent.id).where(UnderperformanceEvent.turbine_id == T4)
        ).scalar_one()


def logs(engine: Engine) -> list[Any]:
    with engine.connect() as connection:
        return list(
            connection.execute(
                select(DiagnosticLog)
                .join(UnderperformanceEvent)
                .where(UnderperformanceEvent.turbine_id == T4)
                .order_by(DiagnosticLog.confidence_score.desc())
            ).all()
        )


def test_systematic_yaw_event_gets_r1_with_german_evidence(
    engine: Engine,
    db_settings: Settings,
    clean_t4: None,  # noqa: F811
) -> None:
    add(engine, 6)
    analyze_turbine(engine, db_settings, T4)

    outcome = diagnose_event(engine, db_settings, event_id(engine))

    [row] = logs(engine)
    assert outcome.changed
    assert row.root_cause == "Fehlausrichtung der Gondel (Yaw-Error)"
    assert 0.4 <= row.confidence_score <= 1.0
    assert row.indicator_details.startswith("Mittlerer Yaw-Fehler 20,1° (Schwelle 8°) über 3 ")
    assert "Ist-Leistung im Mittel 17 % unter Soll-Kennlinie." in row.indicator_details


def test_second_run_changes_nothing(
    engine: Engine,
    db_settings: Settings,
    clean_t4: None,  # noqa: F811
) -> None:
    add(engine, 6)
    analyze_turbine(engine, db_settings, T4)
    diagnose_event(engine, db_settings, event_id(engine))
    before = [(r.id, r.created_at) for r in logs(engine)]

    again = diagnose_event(engine, db_settings, event_id(engine))

    assert again.changed is False
    assert [(r.id, r.created_at) for r in logs(engine)] == before


def test_new_evidence_replaces_all_rows_sorted_by_confidence(
    engine: Engine,
    db_settings: Settings,
    clean_t4: None,  # noqa: F811
) -> None:
    add(engine, 6)
    analyze_turbine(engine, db_settings, T4)
    diagnose_event(engine, db_settings, event_id(engine))

    add(engine, 3, start=6, temp=101.0)  # the generator now runs hot as well
    analyze_turbine(engine, db_settings, T4)
    diagnose_event(engine, db_settings, event_id(engine))

    rows = logs(engine)
    assert [r.root_cause for r in rows] == [
        "Fehlausrichtung der Gondel (Yaw-Error)",
        "Generator-Überhitzung / Leistungsreduzierung",
    ]
    assert rows[0].confidence_score >= rows[1].confidence_score


def test_two_bin_event_falls_back_because_r1_needs_three_bins(
    engine: Engine,
    db_settings: Settings,
    clean_t4: None,  # noqa: F811
) -> None:
    add(engine, 2)
    analyze_turbine(engine, db_settings, T4)

    diagnose_event(engine, db_settings, event_id(engine))

    [row] = logs(engine)
    assert row.root_cause == "Unklare Ursache – manuelle Prüfung empfohlen"
    assert row.confidence_score == pytest.approx(0.2)
    assert "Yaw nicht bewertbar: 2 von 3 Messintervallen" in row.indicator_details


def test_unknown_event_is_ignored(engine: Engine, db_settings: Settings) -> None:
    assert diagnose_event(engine, db_settings, uuid.uuid4()).changed is False
