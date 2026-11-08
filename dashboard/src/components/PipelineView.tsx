"use client";

import { ArrowRight } from "lucide-react";

import { EmptyState, ErrorState, Kpi, Skeleton, Tile, TimeStamp } from "@/components/ui";
import type { PipelineStatus } from "@/lib/api";
import { fmtAge, fmtNumber } from "@/lib/format";
import { usePipeline } from "@/lib/hooks";

type Tone = "green" | "red" | "grey";
interface Stage {
  name: string;
  tone: Tone;
  state: string;
  detail: string;
}

function newest(values: (string | null | undefined)[]): string | null {
  const times = values.filter((value): value is string => Boolean(value));
  return times.length ? (times.sort().at(-1) ?? null) : null;
}

/** Only states the API really reports; the rest is labelled as unknown, not guessed. */
export function pipelineStages(status: PipelineStatus): Stage[] {
  const received = newest(status.turbines.map((t) => t.latest_received_at));
  const bin = newest(status.turbines.map((t) => t.latest_bin_at));
  return [
    { name: "Simulator", tone: "grey", state: "kein eigener Status", detail: "Sichtbar nur über den Datenempfang" },
    status.broker_available
      ? { name: "RabbitMQ", tone: "green", state: "erreichbar", detail: `Warteschlange: ${fmtNumber(status.queue.messages ?? 0)}` }
      : { name: "RabbitMQ", tone: "red", state: "nicht erreichbar", detail: "Queue-Zahlen fehlen" },
    received
      ? { name: "Ingestion", tone: "green", state: "Daten empfangen", detail: `Zuletzt ${fmtAge(received)}` }
      : { name: "Ingestion", tone: "grey", state: "noch keine Daten", detail: "Kein Empfang gemeldet" },
    bin
      ? { name: "Aggregation", tone: "green", state: "Bins vorhanden", detail: "Letzter Bin siehe Tabelle" }
      : { name: "Aggregation", tone: "grey", state: "noch keine Bins", detail: "Kein 10-Min-Bin gemeldet" },
    { name: "Analyse", tone: "grey", state: "kein eigener Status", detail: "Ergebnisse unter Events & Diagnose" },
  ];
}

function Flow({ status }: { status: PipelineStatus }) {
  const stages = pipelineStages(status);
  return (
    <ol className="flow" aria-label="Datenfluss von links nach rechts">
      {stages.map((stage, index) => (
        <li key={stage.name}>
          <div className="flow-box">
            <div className="flow-name">{stage.name}</div>
            <div className={`tone-${stage.tone} flow-state`}>
              <span className={`dot ${stage.tone === "green" ? "on" : stage.tone === "red" ? "off" : ""}`} aria-hidden="true" /> {stage.state}
            </div>
            <div className="flow-detail">{stage.detail}</div>
          </div>
          {index < stages.length - 1 ? <ArrowRight size={16} aria-hidden="true" className="flow-arrow" /> : null}
        </li>
      ))}
    </ol>
  );
}

export function PipelineView() {
  const { data, error, isLoading, mutate } = usePipeline();

  if (error) {
    return <Tile title="Pipeline"><ErrorState message={error.message} onRetry={() => void mutate()} /></Tile>;
  }
  if (isLoading || !data) {
    return <Tile title="Pipeline"><Skeleton height={200} /></Tile>;
  }
  const count = (value: number | null | undefined) => (value === null || value === undefined ? "–" : fmtNumber(value));

  return (
    <div className="grid">
      {!data.broker_available ? (
        <div className="span-12 notice no-margin" role="status">
          <span>
            <strong>RabbitMQ-Management nicht erreichbar.</strong> Queue-Zahlen fehlen, die übrigen Werte sind aktuell.
            {data.broker_error ? ` (${data.broker_error})` : ""}
          </span>
        </div>
      ) : null}
      <Tile title="Datenfluss" className="span-12"><Flow status={data} /></Tile>
      <Tile title="Warteschlange" className="span-6"><Kpi value={count(data.queue.messages)} label={`Nachrichten in ${data.queue.name}`} /></Tile>
      <Tile title="Fehlerhafte Nachrichten" className="span-6"><Kpi value={count(data.dead_letter_queue.messages)} label={`Nachrichten in ${data.dead_letter_queue.name}`} /></Tile>
      <Tile title="Datenempfang je Turbine" className="span-12">
        {data.turbines.length === 0 ? (
          <EmptyState>Noch keine Turbinen vorhanden.</EmptyState>
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-label="Tabelle Datenempfang, horizontal scrollbar">
            <table>
              <caption className="sr-only">Letzter Datenempfang und letzter 10-Minuten-Bin je Turbine</caption>
              <thead>
                <tr>
                  <th scope="col">Turbine</th>
                  <th scope="col">Letzter Datenempfang</th>
                  <th scope="col">Alter</th>
                  <th scope="col">Letzter 10-Min-Bin</th>
                </tr>
              </thead>
              <tbody>
                {data.turbines.map((turbine) => (
                  <tr key={turbine.turbine_id}>
                    <td>{turbine.name}</td>
                    <td><TimeStamp value={turbine.latest_received_at} /></td>
                    <td>{fmtAge(turbine.latest_received_at)}</td>
                    <td><TimeStamp value={turbine.latest_bin_at} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Tile>
    </div>
  );
}
