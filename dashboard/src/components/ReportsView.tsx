"use client";

import { FileArchive, Printer } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { EventTable, PaperHead, SignOff } from "@/components/Paper";
import { usePrint } from "@/components/Print";
import { EmptyState, ErrorState, PageHeader, Skeleton, Tile } from "@/components/ui";
import {
  apiGet,
  query,
  withDiagnoses,
  type EventPage,
  type LossCause,
  type ParkDaily,
  type PowerCurve,
  type TimeCategory,
  type Turbine,
  type TurbineInsights,
} from "@/lib/api";
import { useConfig } from "@/lib/config";
import { download, exportName, MIME, toCsv, toZip, type Column } from "@/lib/export";
import { DAILY_COLUMNS, EVENT_COLUMNS, round, TOTALS_COLUMNS, type DailyRow, type EventRow } from "@/lib/export-columns";
import { fmtNumber, fmtPct } from "@/lib/format";
import { useTurbines } from "@/lib/hooks";
import { LOSS_CAUSE, TIME_CATEGORY } from "@/lib/labels";
import { parkTotals, turbineTotals, type TurbineTotals } from "@/lib/measurements";
import {
  curveBins,
  curveSvg,
  eventsInPeriod,
  mergeParkDaily,
  meanDeviation,
  PERIODS,
  periodDays,
  periodRange,
  splitRange,
  sumInsights,
  topEvents,
  type CurveBin,
  type InsightTotals,
  type Period,
  type PeriodKey,
} from "@/lib/report";

type ModuleKey = "kpi" | "iec" | "losses" | "events" | "curves";

const MODULES: { key: ModuleKey; label: string }[] = [
  { key: "kpi", label: "KPI-Zusammenfassung" },
  { key: "iec", label: "Verfügbarkeit nach IEC 61400-26" },
  { key: "losses", label: "Energieverluste & Abweichungen" },
  { key: "events", label: "Top-Diagnose-Events" },
  { key: "curves", label: "Leistungskennlinien" },
];

/** SPEC §8 page 9: the 10 events with the largest deviation, curve classes of 1 m/s. */
const TOP_EVENTS = 10;
const CURVE_CLASS_MS = 1;
const PARALLEL_REQUESTS = 3;

const CATEGORY_ORDER = Object.keys(TIME_CATEGORY) as TimeCategory[];
const LOSS_ORDER = Object.keys(LOSS_CAUSE) as LossCause[];

interface CurveSummary {
  id: string;
  name: string;
  ratedKw: number;
  bins: CurveBin[];
  truncated: boolean;
}

interface ReportData {
  period: Period;
  created: string;
  park: ParkDaily | null;
  totals: TurbineTotals[];
  insights: InsightTotals[];
  eventsTotal: number;
  events: EventRow[];
  curves: CurveSummary[];
}

/** Runs the tasks with at most `limit` in flight; reports progress after each one. */
async function pool<T>(tasks: (() => Promise<T>)[], limit: number, onDone: () => void, signal: AbortSignal): Promise<T[]> {
  const results: T[] = new Array<T>(tasks.length);
  let next = 0;
  async function worker() {
    while (next < tasks.length) {
      if (signal.aborted) throw new DOMException("aborted", "AbortError");
      const index = next++;
      results[index] = await tasks[index]!();
      onDone();
    }
  }
  await Promise.all(Array.from({ length: Math.min(limit, tasks.length) }, worker));
  return results;
}

