"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo } from "react";

import { PowerCurveChart } from "@/components/charts/PowerCurveChart";
import { EmptyState, ErrorState, Kpi, Skeleton, Tile } from "@/components/ui";
import type { FilterReason, PowerCurve, Turbine } from "@/lib/api";
import { fmtNumber } from "@/lib/format";
import { usePowerCurve, useTurbines } from "@/lib/hooks";
import { FILTER_REASON } from "@/lib/labels";

const RANGES: { value: string; label: string; days: number | null }[] = [
  { value: "1", label: "Letzte 24 Stunden", days: 1 },
  { value: "3", label: "Letzte 3 Tage", days: 3 },
  { value: "8", label: "Letzte 8 Tage", days: 8 },
  { value: "all", label: "Alles", days: null },
];

export function binStats(curve: PowerCurve) {
  const byReason = new Map<FilterReason, number>();
  let valid = 0;
  for (const point of curve.points) {
    if (point.is_valid) valid += 1;
    else if (point.filter_reason) {
      byReason.set(point.filter_reason, (byReason.get(point.filter_reason) ?? 0) + 1);
    }
  }
  return { total: curve.points.length, valid, filtered: curve.points.length - valid, byReason };
}

/** Period start relative to the turbine's newest bin (event time), rounded to a stable key. */
function periodStart(turbine: Turbine | undefined, days: number | null): string | null {
  if (!days || !turbine?.latest_bin_at) return null;
  return new Date(new Date(turbine.latest_bin_at).getTime() - days * 86_400_000).toISOString();
}

function Stats({ curve }: { curve: PowerCurve }) {
  const stats = useMemo(() => binStats(curve), [curve]);
  return (
    <div className="grid">
      <Tile title="Bins" className="span-3"><Kpi value={fmtNumber(stats.total)} label="10-Minuten-Werte gesamt" /></Tile>
      <Tile title="Gültig" className="span-3"><Kpi value={fmtNumber(stats.valid)} label="fließen in die Bewertung ein" /></Tile>
      <Tile title="Gefiltert" className="span-3"><Kpi value={fmtNumber(stats.filtered)} label="werden nie bewertet" /></Tile>
      <Tile title="Filtergründe" className="span-3">
        {stats.byReason.size ? (
          <dl className="dl">
            {[...stats.byReason].map(([reason, count]) => (
              <div key={reason} className="dl-row">
                <dt>{FILTER_REASON[reason]}</dt>
                <dd>{fmtNumber(count)}</dd>
              </div>
            ))}
          </dl>
        ) : (
          <EmptyState>Keine gefilterten Bins.</EmptyState>
        )}
      </Tile>
    </div>
  );
}

function Curve({ turbine, from }: { turbine: Turbine; from: string | null }) {
  const { data, error, isLoading, mutate } = usePowerCurve(turbine.id, from);
  if (error) {
    return <Tile title="Kennlinie"><ErrorState message={error.message} onRetry={() => void mutate()} /></Tile>;
  }
  if (isLoading || !data) {
    return <Tile title="Kennlinie"><Skeleton height={420} /></Tile>;
  }
  return (
    <>
      <Tile title={`Kennlinie ${turbine.name}`}>
        {data.points.length ? null : <EmptyState>Für diesen Zeitraum liegen noch keine 10-Minuten-Werte vor.</EmptyState>}
        <PowerCurveChart curve={data} />
        {data.truncated ? <p className="park-note">Ältere Bins wurden ausgeblendet.</p> : null}
      </Tile>
      <div className="section-gap"><Stats curve={data} /></div>
    </>
  );
}

export function PowerCurveView() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const { data, error, isLoading, mutate } = useTurbines();

  const setParam = useCallback(
    (key: string, value: string) => {
      const next = new URLSearchParams(params);
      next.set(key, value);
      router.replace(`${pathname}?${next.toString()}`, { scroll: false });
    },
    [params, pathname, router],
  );

  if (error) {
    return <Tile title="Power Curve"><ErrorState message={error.message} onRetry={() => void mutate()} /></Tile>;
  }
  if (isLoading || !data) {
    return <Tile title="Power Curve"><Skeleton height={420} /></Tile>;
  }
  if (data.items.length === 0) {
    return <Tile title="Power Curve"><EmptyState>Noch keine Turbinen vorhanden.</EmptyState></Tile>;
  }

  const turbine = data.items.find((t) => t.id === params.get("turbine")) ?? data.items[0];
  const range = RANGES.find((r) => r.value === params.get("range")) ?? RANGES[2];

  return (
    <>
      <div className="filters">
        <label className="field">
          Turbine
          <select value={turbine?.id} onChange={(e) => setParam("turbine", e.target.value)}>
            {data.items.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
        </label>
        <label className="field">
          Zeitraum
          <select value={range?.value} onChange={(e) => setParam("range", e.target.value)}>
            {RANGES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
          </select>
        </label>
      </div>
      {turbine ? <Curve turbine={turbine} from={periodStart(turbine, range?.days ?? null)} /> : null}
    </>
  );
}
