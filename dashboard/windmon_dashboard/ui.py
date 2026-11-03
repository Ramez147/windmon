"""Shared German labels, formatting and explanations for the dashboard pages."""

import os
from datetime import UTC, datetime

import streamlit as st

from windmon_dashboard.api_client import ApiError

REFRESH_S = float(os.environ.get("DASHBOARD_REFRESH_S", "15"))

LIGHT = {
    "green": ("🟢", "Normalbetrieb"),
    "yellow": ("🟡", "Leichte Unterleistung"),
    "red": ("🔴", "Deutliche Unterleistung"),
    "grey": ("⚪", "Keine aktuellen Daten"),
}
SEVERITY = {"low": "niedrig", "medium": "mittel", "high": "hoch"}
STATUS = {"open": "offen", "closed": "geschlossen"}
FILTER_REASON = {
    "storm": "Sturm-Schutzabschaltung",
    "low_wind": "Schwachwind",
    "status": "Anlage gestoppt / Wartung / gedrosselt",
    "fault": "Gemeldete Störung",
    "insufficient_samples": "Zu wenige Messwerte",
}

# Plain-language help for service technicians, keyed by root cause
EXPLANATIONS = {
    "Fehlausrichtung der Gondel (Yaw-Error)": (
        "Die Gondel steht dauerhaft schräg zum Wind. Der Rotor erntet dadurch weniger Energie.",
        "Windrichtungsgeber und Azimut-/Yaw-System prüfen, Ausrichtung kalibrieren.",
    ),
    "Pitch-Fehlstellung": (
        "Die Rotorblätter sind bei Teillast stärker verstellt als nötig und nehmen weniger Kraft "
        "aus dem Wind.",
        "Pitch-Antriebe, Blattwinkel-Sensoren und Pitch-Regelung prüfen.",
    ),
    "Generator-Überhitzung / Leistungsreduzierung": (
        "Der Generator ist zu heiß; die Anlage reduziert ihre Leistung zum Schutz.",
        "Kühlung (Lüfter, Filter, Kühlmittel) und Lager prüfen.",
    ),
    "Verschmutzung / Rotorblatt-Ineffizienz": (
        "Die Leistung sinkt langsam über Tage, ohne Auffälligkeiten bei Yaw, Pitch oder "
        "Temperatur, typisch für Schmutz, Insekten oder Erosion an den Blättern.",
        "Rotorblätter inspizieren und bei Bedarf reinigen bzw. Vorderkante instand setzen.",
    ),
    "Unklare Ursache – manuelle Prüfung empfohlen": (
        "Die Unterleistung ist eindeutig, aber keine der hinterlegten Regeln erklärt sie.",
        "Anlage vor Ort prüfen; Messwerte im Indikatortext als Ausgangspunkt nutzen.",
    ),
}


def fmt_pct(value: float | None, digits: int = 1) -> str:
    return "–" if value is None else f"{value:.{digits}f} %".replace(".", ",")


def fmt_time(value: str | None) -> str:
    if not value:
        return "–"
    return datetime.fromisoformat(value).astimezone(UTC).strftime("%d.%m.%Y %H:%M UTC")


def age(value: str | None) -> str:
    if not value:
        return "–"
    seconds = (datetime.now(UTC) - datetime.fromisoformat(value)).total_seconds()
    if seconds < 120:
        return f"vor {seconds:.0f} s"
    if seconds < 7200:
        return f"vor {seconds / 60:.0f} min"
    return f"vor {seconds / 3600:.1f} h".replace(".", ",")


def api_error(exc: ApiError) -> None:
    st.error(
        f"**Daten derzeit nicht verfügbar.** {exc}\n\n"
        "Die Seite versucht es automatisch erneut, sobald das Backend wieder antwortet."
    )