async function loadReport(
  period: Period,
  turbines: Turbine[],
  chunkDays: number,
  timeoutMs: number,
  onProgress: (done: number, total: number) => void,
  signal: AbortSignal,
): Promise<ReportData> {
  const parts = splitRange(period, chunkDays);
  const ids = new Set(turbines.map((t) => t.id));
  const range = (p: Period) => query({ from: p.from, to: p.to });

  const parkTasks = parts.map((p) => () => apiGet<ParkDaily>(`/park/daily${range(p)}`, timeoutMs));
  const insightTasks = turbines.flatMap((t) => parts.map((p) => () => apiGet<TurbineInsights>(`/turbines/${t.id}/insights${range(p)}`, timeoutMs)));
  const curveTasks = turbines.flatMap((t) => parts.map((p) => () => apiGet<PowerCurve>(`/turbines/${t.id}/power-curve${range(p)}`, timeoutMs)));
  const total = parkTasks.length + insightTasks.length + curveTasks.length + 1;
  let done = 0;
  const tick = () => onProgress(++done, total);
  onProgress(0, total);

  const parkParts = await pool(parkTasks, PARALLEL_REQUESTS, tick, signal);
  const eventPage = await apiGet<EventPage>(`/events${query({ limit: 500 })}`, timeoutMs);
  tick();
  const insightParts = await pool(insightTasks, PARALLEL_REQUESTS, tick, signal);
  const curveParts = await pool(curveTasks, PARALLEL_REQUESTS, tick, signal);

  const merged = mergeParkDaily(parkParts);
  const park = merged ? { ...merged, turbines: merged.turbines.filter((t) => ids.has(t.turbine_id)) } : null;
  const inPeriod = eventsInPeriod(eventPage.items.filter((e) => ids.has(e.turbine_id)), period, Date.now());
  const events = await withDiagnoses(topEvents(inPeriod, TOP_EVENTS), timeoutMs);

  const per = parts.length;
  return {
    period,
    created: new Date().toISOString(),
    park,
    totals: park ? turbineTotals(park) : [],
    insights: turbines.flatMap((_, i) => sumInsights(insightParts.slice(i * per, (i + 1) * per)) ?? []),
    eventsTotal: inPeriod.length,
    events,
    curves: turbines.map((t, i) => {
      const chunks = curveParts.slice(i * per, (i + 1) * per);
      return {
        id: t.id,
        name: t.name,
        ratedKw: t.rated_power_kw,
        bins: curveBins(chunks.flatMap((c) => c.points), CURVE_CLASS_MS),
        truncated: chunks.some((c) => c.truncated),
      };
    }),
  };
}

const dayText = (iso: string) => new Date(iso).toLocaleDateString("de-DE", { timeZone: "UTC" });
const periodText = (p: Period) => `${dayText(p.from)} – ${dayText(new Date(Date.parse(p.to) - 1).toISOString())}`;
const mwh = (kwh: number) => fmtNumber(kwh / 1000, 1);

// --- the A4 document --------------------------------------------------------

