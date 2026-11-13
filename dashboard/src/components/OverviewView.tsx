"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import type { CSSProperties } from "react";

import { DeviationGauge } from "@/components/charts/DeviationGauge";
import { EmptyState, ErrorState, Kpi, LightBadge, SeverityBadge, Skeleton, Tile, TimeStamp } from "@/components/ui";
import type { EventSummary, Turbine } from "@/lib/api";
import { fmtCoordinates, fmtNumber, fmtPct } from "@/lib/format";
import { useEvent, useTurbines } from "@/lib/hooks";
import { LIGHT, lightText, SEVERITY } from "@/lib/labels";
import { countByLight, countOpenEvents, latestSample, meanDeviation } from "@/lib/park";

// Leaflet needs the browser: load the map on the client only (M12)
const ParkMap = dynamic(() => import("@/components/ParkMap").then((m) => m.ParkMap), {
  ssr: false,
  loading: () => <Skeleton height={420} label="Karte wird geladen" />,
});

const hasPosition = (t: Turbine) => typeof t.latitude === "number" && typeof t.longitude === "number";

/** Map plus a row of turbine labels: the labels are the keyboard and screen reader access. */
function ParkPlan({ turbines, selectedId }: { turbines: Turbine[]; selectedId: string | null }) {
  const unplaced = turbines.filter((t) => !hasPosition(t));
  return (
    <>
      <ParkMap turbines={turbines} selectedId={selectedId} />
      <ul className="park-legend">
        {turbines.map((turbine) => (
          <li key={turbine.id}>
            <Link
              className={`park-turbine plate tone-${turbine.traffic_light}`}
              href={`/?turbine=${turbine.id}`}
              scroll={false}
              aria-current={turbine.id === selectedId ? "true" : undefined}
              aria-label={`${turbine.name}: ${lightText(turbine.traffic_light)}, Abweichung ${fmtPct(turbine.current_deviation_pct)}${hasPosition(turbine) ? "" : ", ohne Koordinaten"}. Details öffnen`}
            >
              <span className="plate-name">{turbine.name}</span>
              <span className="plate-status">{LIGHT[turbine.traffic_light].label}</span>
              <span className="plate-dev">{fmtPct(turbine.current_deviation_pct)}</span>
            </Link>
          </li>
        ))}
      </ul>
      {unplaced.length ? (
        <p className="park-note">
          Ohne Koordinaten, nicht auf der Karte: {unplaced.map((t) => t.name).join(", ")}.{" "}
          <Link href="/turbines">Position unter „Turbinen“ setzen</Link>
        </p>
      ) : null}
    </>
  );
}

function AlertItem({ event }: { event: EventSummary }) {
  const { data, error } = useEvent(event.id);
  const cause = data?.diagnoses[0]?.root_cause;
  const tone = event.severity === "low" ? "tone-yellow" : "tone-red";
  return (
    <li>
      <Link className={`alert ${tone}`} href={`/events/${event.id}`}>
        <div className="alert-head">
          <span>{event.turbine_name}</span>
          <SeverityBadge severity={event.severity} prefix="Schwere " />
        </div>
        <div className="alert-cause">
          {cause ?? (error ? "Ursache derzeit nicht abrufbar" : "Diagnose wird geladen …")}
        </div>
        <div className="alert-since">
          seit <TimeStamp value={event.start_time} /> · max. {fmtPct(event.deviation_pct)}
        </div>
      </Link>
    </li>
  );
}

function TurbineTile({ turbine }: { turbine: Turbine }) {
  const event = turbine.open_event;
  return (
    <Tile title={turbine.name} className="turbine-card" menu={<LightBadge light={turbine.traffic_light} />}>
      <DeviationGauge name={turbine.name} value={turbine.current_deviation_pct} />
      <div className="gauge-value">
        <Kpi
          value={turbine.current_deviation_pct === null || turbine.current_deviation_pct === undefined ? "–" : fmtNumber(turbine.current_deviation_pct, 1)}
          unit={turbine.current_deviation_pct === null || turbine.current_deviation_pct === undefined ? undefined : "%"}
          label="Aktuelle Abweichung"
        />
      </div>
      <div className="turbine-event">
        {event ? (
          <>
            <Link href={`/events/${event.id}`}>Offenes Event</Link>, Schwere {SEVERITY[event.severity]},
            seit <TimeStamp value={event.start_time} />
          </>
        ) : (
          "Kein offenes Event"
        )}
      </div>
    </Tile>
  );
}

