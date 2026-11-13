// Building blocks of the printable A4 documents (M13): report and maintenance protocol.
import type { ReactNode } from "react";

import type { EventRow } from "@/lib/export-columns";
import { fmtNumber, fmtPct, fmtTime } from "@/lib/format";
import { EXPLANATIONS, SEVERITY, STATUS } from "@/lib/labels";

export function PaperHead({ title, children, created }: { title: string; children?: ReactNode; created: string }) {
  return (
    <header className="paper-head">
      <div>
        <h1>{title}</h1>
        <p className="paper-note">WindMon · Demo-Windpark Friedrichskoog · simulierte SCADA-Daten</p>
        {children}
      </div>
      <div className="paper-meta">
        Erstellt am {fmtTime(created)}
        <br />
        Zeiten in Ortszeit, Tage in UTC
      </div>
    </header>
  );
}

/** Checked by / date / signature lines plus a remarks box. */
export function SignOff() {
  return (
    <section aria-label="Prüfvermerke">
      <h2>Prüfvermerke</h2>
      <div className="paper-sign">
        <div aria-hidden="true" />
        <div aria-hidden="true" />
        <div aria-hidden="true" />
      </div>
      <div className="paper-sign" style={{ marginTop: 0 }}>
        <span>Geprüft von</span>
        <span>Datum</span>
        <span>Unterschrift</span>
      </div>
      <div className="paper-remarks">Bemerkungen</div>
    </section>
  );
}

export function EventTable({ events, withAction = false }: { events: EventRow[]; withAction?: boolean }) {
  return (
    <table>
      <thead>
        <tr>
          <th scope="col">Turbine</th>
          <th scope="col">Beginn</th>
          <th scope="col">Ende</th>
          <th scope="col">Status</th>
          <th scope="col">Schwere</th>
          <th scope="col" className="num">Max. Abw.</th>
          <th scope="col">Wahrscheinliche Ursache</th>
          {withAction ? <th scope="col">Empfohlene Prüfung</th> : null}
        </tr>
      </thead>
      <tbody>
        {events.map((e) => {
          const cause = e.diagnoses?.[0];
          return (
            <tr key={e.id}>
              <th scope="row">{e.turbine_name}</th>
              <td>{fmtTime(e.start_time)}</td>
              <td>{e.end_time ? fmtTime(e.end_time) : "–"}</td>
              <td>{STATUS[e.status]}</td>
              <td>{SEVERITY[e.severity]}</td>
              <td className="num">{fmtPct(e.deviation_pct)}</td>
              <td>
                {cause ? `${cause.root_cause} (${fmtNumber(cause.confidence_score * 100)} %)` : "–"}
                {e.reopen_count ? <span className="paper-note"> · {fmtNumber(e.reopen_count)}× unterbrochen</span> : null}
              </td>
              {withAction ? <td>{cause ? (EXPLANATIONS[cause.root_cause]?.action ?? "–") : "–"}</td> : null}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
