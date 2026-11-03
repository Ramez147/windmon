import streamlit as st

from windmon_dashboard import api_client, ui

st.title("Pipeline-Status")
st.caption("Datenstrom: Simulator → RabbitMQ → Ingestion → Aggregation → Analyse")


@st.fragment(run_every=ui.REFRESH_S)
def render() -> None:
    try:
        status = api_client.pipeline()
    except api_client.ApiError as exc:
        ui.api_error(exc)
        return
    cols = st.columns(2)
    queue, dlq = status["queue"], status["dead_letter_queue"]
    cols[0].metric(
        f"Warteschlange {queue['name']}", "–" if queue["messages"] is None else queue["messages"]
    )
    cols[1].metric(
        f"Fehlerhafte Nachrichten ({dlq['name']})",
        "–" if dlq["messages"] is None else dlq["messages"],
    )
    if not status["broker_available"]:
        st.warning(
            "RabbitMQ-Management nicht erreichbar, Queue-Zahlen fehlen. "
            f"({status.get('broker_error') or 'unbekannter Fehler'})"
        )
    rows = [
        {
            "Turbine": t["name"],
            "Letzter Datenempfang": ui.fmt_time(t["latest_received_at"]),
            "Alter": ui.age(t["latest_received_at"]),
            "Letzter 10-Min-Bin": ui.fmt_time(t["latest_bin_at"]),
        }
        for t in status["turbines"]
    ]
    if rows:
        st.dataframe(rows, hide_index=True, width="stretch")
    else:
        st.info("Noch keine Turbinen vorhanden.")


render()
