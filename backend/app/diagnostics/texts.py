"""German root causes and indicator sentences (SPEC §5.3). Pure formatting only."""

ROOT_CAUSES = {
    "R1": "Fehlausrichtung der Gondel (Yaw-Error)",
    "R2": "Pitch-Fehlstellung",
    "R3": "Generator-Überhitzung / Leistungsreduzierung",
    "R4": "Verschmutzung / Rotorblatt-Ineffizienz",
    "FALLBACK": "Unklare Ursache – manuelle Prüfung empfohlen",
}


def fmt(value: float, digits: int = 1) -> str:
    """German decimal comma with fixed digits: 20.06 -> '20,1'."""
    return f"{value:.{digits}f}".replace(".", ",")


def fmt_limit(value: float) -> str:
    """Thresholds without trailing zeros: 8.0 -> '8', 0.5 -> '0,5'."""
    return f"{value:g}".replace(".", ",")


def intervals(n: int) -> str:
    return f"{n} Messintervall" if n == 1 else f"{n} Messintervalle"


def power_sentence(mean_deviation: float | None) -> str:
    if mean_deviation is None:
        return "Abweichung zur Soll-Kennlinie nicht bewertbar."
    direction = "unter" if mean_deviation >= 0 else "über"
    return f"Ist-Leistung im Mittel {fmt(abs(mean_deviation), 0)} % {direction} Soll-Kennlinie."


def yaw(median: float, limit: float, n: int, spread: float, max_spread: float, power: str) -> str:
    return (
        f"Mittlerer Yaw-Fehler {fmt(median)}° (Schwelle {fmt_limit(limit)}°) über {intervals(n)}, "
        f"Streuung {fmt(spread)}° (Grenze {fmt_limit(max_spread)}°, systematisch). {power}"
    )


def pitch(mean: float, expected: float, tolerance: float, n: int, power: str) -> str:
    return (
        f"Mittlerer Pitch-Winkel unterhalb Nennwind {fmt(mean)}° (erwartet {fmt_limit(expected)}°, "
        f"Toleranz {fmt_limit(tolerance)}°) über {intervals(n)}. {power}"
    )


def temperature(mean: float, limit: float, n: int, power: str) -> str:
    return (
        f"Mittlere Generatortemperatur {fmt(mean)} °C (Schwelle {fmt_limit(limit)} °C) "
        f"über {intervals(n)}. {power}"
    )


def soiling(
    slope: float, limit: float, days: float, points: int, current: float, low: float, high: float
) -> str:
    return (
        f"Abweichung steigt über {fmt(days)} Tage um {fmt(slope)} % pro Tag "
        f"(Schwelle {fmt_limit(limit)} % pro Tag, {intervals(points)}). "
        f"Aktuelle Abweichung {fmt(current)} % im Bereich {fmt_limit(low)}–{fmt_limit(high)} %; "
        f"Yaw, Pitch und Temperatur unauffällig."
    )


def fallback(summaries: list[str], n: int, power: str) -> str:
    return (
        f"Keine Regel greift ({'; '.join(summaries)}). {power[:-1]} über {intervals(n)}. "
        f"Manuelle Prüfung empfohlen."
    )


# Short summaries used inside the fallback sentence
def summary_not_assessable(what: str, reason: str) -> str:
    return f"{what} nicht bewertbar: {reason}"


def summary_value(what: str, value: str, limit: str) -> str:
    return f"{what} {value} (Schwelle {limit})"
