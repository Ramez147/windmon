"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo } from "react";

import { isBelowTolerance, PowerCurveChart } from "@/components/charts/PowerCurveChart";
import { saveChart } from "@/components/charts/registry";
import { ExportMenu } from "@/components/ExportMenu";
import { BarSelect, EmptyState, ErrorState, Num, PageHeader, Skeleton, Tile } from "@/components/ui";
import type { FilterReason, PowerCurve, Turbine } from "@/lib/api";
import { useConfig } from "@/lib/config";
import { download, exportName, MIME, toCsv } from "@/lib/export";
import { powerCurveColumns } from "@/lib/export-columns";
import { fmtNumber, fmtPct } from "@/lib/format";
import { usePowerCurve, useTurbines } from "@/lib/hooks";
import { FILTER_REASON } from "@/lib/labels";

const RANGES: { value: string; label: string; days: number | null }[] = [
  { value: "1", label: "Letzte 24 Stunden", days: 1 },
  { value: "3", label: "Letzte 3 Tage", days: 3 },
  { value: "8", label: "Letzte 8 Tage", days: 8 },
  { value: "all", label: "Alles", days: null },
];

export function binStats(curve: PowerCurve, thresholdPct = Infinity) {
  const byReason = new Map<FilterReason, number>();
  let valid = 0;
  let below = 0;
  let deviationSum = 0;
  let assessed = 0;
  for (const point of curve.points) {
    if (point.is_valid) {
      valid += 1;
      if (isBelowTolerance(point, thresholdPct)) below += 1;
      if (point.deviation_pct !== null && point.deviation_pct !== undefined) {
        deviationSum += point.deviation_pct;
        assessed += 1;
      }
    } else if (point.filter_reason) {
      byReason.set(point.filter_reason, (byReason.get(point.filter_reason) ?? 0) + 1);
    }
  }
  return {
    total: curve.points.length,
    valid,
    filtered: curve.points.length - valid,
    below,
    meanDeviation: assessed ? deviationSum / assessed : null,
    byReason: new Map([...byReason].sort((a, b) => b[1] - a[1])),
  };
}

/** Period start relative to the turbine's newest bin (event time), rounded to a stable key. */
function periodStart(turbine: Turbine | undefined, days: number | null): string | null {
  if (!days || !turbine?.latest_bin_at) return null;
  return new Date(new Date(turbine.latest_bin_at).getTime() - days * 86_400_000).toISOString();
}

const share = (part: number, whole: number) => (whole ? (part / whole) * 100 : 0);

function Legend({ stats, band }: { stats: ReturnType<typeof binStats>; band: number }) {
  return (
    <ul className="chart-legend" aria-label="Legende">
      <li><span className="key key-line" aria-hidden="true" />Soll-Kennlinie</li>
      <li><span className="key key-dash" aria-hidden="true" />Toleranzgrenze −{fmtNumber(band)} %</li>
      <li>
        <span className="key key-dot" style={{ background: "var(--accent)" }} aria-hidden="true" />
        Im Toleranzband ({fmtNumber(stats.valid - stats.below)})
      </li>
      <li>
        <span className="key key-dot" style={{ background: "var(--red)" }} aria-hidden="true" />
        Unter Toleranz ({fmtNumber(stats.below)})
      </li>
      <li><span className="key key-ring" aria-hidden="true" />Nicht bewertet ({fmtNumber(stats.filtered)})</li>
    </ul>
  );
}