function TurbineDetail({ turbine }: { turbine: Turbine }) {
  return (
    <Tile title={`Details ${turbine.name}`} menu={<Link href="/" scroll={false}>Schließen</Link>}>
      <dl className="dl">
        <dt>Status</dt>
        <dd><LightBadge light={turbine.traffic_light} /></dd>
        <dt>Standort</dt>
        <dd>{turbine.location}</dd>
        <dt>Koordinaten</dt>
        <dd>
          {typeof turbine.latitude === "number" && typeof turbine.longitude === "number"
            ? fmtCoordinates(turbine.latitude, turbine.longitude)
            : "–"}
        </dd>
        <dt>Nennleistung</dt>
        <dd>{fmtNumber(turbine.rated_power_kw)} kW</dd>
        <dt>Aktuelle Abweichung</dt>
        <dd>{fmtPct(turbine.current_deviation_pct)}</dd>
        <dt>Letzter Messwert</dt>
        <dd><TimeStamp value={turbine.latest_sample_at} /></dd>
        <dt>Letzter 10-Min-Bin</dt>
        <dd><TimeStamp value={turbine.latest_bin_at} /></dd>
        <dt>Offenes Event</dt>
        <dd>
          {turbine.open_event ? <Link href={`/events/${turbine.open_event.id}`}>Event öffnen</Link> : "keines"}
        </dd>
        <dt>Kennlinie</dt>
        <dd><Link href={`/power-curve?turbine=${turbine.id}`}>Power Curve öffnen</Link></dd>
      </dl>
    </Tile>
  );
}

export function OverviewView() {
  const { data, error, isLoading, mutate } = useTurbines();
  const selected = useSearchParams().get("turbine");

  if (error) {
    return (
      <Tile title="Übersicht">
        <ErrorState message={error.message} onRetry={() => void mutate()} />
      </Tile>
    );
  }
  if (isLoading || !data) {
    return (
      <div className="grid">
        {[0, 1, 2, 3].map((key) => (
          <Tile key={key} title="Lädt" className="span-3"><Skeleton height={60} /></Tile>
        ))}
        <Tile title="Parkkarte" className="span-8"><Skeleton height={420} /></Tile>
        <Tile title="Meldungen" className="span-4"><Skeleton height={320} /></Tile>
      </div>
    );
  }

  const turbines = data.items;
  if (turbines.length === 0) {
    return <Tile title="Übersicht"><EmptyState>Noch keine Turbinen vorhanden.</EmptyState></Tile>;
  }
  const counts = countByLight(turbines);
  const openEvents = turbines.flatMap((turbine) => (turbine.open_event ? [turbine.open_event] : []));
  const detail = turbines.find((turbine) => turbine.id === selected);

  return (
    <>
      {data.backfill_running ? (
        <div className="notice" role="status">
          <span>
            <strong>Backfill läuft:</strong> Historische Daten werden eingespielt. Bis der Live-Betrieb
            erreicht ist, zeigt die Ampel „Offline“.
          </span>
        </div>
      ) : null}
      <div className="grid">
        <Tile title="Turbinen nach Status" className="span-3">
          <div className="status-bar" aria-hidden="true">
            {(["green", "yellow", "red", "grey"] as const).map((light) =>
              counts[light] ? <span key={light} className={`fill-${light}`} style={{ flexGrow: counts[light] }} /> : null,
            )}
          </div>
          <ul className="status-counts">
            {(["green", "yellow", "red", "grey"] as const).map((light) => (
              <li key={light} title={LIGHT[light].detail}>
                <span className={`dot fill-${light}`} aria-hidden="true" />
                {LIGHT[light].label} <strong>{counts[light]}</strong>
              </li>
            ))}
          </ul>
        </Tile>
        <Tile title="Offene Events" className="span-3">
          <Kpi value={fmtNumber(countOpenEvents(turbines))} label={`von ${turbines.length} Turbinen`} />
        </Tile>
        <Tile title="Mittlere Abweichung" className="span-3">
          <Kpi value={meanDeviation(turbines) === null ? "–" : fmtNumber(meanDeviation(turbines)!, 1)} unit={meanDeviation(turbines) === null ? undefined : "%"} label="letzter bewertbarer Bin je Turbine" />
        </Tile>
        <Tile title="Datenstand" className="span-3">
          <div className="kpi-time"><TimeStamp value={latestSample(turbines)} /></div>
          <div className="kpi-label">letzter Messwert</div>
        </Tile>

        <Tile title="Parkkarte" className="span-8"><ParkPlan turbines={turbines} selectedId={selected} /></Tile>
        <Tile title="Meldungen" className="span-4">
          {openEvents.length ? (
            <ul className="alerts">
              {openEvents.map((event) => <AlertItem key={event.id} event={event} />)}
            </ul>
          ) : (
            <EmptyState>Keine offenen Events.</EmptyState>
          )}
        </Tile>

        {detail ? <TurbineDetail turbine={detail} /> : null}
        <div className="turbine-grid" style={{ "--count": turbines.length } as CSSProperties}>
          {turbines.map((turbine) => <TurbineTile key={turbine.id} turbine={turbine} />)}
        </div>
      </div>
    </>
  );
}
