import streamlit as st

from windmon_dashboard import api_client, ui

st.title("Events & Diagnose")
st.caption("Underperformance-Events mit erklärter Ursache (regelbasiert, nachvollziehbar)")


def detail(event_id: str) -> None:
    try:
        event = api_client.event(event_id)
    except api_client.ApiError as exc:
        ui.api_error(exc)
        return
    severity = ui.SEVERITY.get(event["severity"], event["severity"])
    status = ui.STATUS.get(event["status"], event["status"])
    st.subheader(f"{event['turbine_name']}: Event seit {ui.fmt_time(event['start_time'])}")
    cols = st.columns(4)
    cols[0].metric("Status", status)
    cols[1].metric("Schwere", severity)
    cols[2].metric("Max. Abweichung", ui.fmt_pct(event["deviation_pct"]))
    cols[3].metric("Ende", ui.fmt_time(event["end_time"]) if event["end_time"] else "–")
    if event.get("reopen_count"):
        st.info(
            f"Event wurde {event['reopen_count']}× kurz unterbrochen: Die Abweichung lag "
            "zwischendurch unter der Schließschwelle und ist innerhalb von 24 Stunden "
            "wieder gestiegen."
        )
    diagnoses = event.get("diagnoses", [])
    if not diagnoses:
        st.write("Noch keine Diagnose vorhanden.")
        return
    st.markdown("#### Wahrscheinliche Ursachen")
    for rank, diagnosis in enumerate(diagnoses, start=1):
        with st.container(border=True):
            confidence = diagnosis["confidence_score"]
            st.markdown(f"**{rank}. {diagnosis['root_cause']}**")
            st.progress(confidence, text=f"Konfidenz {confidence * 100:.0f} %")
            st.markdown(f"**Messwerte:** {diagnosis['indicator_details']}")
            meaning, action = ui.EXPLANATIONS.get(diagnosis["root_cause"], ("", ""))
            if meaning:
                st.markdown(f"**Was bedeutet das?** {meaning}  \n**Empfohlene Prüfung:** {action}")


@st.fragment(run_every=ui.REFRESH_S)
def render() -> None:
    try:
        turbines = api_client.turbines()["items"]
    except api_client.ApiError as exc:
        ui.api_error(exc)
        return
    names = {"Alle": None} | {t["name"]: t["id"] for t in turbines}
    cols = st.columns(3)
    turbine = cols[0].selectbox("Turbine", list(names), key="ev_turbine")
    status = cols[1].selectbox("Status", ["Alle", "offen", "geschlossen"], key="ev_status")
    severity = cols[2].selectbox("Schwere", ["Alle", "niedrig", "mittel", "hoch"], key="ev_sev")
    reverse_status = {v: k for k, v in ui.STATUS.items()}
    reverse_severity = {v: k for k, v in ui.SEVERITY.items()}
    try:
        page = api_client.events(
            names[turbine], reverse_status.get(status), reverse_severity.get(severity)
        )
    except api_client.ApiError as exc:
        ui.api_error(exc)
        return
    items = page["items"]
    if not items:
        st.success("Keine Events für diese Auswahl.")
        return
    st.dataframe(
        [
            {
                "Turbine": e["turbine_name"],
                "Beginn": ui.fmt_time(e["start_time"]),
                "Ende": ui.fmt_time(e["end_time"]),
                "Status": ui.STATUS.get(e["status"], e["status"]),
                "Schwere": ui.SEVERITY.get(e["severity"], e["severity"]),
                "Max. Abweichung": ui.fmt_pct(e["deviation_pct"]),
                "Unterbrechungen": e["reopen_count"],
            }
            for e in items
        ],
        hide_index=True,
        width="stretch",
    )
    labels = {
        f"{e['turbine_name']} · {ui.fmt_time(e['start_time'])} · "
        f"{ui.STATUS.get(e['status'], e['status'])}": e["id"]
        for e in items
    }
    chosen = st.selectbox("Details anzeigen", list(labels), key="ev_detail")
    detail(labels[chosen])


render()
