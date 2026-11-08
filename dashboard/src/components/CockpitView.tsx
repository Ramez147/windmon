"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo } from "react";

import {
  AnomalyHeatmap,
  categoryColor,
  IecDonut,
  LossPareto,
  PowerGauge,
  TemperatureBars,
  TemperatureTrend,
  UnderperformanceBars,
} from "@/components/charts/CockpitCharts";
import { NacelleView } from "@/components/charts/NacelleView";
import { rangeStart } from "@/components/ParkView";
import { EmptyState, ErrorState, Skeleton, Tile, TimeStamp } from "@/components/ui";
import type { TurbineInsights } from "@/lib/api";
import { fmtNumber, fmtPct } from "@/lib/format";
import { useInsights, useTurbines } from "@/lib/hooks";
import { categoryShares, temperaturesNow } from "@/lib/insights";
import { LOSS_CAUSE, TIME_CATEGORY } from "@/lib/labels";
import { chartColors, useTheme } from "@/lib/theme";

const RANGES = [
  { value: "3", label: "Letzte 3 Tage", days: 3 },
  { value: "8", label: "Letzte 8 Tage", days: 8 },
  { value: "14", label: "Letzte 14 Tage", days: 14 },
  { value: "31", label: "Letzte 31 Tage", days: 31 },
];

const STATUS_FLAG: Record<string, string> = {
  OPERATING: "in Betrieb",
  STOPPED: "gestoppt",
  MAINTENANCE: "Wartung",
  CURTAILED: "abgeregelt",
  FAULT: "Störung",
};

const value = (v: number | null | undefined, digits: number, unit: string) =>
  v === null || v === undefined ? "–" : `${fmtNumber(v, digits)} ${unit}`;

function PowerFacts({ insights }: { insights: TurbineInsights }) {
  const latest = insights.latest;
  return (
    <dl className="dl facts">
      <dt>Wind (10 min)</dt>
      <dd>{value(latest?.wind_speed_ms, 1, "m/s")}</dd>
      <dt>Rotordrehzahl</dt>
      <dd>{value(latest?.rotor_speed_rpm, 1, "U/min")}</dd>
      <dt>Status</dt>
      <dd>{latest ? STATUS_FLAG[latest.status_flag] ?? latest.status_flag : "–"}</dd>
      <dt>Energie im Zeitraum</dt>
      <dd>{value(insights.energy_kwh / 1000, 1, "MWh")}</dd>
      <dt>Stand</dt>
      <dd><TimeStamp value={latest?.timestamp} /></dd>
    </dl>
  );
}

function TemperatureTable({ insights }: { insights: TurbineInsights }) {
  const rows = useMemo(() => temperaturesNow(insights), [insights]);
  return (
    <dl className="dl facts">
      {rows.map((t) => (
        <div key={t.key} className="dl-row">
          <dt>{t.label}</dt>
          <dd>
            {value(t.value, 1, "°C")}
            {t.limit !== null ? <span className="muted"> / Grenze {fmtNumber(t.limit)} °C</span> : null}
          </dd>
        </div>
      ))}
    </dl>
  );
}

function CategoryLegend({ insights }: { insights: TurbineInsights }) {
  const { theme } = useTheme();
  const colors = chartColors(theme);
  return (
    <ul className="legend-list">
      {categoryShares(insights).map((s) => (
        <li key={s.category}>
          <span className="swatch" style={{ background: categoryColor(colors, s.category) }} aria-hidden="true" />
          <span>{TIME_CATEGORY[s.category]}</span>
          <strong>{fmtPct(s.pct, 0)}</strong>
        </li>
      ))}
    </ul>
  );
}

