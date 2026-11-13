"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo } from "react";

import { AvailabilityBars, DailyEnergyLines, DeviationHeatmap, EnergyBars } from "@/components/charts/ParkCharts";
import { ExportMenu } from "@/components/ExportMenu";
import { BarSelect, EmptyState, ErrorState, Kpi, PageHeader, Skeleton, Tile } from "@/components/ui";
import type { ParkDaily } from "@/lib/api";
import { download, exportName, MIME, sheetRows, toCsv, toXlsx } from "@/lib/export";
import { DAILY_COLUMNS, TOTALS_COLUMNS, type DailyRow } from "@/lib/export-columns";
import { fmtNumber, fmtPct } from "@/lib/format";
import { useParkDaily } from "@/lib/hooks";
import { parkDays, parkTotals, turbineTotals, type TurbineTotals } from "@/lib/measurements";

const RANGES = [
  { value: "3", label: "Letzte 3 Tage", days: 3 },
  { value: "8", label: "Letzte 8 Tage", days: 8 },
  { value: "14", label: "Letzte 14 Tage", days: 14 },
  { value: "31", label: "Letzte 31 Tage", days: 31 },
];

/** Start of the UTC day `days - 1` days ago: whole days and a stable key between polls. */
export function rangeStart(days: number, now: number = Date.now()): string {
  const today = new Date(now);
  today.setUTCHours(0, 0, 0, 0);
  return new Date(today.getTime() - (days - 1) * 86_400_000).toISOString();
}

const mwh = (kwh: number) => `${fmtNumber(kwh / 1000, 1)}`;

