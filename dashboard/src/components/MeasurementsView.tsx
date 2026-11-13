"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo } from "react";

import { MeasurementsChart } from "@/components/charts/MeasurementsChart";
import { saveChart } from "@/components/charts/registry";
import { WindRose } from "@/components/charts/WindRose";
import { ExportMenu } from "@/components/ExportMenu";
import { BarSelect, EmptyState, ErrorState, PageHeader, Skeleton, Tile } from "@/components/ui";
import type { TelemetryBin, TelemetryPage, Turbine } from "@/lib/api";
import { download, exportName, MIME, toCsv } from "@/lib/export";
import { TELEMETRY_COLUMNS } from "@/lib/export-columns";
import { fmtNumber } from "@/lib/format";
import { useTelemetry, useTurbines } from "@/lib/hooks";
import { quantityStats, WIND_CLASSES, windClassLabel, windRose, COMPASS } from "@/lib/measurements";

const RANGES = [
  { value: "1", label: "Letzte 24 Stunden", days: 1 },
  { value: "3", label: "Letzte 3 Tage", days: 3 },
  { value: "8", label: "Letzte 8 Tage", days: 8 },
];

function periodStart(turbine: Turbine, days: number): string | null {
  if (!turbine.latest_bin_at) return null;
  return new Date(new Date(turbine.latest_bin_at).getTime() - days * 86_400_000).toISOString();
}

const value = (v: number | null, digits: number) => (v === null ? "–" : fmtNumber(v, digits));