function Figures({ stats, band }: { stats: ReturnType<typeof binStats>; band: number }) {
  const max = Math.max(1, ...stats.byReason.values());
  return (
    <>
      <dl className="stat-list">
        <div className="stat">
          <dt>10-Minuten-Werte</dt>
          <dd><Num value={fmtNumber(stats.total)} unit="Bins" /></dd>
          <div className="meter" aria-hidden="true">
            <span style={{ width: `${share(stats.valid - stats.below, stats.total)}%`, background: "var(--accent)" }} />
            <span style={{ width: `${share(stats.below, stats.total)}%`, background: "var(--red)" }} />
            <span style={{ width: `${share(stats.filtered, stats.total)}%`, background: "var(--faint)" }} />
          </div>
          <span className="stat-sub">{fmtPct(share(stats.valid, stats.total), 0)} bewertet</span>
        </div>
        <div className="stat">
          <dt>Unter Toleranz</dt>
          <dd className={stats.below ? "tone-red" : undefined}>{fmtPct(share(stats.below, stats.valid))}</dd>
          <span className="stat-sub">
            {fmtNumber(stats.below)} von {fmtNumber(stats.valid)} bewerteten Werten mehr als {fmtNumber(band)} % unter Soll
          </span>
        </div>
        <div className="stat">
          <dt>Mittlere Abweichung</dt>
          <dd>{fmtPct(stats.meanDeviation)}</dd>
          <span className="stat-sub">positiv = weniger Leistung als die Soll-Kennlinie</span>
        </div>
      </dl>
      <h3 className="side-title">Nicht bewertet, weil …</h3>
      {stats.byReason.size ? (
        <ul className="reason-list">
          {[...stats.byReason].map(([reason, count]) => (
            <li key={reason}>
              <span>{FILTER_REASON[reason]}</span>
              <span className="reason-count">{fmtNumber(count)}</span>
              <span className="meter" aria-hidden="true">
                <span style={{ width: `${(count / max) * 100}%`, background: "var(--faint)" }} />
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">Alle Werte wurden bewertet.</p>
      )}
    </>
  );
}

function Curve({ turbine, curve }: { turbine: Turbine; curve: PowerCurve }) {
  const { deviationThresholdPct: band } = useConfig();
  const stats = useMemo(() => binStats(curve, band), [curve, band]);
  return (
    <div className="pc-layout">
      <Tile title={`Leistungskennlinie ${turbine.name}`}>
        <Legend stats={stats} band={band} />
        {curve.points.length ? null : <EmptyState>Für diesen Zeitraum liegen noch keine 10-Minuten-Werte vor.</EmptyState>}
        <PowerCurveChart curve={curve} />
        {curve.truncated ? <p className="park-note">Ältere Bins wurden ausgeblendet.</p> : null}
      </Tile>
      <Tile title="Auswertung">
        <Figures stats={stats} band={band} />
      </Tile>
    </div>
  );
}

export function PowerCurveView() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const { deviationThresholdPct: band } = useConfig();
  const { data, error, isLoading, mutate } = useTurbines();
  const turbine = data?.items.find((t) => t.id === params.get("turbine")) ?? data?.items[0];
  const range = RANGES.find((r) => r.value === params.get("range")) ?? RANGES[2]!;
  const from = periodStart(turbine, range.days);
  const curve = usePowerCurve(turbine?.id ?? null, from);

  const setParam = useCallback(
    (key: string, value: string) => {
      const next = new URLSearchParams(params);
      next.set(key, value);
      router.replace(`${pathname}?${next.toString()}`, { scroll: false });
    },
    [params, pathname, router],
  );

  const points = curve.data?.points ?? [];
  const name = (content: string, ext: string) =>
    exportName({ content, turbine: turbine?.name, from: from ?? points[0]?.timestamp, to: points[points.length - 1]?.timestamp, ext });
  const none = !turbine || !points.length;
  const exports = [
    {
      label: "Kennlinien-Auswertung (CSV)",
      hint: "Ist, Soll, Abweichung, Bewertung und Filtergrund je 10-Min-Bin",
      disabled: none,
      run: () =>
        download(
          name("kennlinie", "csv"),
          toCsv(points, powerCurveColumns((p) => isBelowTolerance(p, band))),
          MIME.csv,
        ),
    },
    {
      label: "Diagramm als PNG",
      hint: "Momentaufnahme der Kennlinie",
      disabled: none,
      run: () => saveChart("power-curve", "png", name("kennlinie", "png")),
    },
  ];

  let body;
  if (error) body = <Tile title="Power Curve"><ErrorState message={error.message} onRetry={() => void mutate()} /></Tile>;
  else if (isLoading || !data) body = <Tile title="Power Curve"><Skeleton height={420} /></Tile>;
  else if (!turbine) body = <Tile title="Power Curve"><EmptyState>Noch keine Turbinen vorhanden.</EmptyState></Tile>;
  else if (curve.error) body = <Tile title="Kennlinie"><ErrorState message={curve.error.message} onRetry={() => void curve.mutate()} /></Tile>;
  else if (curve.isLoading || !curve.data) body = <Tile title="Kennlinie"><Skeleton height={500} /></Tile>;
  else body = <Curve turbine={turbine} curve={curve.data} />;

  return (
    <>
      <PageHeader
        title="Power Curve"
        lead="Gemessene Leistung gegen die Soll-Kennlinie. Werte unterhalb der Toleranz zählen als Unterleistung."
        actions={<ExportMenu items={exports} />}
      >
        {data && turbine ? (
          <>
            <BarSelect label="Turbine" value={turbine.id} onChange={(v) => setParam("turbine", v)} options={data.items.map((t) => ({ value: t.id, label: t.name }))} />
            <BarSelect label="Zeitraum" value={range.value} onChange={(v) => setParam("range", v)} options={RANGES} />
          </>
        ) : null}
      </PageHeader>
      {body}
    </>
  );
}
