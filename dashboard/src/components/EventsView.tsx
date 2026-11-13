"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { ExportMenu } from "@/components/ExportMenu";
import { EventTable, PaperHead, SignOff } from "@/components/Paper";
import { usePrint } from "@/components/Print";
import { BarSelect, EmptyState, ErrorState, PageHeader, SeverityBadge, Skeleton, Tile, TimeStamp } from "@/components/ui";
import { withDiagnoses, type EventPage } from "@/lib/api";
import { useConfig } from "@/lib/config";
import { download, exportName, MIME, toCsv } from "@/lib/export";
import { EVENT_COLUMNS } from "@/lib/export-columns";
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
            <th scope="col" className="num">Max. Abweichung</th>
            <th scope="col" className="num">Unterbrechungen</th>
          </tr>
        </thead>
        <tbody>
          {page.items.map((event) => (
            <tr key={event.id}>
              <td><Link href={`/events/${event.id}`}>{event.turbine_name}</Link></td>
              <td><TimeStamp value={event.start_time} /></td>
              <td><TimeStamp value={event.end_time} /></td>
              <td>{STATUS[event.status]}</td>
              <td><SeverityBadge severity={event.severity} /></td>
              <td className="num">{fmtPct(event.deviation_pct)}</td>
              <td className="num">{fmtNumber(event.reopen_count)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const STATUS_OPTIONS = [{ value: "", label: "Alle" }, ...Object.entries(STATUS).map(([value, label]) => ({ value, label }))];
const SEVERITY_OPTIONS = [{ value: "", label: "Alle" }, ...Object.entries(SEVERITY).map(([value, label]) => ({ value, label }))];

export function EventsView() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const { apiTimeoutMs } = useConfig();
  const { print, portal } = usePrint();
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

  const turbineName = turbines.data?.items.find((t) => t.id === turbine)?.name ?? null;
  const filterText = [
    `Turbine: ${turbineName ?? "alle"}`,
    `Status: ${status ? STATUS[status as keyof typeof STATUS] : "alle"}`,
    `Schwere: ${severity ? SEVERITY[severity as keyof typeof SEVERITY] : "alle"}`,
  ].join(" · ");
  const events = data?.items ?? [];
  const name = (content: string, ext: string) => exportName({ content, turbine: turbineName, ext });
  const exports = [
    {
      label: "Event-Historie (CSV)",
      hint: "Gefilterte Events mit Hauptursache und Konfidenz",
      disabled: !events.length,
      run: async () => download(name("events", "csv"), toCsv(await withDiagnoses(events, apiTimeoutMs), EVENT_COLUMNS), MIME.csv),
    },
    {
      label: "Wartungsprotokoll (PDF)",
      hint: "Druckansicht mit Ursache und empfohlener Prüfung; im Druckdialog „Als PDF speichern“ wählen",
      disabled: !events.length,
      run: async () => {
        const rows = await withDiagnoses(events, apiTimeoutMs);
        print(
          <article className="paper">
            <PaperHead title="Wartungsprotokoll Unterleistung" created={new Date().toISOString()}>
              <p className="paper-note">{filterText}</p>
            </PaperHead>
            <section>
              <h2>Events ({rows.length})</h2>
              <EventTable events={rows} withAction />
            </section>
            <SignOff />
          </article>,
        );
      },
    },
  ];

  return (
    <>
      <PageHeader
        title="Events & Diagnose"
        lead="Erkannte Unterleistungs-Phasen mit Schwere und regelbasierter Ursachen-Diagnose."
        actions={<ExportMenu items={exports} />}
      >
        <BarSelect
          label="Turbine"
          value={turbine ?? ""}
          onChange={(v) => setParam("turbine", v)}
          options={[{ value: "", label: "Alle" }, ...(turbines.data?.items.map((t) => ({ value: t.id, label: t.name })) ?? [])]}
        />
        <BarSelect label="Status" value={status ?? ""} onChange={(v) => setParam("status", v)} options={STATUS_OPTIONS} />
        <BarSelect label="Schwere" value={severity ?? ""} onChange={(v) => setParam("severity", v)} options={SEVERITY_OPTIONS} />
      </PageHeader>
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
      {portal}
    </>
  );
}
