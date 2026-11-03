from datetime import datetime, timedelta
from typing import Any

import plotly.graph_objects as go
import streamlit as st

from windmon_dashboard import api_client, ui

BAND_PCT = 12.0  # display band ±12 % around the reference curve (SPEC §8)
RANGES = {"Letzte 24 Stunden": 1, "Letzte 3 Tage": 3, "Letzte 8 Tage": 8, "Alles": None}

st.title("Power Curve")
st.caption("Ist-Punkte (10-Minuten-Mittel) gegen die Soll-Kennlinie (generisch, simuliert)")


def figure(curve: dict[str, Any], start: datetime | None) -> go.Figure:
    reference = curve["reference"]
    winds = [p["wind_speed_ms"] for p in reference]
    powers = [p["power_kw"] for p in reference]
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=winds,
            y=[p * (1 + BAND_PCT / 100) for p in powers],
            mode="lines",
            line={"width": 0},
            showlegend=False,
            hoverinfo="skip",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=winds,
            y=[p * (1 - BAND_PCT / 100) for p in powers],
            mode="lines",
            line={"width": 0},
            fill="tonexty",
            fillcolor="rgba(46, 125, 50, 0.15)",
            name=f"Band ±{BAND_PCT:g} %",
            hoverinfo="skip",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=winds,
            y=powers,
            mode="lines",
            name="Soll-Kennlinie",
            line={"color": "#2e7d32", "width": 3},
        )
    )
    points = curve["points"]
    valid = [p for p in points if p["is_valid"]]
    filtered = [p for p in points if not p["is_valid"]]
    fig.add_trace(
        go.Scatter(
            x=[p["wind_speed_ms"] for p in valid],
            y=[p["active_power_kw"] for p in valid],
            mode="markers",
            name="Ist (gültig)",
            marker={"color": "#1565c0", "size": 5},
            customdata=[
                [ui.fmt_time(p["timestamp"]), ui.fmt_pct(p["deviation_pct"])] for p in valid
            ],
            hovertemplate="%{customdata[0]}<br>Wind %{x:.1f} m/s<br>Ist %{y:.0f} kW"
            "<br>Abweichung %{customdata[1]}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=[p["wind_speed_ms"] for p in filtered],
            y=[p["active_power_kw"] for p in filtered],
            mode="markers",
            name="Gefiltert (nicht bewertet)",
            marker={"color": "#9e9e9e", "size": 5, "symbol": "x"},
            customdata=[
                [
                    ui.fmt_time(p["timestamp"]),
                    ui.FILTER_REASON.get(p["filter_reason"], p["filter_reason"]),
                ]
                for p in filtered
            ],
            hovertemplate="%{customdata[0]}<br>Wind %{x:.1f} m/s<br>Ist %{y:.0f} kW"
            "<br>Grund: %{customdata[1]}<extra></extra>",
        )
    )
    fig.update_layout(
        xaxis_title="Windgeschwindigkeit [m/s]",
        yaxis_title="Leistung [kW]",
        height=520,
        legend={"orientation": "h", "y": -0.2},
        margin={"l": 10, "r": 10, "t": 10, "b": 10},
    )
    return fig


@st.fragment(run_every=ui.REFRESH_S)
def render(turbine: dict[str, Any], days: int | None) -> None:
    start = None
    if days and turbine.get("latest_bin_at"):
        start = datetime.fromisoformat(turbine["latest_bin_at"]) - timedelta(days=days)
    try:
        curve = api_client.power_curve(turbine["id"], start)
    except api_client.ApiError as exc:
        ui.api_error(exc)
        return
    if not curve["points"]:
        st.info("Für diesen Zeitraum liegen noch keine 10-Minuten-Werte vor.")
    st.plotly_chart(figure(curve, start), width="stretch")
    valid = [p for p in curve["points"] if p["is_valid"]]
    st.caption(
        f"{len(curve['points'])} Bins, davon {len(valid)} gültig, "
        f"{len(curve['points']) - len(valid)} gefiltert (Sturm, Schwachwind, Stillstand, "
        "Störung). Gefilterte Bins werden nie bewertet."
        + (" Ältere Bins wurden ausgeblendet." if curve.get("truncated") else "")
    )


try:
    turbines = api_client.turbines()["items"]
except api_client.ApiError as exc:
    ui.api_error(exc)
    st.stop()
if not turbines:
    st.warning("Noch keine Turbinen vorhanden.")
    st.stop()
left, right = st.columns(2)
names = {t["name"]: t for t in turbines}
choice = left.selectbox("Turbine", list(names))
period = right.selectbox("Zeitraum", list(RANGES), index=2)
render(names[choice], RANGES[period])