function TotalsTable({ totals }: { totals: TurbineTotals[] }) {
  return (
    <div className="table-wrap" tabIndex={0} role="region" aria-label="Park-Tabelle, horizontal scrollbar">
      <table>
        <caption className="sr-only">Energie, Verluste und Verfügbarkeit je Turbine im gewählten Zeitraum</caption>
        <thead>
          <tr>
            <th scope="col">Turbine</th>
            <th scope="col">Energie [MWh]</th>
            <th scope="col">Erwartet [MWh]</th>
            <th scope="col">Ist gültig [MWh]</th>
            <th scope="col">Verlust [MWh]</th>
            <th scope="col">Verlust</th>
            <th scope="col">Verfügbarkeit</th>
          </tr>
        </thead>
        <tbody>
          {totals.map((t) => (
            <tr key={t.id}>
              <th scope="row">{t.name}</th>
              <td>{mwh(t.energyKwh)}</td>
              <td>{mwh(t.expectedKwh)}</td>
              <td>{mwh(t.actualValidKwh)}</td>
              <td>{mwh(t.lostKwh)}</td>
              <td>{fmtPct(t.lossPct)}</td>
              <td>{fmtPct(t.availabilityPct)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function HeatmapTable({ park, days }: { park: ParkDaily; days: string[] }) {
  return (
    <details className="section-gap">
      <summary>Abweichungen als Tabelle</summary>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Abweichungs-Tabelle, horizontal scrollbar">
        <table>
          <caption className="sr-only">Mittlere Abweichung von der Kennlinie je Turbine und UTC-Tag</caption>
          <thead>
            <tr>
              <th scope="col">Turbine</th>
              {days.map((day) => <th key={day} scope="col">{day}</th>)}
            </tr>
          </thead>
          <tbody>
            {park.turbines.map((turbine) => {
              const byDay = new Map(turbine.days.map((d) => [d.day, d.mean_deviation_pct]));
              return (
                <tr key={turbine.turbine_id}>
                  <th scope="row">{turbine.name}</th>
                  {days.map((day) => <td key={day}>{fmtPct(byDay.get(day))}</td>)}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </details>
  );
}

function Park({ park }: { park: ParkDaily }) {
  const totals = useMemo(() => turbineTotals(park), [park]);
  const sum = useMemo(() => parkTotals(totals), [totals]);
  const days = useMemo(() => parkDays(park), [park]);

  if (!days.length) {
    return <Tile title="Park-Vergleich"><EmptyState>Für diesen Zeitraum liegen noch keine 10-Minuten-Werte vor.</EmptyState></Tile>;
  }
  return (
    <div className="grid">
      <Tile title="Energie" className="span-3"><Kpi value={mwh(sum.energyKwh)} unit="MWh" label="erzeugt im Zeitraum" /></Tile>
      <Tile title="Erwartet" className="span-3"><Kpi value={mwh(sum.expectedKwh)} unit="MWh" label="laut Kennlinie (gültige Bins)" /></Tile>
      <Tile title="Verlust" className="span-3"><Kpi value={mwh(sum.lostKwh)} unit="MWh" label={`${fmtPct(sum.lossPct)} der erwarteten Energie`} /></Tile>
      <Tile title="Verfügbarkeit" className="span-3"><Kpi value={sum.availabilityPct === null ? "–" : fmtNumber(sum.availabilityPct, 1)} unit={sum.availabilityPct === null ? undefined : "%"} label="Anteil der Bins im Betrieb" /></Tile>
      <Tile title="Ist- und Soll-Energie je Turbine" className="span-8"><EnergyBars totals={totals} /></Tile>
      <Tile title="Verfügbarkeit je Turbine" className="span-4"><AvailabilityBars totals={totals} /></Tile>
      <Tile title="Mittlere Abweichung je Tag" className="span-12 xl-6">
        <p className="park-note first">Rot = Unterleistung (Ist unter der Kennlinie), Blau = über der Kennlinie. Nur gültige Bins.</p>
        <DeviationHeatmap park={park} days={days} />
        <HeatmapTable park={park} days={days} />
      </Tile>
      <Tile title="Tägliche Energie" className="span-12 xl-6">
        <DailyEnergyLines park={park} days={days} />
        <p className="park-note">Der laufende Tag und der erste Tag einer neuen Turbine sind unvollständig.</p>
      </Tile>
      <Tile title="Turbinen im Vergleich" className="span-12"><TotalsTable totals={totals} /></Tile>
    </div>
  );
}

export function ParkView() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const range = RANGES.find((r) => r.value === params.get("range")) ?? RANGES[1]!;
  const from = rangeStart(range.days);
  const { data, error, isLoading, mutate } = useParkDaily(from);

  const setRange = useCallback(
    (value: string) => {
      const next = new URLSearchParams(params);
      next.set("range", value);
      router.replace(`${pathname}?${next.toString()}`, { scroll: false });
    },
    [params, pathname, router],
  );

  const totals = data ? turbineTotals(data) : [];
  const daily: DailyRow[] = data
    ? data.turbines.flatMap((t) => t.days.map((d) => ({ ...d, turbine: t.name })))
    : [];
  const name = (ext: string) => exportName({ content: "park-vergleich", from: data?.start ?? from, to: data?.end, ext });
  const none = !totals.length;
  const exports = [
    {
      label: "Excel (.xlsx)",
      hint: "Blätter „Turbinen“ (Vergleichstabelle) und „Tageswerte“",
      disabled: none,
      run: () =>
        download(
          name("xlsx"),
          toXlsx([
            { name: "Turbinen", rows: sheetRows(totals, TOTALS_COLUMNS) },
            { name: "Tageswerte", rows: sheetRows(daily, DAILY_COLUMNS) },
          ]),
          MIME.xlsx,
        ),
    },
    {
      label: "CSV (Vergleichstabelle)",
      hint: "Eine Zeile je Turbine, Excel-tauglich",
      disabled: none,
      run: () => download(name("csv"), toCsv(totals, TOTALS_COLUMNS), MIME.csv),
    },
  ];

  let body;
  if (error) body = <Tile title="Park-Vergleich"><ErrorState message={error.message} onRetry={() => void mutate()} /></Tile>;
  else if (isLoading || !data) body = <Tile title="Park-Vergleich"><Skeleton height={420} /></Tile>;
  else if (!data.turbines.length) body = <Tile title="Park-Vergleich"><EmptyState>Noch keine Turbinen vorhanden.</EmptyState></Tile>;
  else body = <Park park={data} />;

  return (
    <>
      <PageHeader
        title="Park-Vergleich"
        lead="Alle Turbinen nebeneinander: Energie, Verfügbarkeit und Abweichung je Tag."
        actions={<ExportMenu items={exports} />}
      >
        <BarSelect label="Zeitraum (UTC-Tage)" value={range.value} onChange={setRange} options={RANGES} />
      </PageHeader>
      {body}
    </>
  );
}