function LossTable({ insights }: { insights: TurbineInsights }) {
  return (
    <details className="section-gap">
      <summary>Verluste als Tabelle</summary>
      <table>
        <caption className="sr-only">Energieverlust je Ursache</caption>
        <thead><tr><th scope="col">Ursache</th><th scope="col">Verlust [MWh]</th></tr></thead>
        <tbody>
          {insights.losses.map((l) => (
            <tr key={l.cause}><th scope="row">{LOSS_CAUSE[l.cause]}</th><td>{fmtNumber(l.kwh / 1000, 2)}</td></tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

function DailyTable({ insights }: { insights: TurbineInsights }) {
  return (
    <details className="section-gap">
      <summary>Tageswerte als Tabelle</summary>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Tageswerte, horizontal scrollbar">
        <table>
          <caption className="sr-only">Tageswerte: Energie, Unterleistung und Temperaturen (Mittel / Maximum)</caption>
          <thead>
            <tr>
              <th scope="col">Tag (UTC)</th>
              <th scope="col">Energie [MWh]</th>
              <th scope="col">Unterleistung [h]</th>
              <th scope="col">Getriebeöl [°C]</th>
              <th scope="col">Hauptlager [°C]</th>
              <th scope="col">Generator [°C]</th>
              <th scope="col">Außen [°C]</th>
            </tr>
          </thead>
          <tbody>
            {insights.daily.map((d) => (
              <tr key={d.day}>
                <th scope="row">{d.day}</th>
                <td>{fmtNumber(d.energy_kwh / 1000, 1)}</td>
                <td>{fmtNumber(d.underperformance_h, 1)}</td>
                <td>{value(d.gearbox_oil_mean_c, 1, "")} / {value(d.gearbox_oil_max_c, 1, "")}</td>
                <td>{value(d.main_bearing_mean_c, 1, "")} / {value(d.main_bearing_max_c, 1, "")}</td>
                <td>{value(d.generator_mean_c, 1, "")} / {value(d.generator_max_c, 1, "")}</td>
                <td>{value(d.ambient_mean_c, 1, "")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

function Cockpit({ insights }: { insights: TurbineInsights }) {
  if (!insights.latest) {
    return <Tile title={`Anlagen-Cockpit ${insights.name}`}><EmptyState>Für diesen Zeitraum liegen noch keine 10-Minuten-Werte vor.</EmptyState></Tile>;
  }
  const losses = insights.losses.reduce((sum, l) => sum + l.kwh, 0);
  return (
    <div className="grid">
      <Tile title="Aktuelle Leistung" className="span-4">
        <PowerGauge insights={insights} />
        <PowerFacts insights={insights} />
      </Tile>
      <Tile title="Temperaturen" className="span-4">
        <TemperatureBars insights={insights} />
        <TemperatureTable insights={insights} />
      </Tile>
      <Tile title="Komponenten" className="span-4">
        <NacelleView insights={insights} />
      </Tile>

      <Tile title="Unterleistung pro Tag" className="span-4">
        <UnderperformanceBars insights={insights} />
        <p className="park-note">Stunden mit gültigen Bins über der Schwelle von {fmtNumber(insights.limits.deviation_threshold_pct)} %.</p>
      </Tile>
      <Tile title="Energieverluste nach Ursache" className="span-4">
        {insights.losses.length ? (
          <>
            <LossPareto insights={insights} />
            <p className="park-note">Gesamt {fmtNumber(losses / 1000, 2)} MWh gegenüber der Soll-Kennlinie.</p>
            <LossTable insights={insights} />
          </>
        ) : (
          <EmptyState>Keine Energieverluste im Zeitraum.</EmptyState>
        )}
      </Tile>
      <Tile title="Zeitanteile nach IEC 61400-26" className="span-4">
        <div className="donut-row">
          <IecDonut insights={insights} />
          <CategoryLegend insights={insights} />
        </div>
      </Tile>

      <Tile title="Temperaturverläufe (Tagesmittel)" className="span-8">
        <TemperatureTrend insights={insights} />
        <DailyTable insights={insights} />
      </Tile>
      <Tile title="Unterleistungs-Heatmap" className="span-4">
        <AnomalyHeatmap insights={insights} />
        <p className="park-note">Anteil der bewertbaren Bins über der Schwelle je Stunde. Leere Felder: nicht bewertbar.</p>
      </Tile>
    </div>
  );
}

export function CockpitView() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const turbines = useTurbines();
  const range = RANGES.find((r) => r.value === params.get("range")) ?? RANGES[1]!;
  const turbine = turbines.data?.items.find((t) => t.id === params.get("turbine")) ?? turbines.data?.items[0];
  const insights = useInsights(turbine?.id ?? null, rangeStart(range.days));

  const setParam = useCallback(
    (key: string, val: string) => {
      const next = new URLSearchParams(params);
      next.set(key, val);
      router.replace(`${pathname}?${next.toString()}`, { scroll: false });
    },
    [params, pathname, router],
  );

  if (turbines.error) {
    return <Tile title="Anlagen-Cockpit"><ErrorState message={turbines.error.message} onRetry={() => void turbines.mutate()} /></Tile>;
  }
  if (turbines.isLoading || !turbines.data) {
    return <Tile title="Anlagen-Cockpit"><Skeleton height={420} /></Tile>;
  }
  if (!turbine) {
    return <Tile title="Anlagen-Cockpit"><EmptyState>Noch keine Turbinen vorhanden.</EmptyState></Tile>;
  }

  let body;
  if (insights.error) body = <Tile title="Anlagen-Cockpit"><ErrorState message={insights.error.message} onRetry={() => void insights.mutate()} /></Tile>;
  else if (insights.isLoading || !insights.data) body = <Tile title="Anlagen-Cockpit"><Skeleton height={420} /></Tile>;
  else body = <Cockpit insights={insights.data} />;

  return (
    <>
      <div className="filters">
        <label className="field">
          Turbine
          <select value={turbine.id} onChange={(e) => setParam("turbine", e.target.value)}>
            {turbines.data.items.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
        </label>
        <label className="field">
          Zeitraum (UTC-Tage)
          <select value={range.value} onChange={(e) => setParam("range", e.target.value)}>
            {RANGES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
          </select>
        </label>
        <Link className="filters-link" href={`/measurements?turbine=${turbine.id}`}>Messwerte dieser Turbine</Link>
      </div>
      {body}
    </>
  );
}
