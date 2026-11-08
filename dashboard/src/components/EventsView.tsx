"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { EmptyState, ErrorState, Skeleton, Tile, TimeStamp } from "@/components/ui";
import type { EventPage } from "@/lib/api";
import { fmtNumber, fmtPct } from "@/lib/format";
import { useEvents, useTurbines } from "@/lib/hooks";
import { SEVERITY, STATUS } from "@/lib/labels";

function EventsTable({ page }: { page: EventPage }) {
  return (
    <div className="table-wrap" tabIndex={0} role="region" aria-label="Tabelle der Events, horizontal scrollbar">
      <table>
        <caption className="sr-only">Underperformance-Events, neueste zuerst</caption>
        <thead>
          <tr>
            <th scope="col">Turbine</th>
            <th scope="col">Beginn</th>
            <th scope="col">Ende</th>
            <th scope="col">Status</th>
            <th scope="col">Schwere</th>
            <th scope="col">Max. Abweichung</th>
            <th scope="col">Unterbrechungen</th>
          </tr>
        </thead>
        <tbody>
          {page.items.map((event) => (
            <tr key={event.id}>
              <td><Link href={`/events/${event.id}`}>{event.turbine_name}</Link></td>
              <td><TimeStamp value={event.start_time} /></td>
              <td><TimeStamp value={event.end_time} /></td>
              <td>{STATUS[event.status]}</td>
              <td>
                <span className={`badge ${event.severity === "low" ? "tone-yellow" : "tone-red"}`}>
                  {SEVERITY[event.severity]}
                </span>
              </td>
              <td>{fmtPct(event.deviation_pct)}</td>
              <td>{fmtNumber(event.reopen_count)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function EventsView() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const turbines = useTurbines();
  const turbine = params.get("turbine");
  const status = params.get("status");
  const severity = params.get("severity");
  const { data, error, isLoading, mutate } = useEvents({ turbine_id: turbine, status, severity });

  function setParam(key: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    const text = next.toString();
    router.replace(text ? `${pathname}?${text}` : pathname, { scroll: false });
  }

  return (
    <>
      <div className="filters">
        <label className="field">
          Turbine
          <select value={turbine ?? ""} onChange={(e) => setParam("turbine", e.target.value)}>
            <option value="">Alle</option>
            {turbines.data?.items.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
        </label>
        <label className="field">
          Status
          <select value={status ?? ""} onChange={(e) => setParam("status", e.target.value)}>
            <option value="">Alle</option>
            {Object.entries(STATUS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <label className="field">
          Schwere
          <select value={severity ?? ""} onChange={(e) => setParam("severity", e.target.value)}>
            <option value="">Alle</option>
            {Object.entries(SEVERITY).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
      </div>
      <Tile title="Events">
        {error ? (
          <ErrorState message={error.message} onRetry={() => void mutate()} />
        ) : isLoading || !data ? (
          <Skeleton height={160} />
        ) : data.items.length === 0 ? (
          <EmptyState>Keine Events für diese Auswahl.</EmptyState>
        ) : (
          <EventsTable page={data} />
        )}
      </Tile>
    </>
  );
}
