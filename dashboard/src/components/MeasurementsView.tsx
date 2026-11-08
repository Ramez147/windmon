"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo } from "react";

import { MeasurementsChart } from "@/components/charts/MeasurementsChart";
import { WindRose } from "@/components/charts/WindRose";
import { EmptyState, ErrorState, Skeleton, Tile } from "@/components/ui";
import type { TelemetryBin, Turbine } from "@/lib/api";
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
    <div className="table-wrap" tabIndex={0} role="region" aria-label="Kennwerte, horizontal scrollbar">
      <table>
        <caption className="sr-only">Minimum, Mittelwert und Maximum je Messgröße im gewählten Zeitraum</caption>
        <thead>
          <tr>
            <th scope="col">Messgröße</th>
            <th scope="col">Einheit</th>
            <th scope="col">Minimum</th>
            <th scope="col">Mittelwert</th>
            <th scope="col">Maximum</th>
            <th scope="col">Bins mit Wert</th>
          </tr>
        </thead>
        <tbody>
          {stats.map(({ quantity, count, min, mean, max }) => (
            <tr key={quantity.key}>
              <th scope="row">{quantity.label}</th>
              <td>{quantity.unit}</td>
              <td>{value(min, quantity.digits)}</td>
              <td>{value(mean, quantity.digits)}</td>
              <td>{value(max, quantity.digits)}</td>
              <td>{fmtNumber(count)}</td>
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

function Measurements({ turbine, from }: { turbine: Turbine; from: string | null }) {
  const { data, error, isLoading, mutate } = useTelemetry(turbine.id, from, null);
  const rose = useMemo(() => windRose(data?.items ?? []), [data]);

  if (error) {
    return <Tile title="Messwerte"><ErrorState message={error.message} onRetry={() => void mutate()} /></Tile>;
  }
  if (isLoading || !data) {
    return <Tile title="Messwerte"><Skeleton height={600} /></Tile>;
  }
  if (!data.items.length) {
    return <Tile title="Messwerte"><EmptyState>Für diesen Zeitraum liegen noch keine 10-Minuten-Werte vor.</EmptyState></Tile>;
  }
  return (
    <div className="grid">
      <Tile title={`Zeitreihen ${turbine.name}`} className="span-12">
        <p className="park-note first">
          Mausrad oder Schieberegler zoomen alle Diagramme gemeinsam. Graue Rauten sind gefilterte Bins.
        </p>
        <MeasurementsChart bins={data.items} />
        {data.total > data.items.length ? <p className="park-note">Nur die ersten {fmtNumber(data.items.length)} von {fmtNumber(data.total)} Bins werden gezeigt.</p> : null}
      </Tile>
      <Tile title="Windrose" className="span-6">
        {rose.counted ? (
          <>
            <WindRose shares={rose.shares} counted={rose.counted} />
            <RoseTable shares={rose.shares} />
          </>
        ) : (
          <EmptyState>Keine Windrichtung in diesem Zeitraum gemessen.</EmptyState>
        )}
      </Tile>
      <Tile title="Kennwerte" className="span-6">
        <StatsTable bins={data.items} />
      </Tile>
    </div>
  );
}

export function MeasurementsView() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const { data, error, isLoading, mutate } = useTurbines();

  const setParam = useCallback(
    (key: string, val: string) => {
      const next = new URLSearchParams(params);
      next.set(key, val);
      router.replace(`${pathname}?${next.toString()}`, { scroll: false });
    },
    [params, pathname, router],
  );

  if (error) {
    return <Tile title="Messwerte"><ErrorState message={error.message} onRetry={() => void mutate()} /></Tile>;
  }
  if (isLoading || !data) {
    return <Tile title="Messwerte"><Skeleton height={600} /></Tile>;
  }
  const turbine = data.items.find((t) => t.id === params.get("turbine")) ?? data.items[0];
  if (!turbine) {
    return <Tile title="Messwerte"><EmptyState>Noch keine Turbinen vorhanden.</EmptyState></Tile>;
  }
  const range = RANGES.find((r) => r.value === params.get("range")) ?? RANGES[0]!;

  return (
    <>
      <div className="filters">
        <label className="field">
          Turbine
          <select value={turbine.id} onChange={(e) => setParam("turbine", e.target.value)}>
            {data.items.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
        </label>
        <label className="field">
          Zeitraum
          <select value={range.value} onChange={(e) => setParam("range", e.target.value)}>
            {RANGES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
          </select>
        </label>
      </div>
      <Measurements turbine={turbine} from={periodStart(turbine, range.days)} />
    </>
  );
}