function StatsTable({ bins }: { bins: TelemetryBin[] }) {
  const stats = useMemo(() => quantityStats(bins), [bins]);
  return (
    <div className="table-wrap table-compact" tabIndex={0} role="region" aria-label="Kennwerte, horizontal scrollbar">
      <table>
        <caption className="sr-only">Minimum, Mittelwert und Maximum je Messgröße im gewählten Zeitraum</caption>
        <thead>
          <tr>
            <th scope="col">Messgröße</th>
            <th scope="col" className="num">Min</th>
            <th scope="col" className="num">Mittel</th>
            <th scope="col" className="num">Max</th>
          </tr>
        </thead>
        <tbody>
          {stats.map(({ quantity, count, min, mean, max }) => (
            <tr key={quantity.key} title={`${fmtNumber(count)} Bins mit Wert`}>
              <th scope="row">
                {quantity.label} <span className="unit">{quantity.unit}</span>
              </th>
              <td className="num">{value(min, quantity.digits)}</td>
              <td className="num">{value(mean, quantity.digits)}</td>
              <td className="num">{value(max, quantity.digits)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function RoseTable({ shares }: { shares: number[][] }) {
  return (
    <details className="section-gap">
      <summary>Windrose als Tabelle</summary>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Windrose-Tabelle, horizontal scrollbar">
        <table>
          <caption className="sr-only">Anteil der Bins in Prozent je Richtung und Windklasse</caption>
          <thead>
            <tr>
              <th scope="col">Richtung</th>
              {WIND_CLASSES.map((_, i) => <th key={i} scope="col">{windClassLabel(i)}</th>)}
            </tr>
          </thead>
          <tbody>
            {COMPASS.map((sector, s) => (
              <tr key={sector}>
                <th scope="row">{sector}</th>
                {shares.map((row, c) => <td key={c}>{fmtNumber(row[s] ?? 0, 1)} %</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

function Measurements({ turbine, page }: { turbine: Turbine; page: TelemetryPage }) {
  const rose = useMemo(() => windRose(page.items), [page]);
  if (!page.items.length) {
    return <Tile title="Messwerte"><EmptyState>Für diesen Zeitraum liegen noch keine 10-Minuten-Werte vor.</EmptyState></Tile>;
  }
  return (
    <div className="measure-layout">
      <Tile title={`Zeitreihen ${turbine.name}`}>
        <p className="park-note first">
          Mausrad oder Schieberegler zoomen alle Diagramme gemeinsam. Graue Rauten sind gefilterte Bins.
        </p>
        <MeasurementsChart bins={page.items} />
        {page.total > page.items.length ? <p className="park-note">Nur die ersten {fmtNumber(page.items.length)} von {fmtNumber(page.total)} Bins werden gezeigt.</p> : null}
      </Tile>
      <aside className="measure-side" aria-label="Windrose und Kennwerte">
        <Tile title="Windrose">
          {rose.counted ? (
            <>
              <WindRose shares={rose.shares} counted={rose.counted} />
              <RoseTable shares={rose.shares} />
            </>
          ) : (
            <EmptyState>Keine Windrichtung in diesem Zeitraum gemessen.</EmptyState>
          )}
        </Tile>
        <Tile title="Kennwerte">
          <StatsTable bins={page.items} />
        </Tile>
      </aside>
    </div>
  );
}

const TITLE = "Messwerte";
const LEAD = "Zeitreihen der 10-Minuten-Werte, Windrose und Kennwerte einer Turbine.";

function exportItems(turbine: Turbine | undefined, page: TelemetryPage | undefined, from: string | null) {
  const bins = page?.items ?? [];
  const to = bins.length ? bins[bins.length - 1]!.timestamp : null;
  const name = (content: string, ext: string) => exportName({ content, turbine: turbine?.name, from: from ?? bins[0]?.timestamp, to, ext });
  const none = !turbine || !bins.length;
  return [
    {
      label: "CSV (10-Min-Bins)",
      hint: "Gewählter Zeitraum, Excel-tauglich (Semikolon, Dezimalkomma)",
      disabled: none,
      run: () => download(name("messwerte", "csv"), toCsv(bins, TELEMETRY_COLUMNS), MIME.csv),
    },
    {
      label: "JSON (10-Min-Bins inkl. Statusflags)",
      hint: "Alle Felder der API, mit Statusflag und Filtergrund",
      disabled: none,
      run: () =>
        download(
          name("messwerte", "json"),
          JSON.stringify(
            { turbine: { id: turbine?.id, name: turbine?.name }, from, exported_at: new Date().toISOString(), total: page?.total, bins },
            null,
            2,
          ),
          MIME.json,
        ),
    },
    { label: "Windrose als PNG", hint: "Bild in doppelter Auflösung", disabled: none, run: () => saveChart("wind-rose", "png", name("windrose", "png")) },
    { label: "Windrose als SVG", hint: "Vektorgrafik für Berichte", disabled: none, run: () => saveChart("wind-rose", "svg", name("windrose", "svg")) },
  ];
}

export function MeasurementsView() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const { data, error, isLoading, mutate } = useTurbines();
  const turbine = data?.items.find((t) => t.id === params.get("turbine")) ?? data?.items[0];
  const range = RANGES.find((r) => r.value === params.get("range")) ?? RANGES[0]!;
  const from = turbine ? periodStart(turbine, range.days) : null;
  const telemetry = useTelemetry(turbine?.id ?? null, from, null);

  const setParam = useCallback(
    (key: string, val: string) => {
      const next = new URLSearchParams(params);
      next.set(key, val);
      router.replace(`${pathname}?${next.toString()}`, { scroll: false });
    },
    [params, pathname, router],
  );

  const header = (
    <PageHeader
      title={TITLE}
      lead={LEAD}
      actions={<ExportMenu items={exportItems(turbine, telemetry.data, from)} />}
    >
      {data && turbine ? (
        <>
          <BarSelect label="Turbine" value={turbine.id} onChange={(v) => setParam("turbine", v)} options={data.items.map((t) => ({ value: t.id, label: t.name }))} />
          <BarSelect label="Zeitraum" value={range.value} onChange={(v) => setParam("range", v)} options={RANGES} />
        </>
      ) : null}
    </PageHeader>
  );

  let body;
  if (error) body = <Tile title="Messwerte"><ErrorState message={error.message} onRetry={() => void mutate()} /></Tile>;
  else if (isLoading || !data) body = <Tile title="Messwerte"><Skeleton height={600} /></Tile>;
  else if (!turbine) body = <Tile title="Messwerte"><EmptyState>Noch keine Turbinen vorhanden.</EmptyState></Tile>;
  else if (telemetry.error) body = <Tile title="Messwerte"><ErrorState message={telemetry.error.message} onRetry={() => void telemetry.mutate()} /></Tile>;
  else if (telemetry.isLoading || !telemetry.data) body = <Tile title="Messwerte"><Skeleton height={600} /></Tile>;
  else body = <Measurements turbine={turbine} page={telemetry.data} />;

  return (
    <>
      {header}
      {body}
    </>
  );
}
