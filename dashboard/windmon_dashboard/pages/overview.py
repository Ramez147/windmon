import streamlit as st

from windmon_dashboard import api_client, ui

st.title("Übersicht")
st.caption("Simulierte Daten · Ampel: grün = kein offenes Event, gelb/rot = Unterleistung")


@st.fragment(run_every=ui.REFRESH_S)
def render() -> None:
    try:
        data = api_client.turbines()
    except api_client.ApiError as exc:
        ui.api_error(exc)
        return
    if data.get("backfill_running"):
        st.info(
            "Historische Daten werden gerade eingespielt (Backfill). Bis der Live-Betrieb "
            "erreicht ist, kann die Ampel grau („keine aktuellen Daten“) anzeigen."
        )
    items = data.get("items", [])
    if not items:
        st.warning("Noch keine Turbinen vorhanden.")
        return
    columns = st.columns(min(4, len(items)))
    for index, turbine in enumerate(items):
        icon, label = ui.LIGHT.get(turbine["traffic_light"], ("⚪", turbine["traffic_light"]))
        with columns[index % len(columns)], st.container(border=True):
            st.subheader(f"{icon} {turbine['name']}")
            st.caption(f"{label} · {turbine['location']}")
            st.metric("Aktuelle Abweichung", ui.fmt_pct(turbine.get("current_deviation_pct")))
            event = turbine.get("open_event")
            if event:
                severity = ui.SEVERITY.get(event["severity"], event["severity"])
                st.markdown(
                    f"**Offenes Event** seit {ui.fmt_time(event['start_time'])}  \n"
                    f"Schwere: {severity} · max. {ui.fmt_pct(event['deviation_pct'])}"
                )
            else:
                st.markdown("Kein offenes Event")
            st.caption(f"Letzter Messwert: {ui.fmt_time(turbine.get('latest_sample_at'))}")


render()