function ReportDocument({ data, modules, thresholdPct }: { data: ReportData; modules: Set<ModuleKey>; thresholdPct: number }) {
  const sum = parkTotals(data.totals);
  const deviation = new Map(data.park?.turbines.map((t) => [t.turbine_id, meanDeviation(t.days)]) ?? []);
  const names = data.totals.map((t) => t.name);
  const firstDay = data.park?.turbines.flatMap((t) => t.days.map((d) => d.day)).sort()[0];
  return (
    <article className="paper" aria-label="Berichtsvorschau">
      <PaperHead title="Betriebsbericht" created={data.created}>
        <p>
          <strong>Zeitraum:</strong> {periodText(data.period)} ({fmtNumber(periodDays(data.period))} UTC-Tage)
          <br />
          <strong>Turbinen:</strong> {names.join(", ") || "–"}
        </p>
        {firstDay && firstDay > data.period.from.slice(0, 10) ? (
          <p className="paper-note">Daten liegen erst ab {dayText(`${firstDay}T00:00:00Z`)} vor.</p>
        ) : null}
      </PaperHead>

      {modules.has("kpi") ? (
        <section>
          <h2>KPI-Zusammenfassung</h2>
          <div className="paper-kpis">
            <div className="paper-kpi"><strong>{mwh(sum.energyKwh)} MWh</strong><span>Erzeugte Energie</span></div>
            <div className="paper-kpi"><strong>{mwh(sum.expectedKwh)} MWh</strong><span>Erwartet laut Kennlinie (gültige Bins)</span></div>
            <div className="paper-kpi"><strong>{mwh(sum.lostKwh)} MWh</strong><span>Verlust, {fmtPct(sum.lossPct)} der erwarteten Energie</span></div>
            <div className="paper-kpi"><strong>{fmtPct(sum.availabilityPct)}</strong><span>Betriebsbereitschaft (Bins in Betrieb)</span></div>
          </div>
          <table style={{ marginTop: 10 }}>
            <thead>
              <tr>
                <th scope="col">Turbine</th>
                <th scope="col" className="num">Energie [MWh]</th>
                <th scope="col" className="num">Erwartet [MWh]</th>
                <th scope="col" className="num">Verlust [MWh]</th>
                <th scope="col" className="num">Verlust</th>
                <th scope="col" className="num">Mittl. Abweichung</th>
                <th scope="col" className="num">Anteil in Betrieb</th>
              </tr>
            </thead>
            <tbody>
              {data.totals.map((t) => (
                <tr key={t.id}>
                  <th scope="row">{t.name}</th>
                  <td className="num">{mwh(t.energyKwh)}</td>
                  <td className="num">{mwh(t.expectedKwh)}</td>
                  <td className="num">{mwh(t.lostKwh)}</td>
                  <td className="num">{fmtPct(t.lossPct)}</td>
                  <td className="num">{fmtPct(deviation.get(t.id))}</td>
                  <td className="num">{fmtPct(t.availabilityPct)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ) : null}

      {modules.has("iec") ? (
        <section>
          <h2>Zeitanteile und Verfügbarkeit nach IEC 61400-26</h2>
          <p className="paper-note">
            Kategorien nach IEC 61400-26-1, soweit die SCADA-Daten sie unterscheiden; zeitbasierte Verfügbarkeit. Angaben in Stunden.
          </p>
          <table>
            <thead>
              <tr>
                <th scope="col">Kategorie</th>
                {data.insights.map((i) => <th key={i.turbineId} scope="col" className="num">{i.name}</th>)}
              </tr>
            </thead>
            <tbody>
              {CATEGORY_ORDER.map((category) => (
                <tr key={category}>
                  <th scope="row">{TIME_CATEGORY[category]}</th>
                  {data.insights.map((i) => <td key={i.turbineId} className="num">{fmtNumber(i.categories.get(category) ?? 0, 1)}</td>)}
                </tr>
              ))}
              <tr>
                <th scope="row">Verfügbarkeit (zeitbasiert)</th>
                {data.insights.map((i) => <td key={i.turbineId} className="num"><strong>{fmtPct(i.availabilityPct)}</strong></td>)}
              </tr>
            </tbody>
          </table>
        </section>
      ) : null}

      {modules.has("losses") ? (
        <section>
          <h2>Energieverluste und Abweichungen</h2>
          <p className="paper-note">
            Verlust gegenüber der Soll-Kennlinie je Ursache in MWh. Unterleistung = bewertete Bins mehr als {fmtNumber(thresholdPct)} % unter Soll.
          </p>
          <table>
            <thead>
              <tr>
                <th scope="col">Ursache</th>
                {data.insights.map((i) => <th key={i.turbineId} scope="col" className="num">{i.name}</th>)}
                <th scope="col" className="num">Summe</th>
              </tr>
            </thead>
            <tbody>
              {LOSS_ORDER.map((cause) => {
                const values = data.insights.map((i) => i.losses.get(cause) ?? 0);
                return (
                  <tr key={cause}>
                    <th scope="row">{LOSS_CAUSE[cause]}</th>
                    {values.map((v, k) => <td key={data.insights[k]!.turbineId} className="num">{fmtNumber(v / 1000, 2)}</td>)}
                    <td className="num"><strong>{fmtNumber(values.reduce((a, b) => a + b, 0) / 1000, 2)}</strong></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </section>
      ) : null}

      {modules.has("events") ? (
        <section>
          <h2>Diagnose-Events</h2>
          {data.events.length ? (
            <>
              <p className="paper-note">
                {fmtNumber(data.eventsTotal)} Events im Zeitraum
                {data.eventsTotal > data.events.length ? `, die ${data.events.length} mit der größten Abweichung` : ""}.
              </p>
              <EventTable events={data.events} />
            </>
          ) : (
            <p>Keine Unterleistungs-Events im Zeitraum.</p>
          )}
        </section>
      ) : null}

      {modules.has("curves") ? <CurveSection curves={data.curves} /> : null}

      <SignOff />
    </article>
  );
}

function CurveSection({ curves }: { curves: CurveSummary[] }) {
  const winds = [...new Set(curves.flatMap((c) => c.bins.map((b) => b.wind)))].sort((a, b) => a - b);
  return (
    <section>
      <h2>Leistungskennlinien</h2>
      <p className="paper-note">
        Bin-Methode über die bewerteten 10-Min-Bins, Windklassen von {fmtNumber(CURVE_CLASS_MS)} m/s. Linie: Soll, Punkte: gemessenes Mittel.
        {curves.some((c) => c.truncated) ? " Bei langen Zeiträumen liefert die API je Abschnitt nur die neuesten Bins." : ""}
      </p>
      <div className="paper-curves">
        {curves.map((c) => (
          <figure key={c.id} className="paper-curve" style={{ margin: 0 }}>
            <figcaption><strong>{c.name}</strong> <span className="paper-note">{fmtNumber(c.bins.reduce((n, b) => n + b.count, 0))} Bins</span></figcaption>
            <div dangerouslySetInnerHTML={{ __html: curveSvg(c.bins, c.ratedKw, 320, 150, `Kennlinie ${c.name}`) }} />
          </figure>
        ))}
      </div>
      <h3>Abweichung vom Soll je Windklasse [%]</h3>
      <table>
        <thead>
          <tr>
            <th scope="col">Wind [m/s]</th>
            {curves.map((c) => <th key={c.id} scope="col" className="num">{c.name}</th>)}
          </tr>
        </thead>
        <tbody>
          {winds.map((wind) => (
            <tr key={wind}>
              <th scope="row">{fmtNumber(wind)}–{fmtNumber(wind + CURVE_CLASS_MS)}</th>
              {curves.map((c) => {
                const bin = c.bins.find((b) => b.wind === wind);
                return <td key={c.id} className="num">{bin?.deviationPct === null || bin?.deviationPct === undefined ? "–" : fmtNumber(bin.deviationPct, 1)}</td>;
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

// --- ZIP package --------------------------------------------------------------

/** All same-origin CSS of the page, so the HTML file looks like the preview. */
function pageCss(): string {
  const rules: string[] = [];
  for (const sheet of [...document.styleSheets]) {
    try {
      for (const rule of [...sheet.cssRules]) rules.push(rule.cssText);
    } catch {
      // cross-origin sheet (map tiles): not needed for the report
    }
  }
  return rules.join("\n");
}

function zipFiles(data: ReportData, html: string): Record<string, string | Uint8Array> {
  const flat = <T, R>(rows: T[], map: (row: T) => R[]) => rows.flatMap(map);
  const categories = flat(data.insights, (i) => CATEGORY_ORDER.map((c) => ({ turbine: i.name, category: TIME_CATEGORY[c], hours: i.categories.get(c) ?? 0 })));
  const losses = flat(data.insights, (i) => LOSS_ORDER.map((c) => ({ turbine: i.name, cause: LOSS_CAUSE[c], kwh: i.losses.get(c) ?? 0 })));
  const curves = flat(data.curves, (c) => c.bins.map((b) => ({ turbine: c.name, ...b })));
  const daily: DailyRow[] = data.park ? data.park.turbines.flatMap((t) => t.days.map((d) => ({ ...d, turbine: t.name }))) : [];
  const categoryCols: Column<(typeof categories)[number]>[] = [
    { header: "Turbine", value: (r) => r.turbine },
    { header: "Kategorie (IEC 61400-26)", value: (r) => r.category },
    { header: "Stunden", value: (r) => round(r.hours, 2) },
  ];
  const lossCols: Column<(typeof losses)[number]>[] = [
    { header: "Turbine", value: (r) => r.turbine },
    { header: "Ursache", value: (r) => r.cause },
    { header: "Verlust [kWh]", value: (r) => round(r.kwh, 1) },
  ];
  const curveCols: Column<(typeof curves)[number]>[] = [
    { header: "Turbine", value: (r) => r.turbine },
    { header: "Wind ab [m/s]", value: (r) => r.wind },
    { header: "Wind bis [m/s]", value: (r) => r.wind + CURVE_CLASS_MS },
    { header: "Bins", value: (r) => r.count },
    { header: "Ist-Mittel [kW]", value: (r) => round(r.actualKw, 1) },
    { header: "Soll-Mittel [kW]", value: (r) => round(r.expectedKw, 1) },
    { header: "Abweichung [%]", value: (r) => (r.deviationPct === null ? null : round(r.deviationPct, 2)) },
  ];
  return {
    "bericht.html": html,
    "kpi_turbinen.csv": toCsv(data.totals, TOTALS_COLUMNS),
    "tageswerte.csv": toCsv(daily, DAILY_COLUMNS),
    "zeitanteile_iec61400-26.csv": toCsv(categories, categoryCols),
    "verluste.csv": toCsv(losses, lossCols),
    "events.csv": toCsv(data.events, EVENT_COLUMNS),
    "kennlinien.csv": toCsv(curves, curveCols),
  };
}

// --- page ---------------------------------------------------------------------

const ALL_MODULES = MODULES.map((m) => m.key).join(",");

export function ReportsView() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const config = useConfig();
  const turbines = useTurbines();
  const { print, portal } = usePrint();
  const preview = useRef<HTMLDivElement>(null);

  const periodKey = (PERIODS.find((p) => p.key === params.get("period"))?.key ?? "7d") as PeriodKey;
  const customFrom = params.get("from") ?? "";
  const customTo = params.get("to") ?? "";
  const modules = useMemo(
    () => new Set((params.get("modules") ?? ALL_MODULES).split(",").filter(Boolean) as ModuleKey[]),
    [params],
  );
  const selectedParam = params.get("turbines");
  const all = turbines.data?.items ?? [];
  const chosen = selectedParam === null ? all : all.filter((t) => selectedParam.split(",").includes(t.id));

  const setParams = useCallback(
    (changes: Record<string, string | null>) => {
      const next = new URLSearchParams(params);
      for (const [key, value] of Object.entries(changes)) {
        if (value === null) next.delete(key);
        else next.set(key, value);
      }
      router.replace(`${pathname}?${next.toString()}`, { scroll: false });
    },
    [params, pathname, router],
  );

  // the day changes at most once per session; a stable "now" keeps the request key stable
  const [now] = useState(() => Date.now());
  const period = periodRange(periodKey, now, { from: customFrom, to: customTo });
  const turbineKey = chosen.map((t) => t.id).join(",");
  const requestKey = period && chosen.length ? `${period.from}|${period.to}|${turbineKey}` : null;

  const [state, setState] = useState<{ key: string | null; data: ReportData | null; error: string | null; done: number; total: number }>({
    key: null,
    data: null,
    error: null,
    done: 0,
    total: 0,
  });
  const [attempt, setAttempt] = useState(0);
  const chosenRef = useRef(chosen);
  useEffect(() => {
    chosenRef.current = chosen;
  });

  useEffect(() => {
    if (!requestKey || !period) return;
    const controller = new AbortController();
    // state of an older request key counts as "loading" for this one, so no reset is needed
    const progress = (done: number, total: number) =>
      setState((s) => ({ key: requestKey, data: s.key === requestKey ? s.data : null, error: null, done, total }));
    loadReport(period, chosenRef.current, config.reportChunkDays, config.reportTimeoutMs, progress, controller.signal)
      .then((data) => setState((s) => ({ ...s, key: requestKey, data, error: null })))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setState({ key: requestKey, data: null, error: error instanceof Error ? error.message : "Unbekannter Fehler.", done: 0, total: 0 });
      });
    return () => controller.abort();
    // period is derived from requestKey
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [requestKey, attempt, config.reportChunkDays, config.reportTimeoutMs]);

  const data = state.key === requestKey ? state.data : null;
  const fileName = (ext: string) => exportName({ content: "betriebsbericht", from: period?.from, to: period ? new Date(Date.parse(period.to) - 1).toISOString() : null, ext });
  const document_ = data ? <ReportDocument data={data} modules={modules} thresholdPct={config.deviationThresholdPct} /> : null;

  function savePdf() {
    if (document_) print(document_);
  }

  function saveZip() {
    if (!data || !preview.current) return;
    const html =
      `<!doctype html><html lang="de" data-theme="light"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">` +
      `<title>WindMon Betriebsbericht ${periodText(data.period)}</title><style>${pageCss()}\nbody{background:#f4f6f9;padding:24px 0}@media print{body{background:#fff;padding:0}.paper{box-shadow:none;width:auto;min-height:0;padding:0}}</style></head>` +
      `<body>${preview.current.innerHTML}</body></html>`;
    download(fileName("zip"), toZip(zipFiles(data, html)), MIME.zip);
  }

  const toggle = (set: Set<string>, key: string) => {
    const next = new Set(set);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    return next;
  };

  let previewBody;
  if (turbines.error) previewBody = <ErrorState message={turbines.error.message} onRetry={() => void turbines.mutate()} />;
  else if (!turbines.data) previewBody = <Skeleton height={600} />;
  else if (!period) previewBody = <EmptyState>Bitte einen gültigen Zeitraum wählen (Beginn vor Ende).</EmptyState>;
  else if (!chosen.length) previewBody = <EmptyState>Bitte mindestens eine Turbine wählen.</EmptyState>;
  else if (state.error && state.key === requestKey) previewBody = <ErrorState message={state.error} onRetry={() => setAttempt((n) => n + 1)} />;
  else if (!data) previewBody = (
    <div role="status" className="state">
      <Skeleton height={8} label="Bericht wird erstellt" />
      <span>Daten werden abgefragt … {state.key === requestKey && state.total ? `${fmtNumber(state.done)} von ${fmtNumber(state.total)}` : ""}</span>
    </div>
  );
  else previewBody = <div className="preview-frame"><div ref={preview}>{document_}</div></div>;

  return (
    <>
      <PageHeader
        title="Berichte & Export"
        lead="Betriebsbericht für einen Zeitraum zusammenstellen, als PDF drucken oder als Paket mit CSV-Dateien herunterladen."
      />
      <div className="report-layout">
        <Tile title="Bericht konfigurieren" className="report-config">
          <fieldset className="config-group">
            <legend>Zeitraum</legend>
            <ul className="check-list">
              {PERIODS.map((p) => (
                <li key={p.key}>
                  <label>
                    <input type="radio" name="period" checked={periodKey === p.key} onChange={() => setParams({ period: p.key })} />
                    {p.label}
                  </label>
                </li>
              ))}
            </ul>
            {periodKey === "custom" ? (
              <div className="date-row">
                <label className="field">
                  Von (UTC-Tag)
                  <input type="date" value={customFrom} onChange={(e) => setParams({ from: e.target.value || null })} />
                </label>
                <label className="field">
                  Bis (einschließlich)
                  <input type="date" value={customTo} onChange={(e) => setParams({ to: e.target.value || null })} />
                </label>
              </div>
            ) : null}
            {period ? <p className="report-status">{periodText(period)} · {fmtNumber(periodDays(period))} Tage</p> : null}
          </fieldset>

          <fieldset className="config-group">
            <legend>Turbinen</legend>
            <ul className="check-list">
              <li>
                <label>
                  <input type="checkbox" checked={selectedParam === null} onChange={() => setParams({ turbines: selectedParam === null ? "" : null })} />
                  Alle Turbinen
                </label>
              </li>
              {all.map((t) => (
                <li key={t.id}>
                  <label>
                    <input
                      type="checkbox"
                      checked={chosen.some((c) => c.id === t.id)}
                      onChange={() => setParams({ turbines: [...toggle(new Set(chosen.map((c) => c.id)), t.id)].join(",") })}
                    />
                    {t.name}
                  </label>
                </li>
              ))}
            </ul>
          </fieldset>

          <fieldset className="config-group">
            <legend>Inhalt</legend>
            <ul className="check-list">
              {MODULES.map((m) => (
                <li key={m.key}>
                  <label>
                    <input type="checkbox" checked={modules.has(m.key)} onChange={() => setParams({ modules: [...toggle(modules, m.key)].join(",") })} />
                    {m.label}
                  </label>
                </li>
              ))}
            </ul>
          </fieldset>

          <div className="report-actions">
            <button type="button" className="btn btn-primary" disabled={!data} onClick={savePdf}>
              <Printer size={16} aria-hidden="true" /> Als PDF speichern
            </button>
            <button type="button" className="btn" disabled={!data} onClick={saveZip}>
              <FileArchive size={16} aria-hidden="true" /> Komplettpaket als ZIP
            </button>
            <p className="report-status">
              PDF über den Druckdialog des Browsers („Als PDF speichern“). Das ZIP enthält den Bericht als druckfertige HTML-Datei und die Daten als CSV.
            </p>
          </div>
        </Tile>
        <section aria-label="Vorschau" aria-busy={!data}>
          {previewBody}
        </section>
      </div>
      {portal}
    </>
  );
}
