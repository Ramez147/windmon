"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useMemo } from "react";

import { Chart } from "@/components/charts/Chart";
import { EmptyState, ErrorState, Kpi, Skeleton, Tile, TimeStamp } from "@/components/ui";
import type { EventDetail } from "@/lib/api";
import { fmtNumber, fmtPct, fmtTime } from "@/lib/format";
import { useEvent, useTelemetry } from "@/lib/hooks";
import { EXPLANATIONS, SEVERITY, STATUS } from "@/lib/labels";
import { chartColors, useTheme } from "@/lib/theme";

function DeviationHistory({ event }: { event: EventDetail }) {
  const { theme } = useTheme();
  const { data, error, isLoading, mutate } = useTelemetry(event.turbine_id, event.start_time, event.end_time ?? null);
  const points = useMemo(
    () =>
      (data?.items ?? [])
        .filter((bin) => bin.deviation_pct !== null && bin.deviation_pct !== undefined)
        .map((bin) => [bin.timestamp, bin.deviation_pct]),
    [data],
  );
  const option = useMemo(() => {
    const colors = chartColors(theme);
    return {
      animation: false,
      grid: { left: 44, right: 12, top: 12, bottom: 28 },
      tooltip: {
        trigger: "axis",
        backgroundColor: colors.tooltip,
        borderColor: colors.grid,
        textStyle: { color: colors.strong, fontSize: 12 },
        formatter: (params: { data: [string, number] }[]) => {
          const point = params[0]?.data;
          return point ? `${fmtTime(point[0])}<br>Abweichung ${fmtPct(point[1])}` : "";
        },
      },
      xAxis: {
        type: "time",
        axisLabel: { color: colors.text, hideOverlap: true },
        splitLine: { show: false },
      },
      yAxis: {
        type: "value",
        axisLabel: { color: colors.text, formatter: "{value} %" },
        splitLine: { lineStyle: { color: colors.grid, opacity: 0.5 } },
      },
      series: [
        {
          type: "line",
          data: points,
          symbol: "none",
          lineStyle: { color: colors.accent, width: 2 },
          areaStyle: {
            color: {
              type: "linear", x: 0, y: 0, x2: 0, y2: 1,
              colorStops: [
                { offset: 0, color: `${colors.accent}55` },
                { offset: 1, color: `${colors.accent}00` },
              ],
            },
          },
        },
      ],
    };
  }, [points, theme]);

  if (error) return <ErrorState message={error.message} onRetry={() => void mutate()} />;
  if (isLoading || !data) return <Skeleton height={220} />;
  if (!points.length) return <EmptyState>Für diesen Zeitraum gibt es keine bewertbaren Bins.</EmptyState>;
  return (
    <Chart
      option={option}
      className="chart-mid"
      label={`Verlauf der Abweichung im Event-Zeitraum, ${fmtNumber(points.length)} Werte.`}
    />
  );
}

export function EventDetailView({ id }: { id: string }) {
  const { data: event, error, isLoading, mutate } = useEvent(id);

  const back = (
    <p className="back">
      <Link href="/events"><ArrowLeft size={14} aria-hidden="true" /> Zurück zur Liste</Link>
    </p>
  );
  if (error) {
    return <>{back}<Tile title="Event"><ErrorState message={error.message} onRetry={() => void mutate()} /></Tile></>;
  }
  if (isLoading || !event) {
    return <>{back}<Tile title="Event"><Skeleton height={240} /></Tile></>;
  }

  return (
    <>
      {back}
      <h2 className="event-title">
        {event.turbine_name}: Event seit <TimeStamp value={event.start_time} />
      </h2>
      <div className="grid">
        <Tile title="Status" className="span-3"><Kpi value={STATUS[event.status]} label="aktueller Zustand" /></Tile>
        <Tile title="Schwere" className="span-3"><Kpi value={SEVERITY[event.severity]} label="steigt nur, sinkt nie" /></Tile>
        <Tile title="Max. Abweichung" className="span-3"><Kpi value={fmtPct(event.deviation_pct)} label="unter der Soll-Kennlinie" /></Tile>
        <Tile title="Ende" className="span-3">
          <div className="kpi-time">{event.end_time ? <TimeStamp value={event.end_time} /> : "läuft noch"}</div>
        </Tile>

        {event.reopen_count > 0 ? (
          <div className="span-12 notice no-margin" role="note">
            Event wurde {event.reopen_count}× kurz unterbrochen: Die Abweichung lag zwischendurch unter der
            Schließschwelle und ist innerhalb von 24 Stunden wieder gestiegen.
          </div>
        ) : null}

        <Tile title="Wahrscheinliche Ursachen" className="span-12">
          <p className="park-note first">
            Die Bewertung ist regelbasiert und nachvollziehbar: Jede Ursache nennt die Messwerte und Schwellen, auf denen sie beruht.
          </p>
          {event.diagnoses.length === 0 ? (
            <EmptyState>Noch keine Diagnose vorhanden.</EmptyState>
          ) : (
            event.diagnoses.map((diagnosis, index) => {
              const help = EXPLANATIONS[diagnosis.root_cause];
              const percent = Math.round(diagnosis.confidence_score * 100);
              return (
                <article key={diagnosis.root_cause} className="cause">
                  <h3>{index + 1}. {diagnosis.root_cause}</h3>
                  <div className="conf">
                    <div className="conf-track" role="meter" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100} aria-label="Konfidenz">
                      <div className="conf-bar" style={{ width: `${percent}%` }} />
                    </div>
                    <span>Konfidenz {percent} %</span>
                  </div>
                  <p><span className="cause-label">Messwerte:</span> {diagnosis.indicator_details}</p>
                  {help ? (
                    <>
                      <p><span className="cause-label">Was bedeutet das?</span> {help.meaning}</p>
                      <p><span className="cause-label">Empfohlene Prüfung:</span> {help.action}</p>
                    </>
                  ) : null}
                </article>
              );
            })
          )}
        </Tile>

        <Tile title="Verlauf der Abweichung" className="span-12">
          <DeviationHistory event={event} />
        </Tile>
      </div>
    </>
  );
}
