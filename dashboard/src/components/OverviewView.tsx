"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";

import { DeviationGauge } from "@/components/charts/DeviationGauge";
import { EmptyState, ErrorState, Kpi, LightBadge, Skeleton, Tile, TimeStamp } from "@/components/ui";
import type { EventSummary, Turbine } from "@/lib/api";
import { fmtNumber, fmtPct } from "@/lib/format";
import { useEvent, useTurbines } from "@/lib/hooks";
import { LIGHT, SEVERITY } from "@/lib/labels";
import { countByLight, countOpenEvents, latestSample, meanDeviation } from "@/lib/park";

function Windmill({ spinning }: { spinning: boolean }) {
  return (
    <svg className={`windmill ${spinning ? "spin" : ""}`} viewBox="0 0 100 140" aria-hidden="true">
      <path d="M48 40 L46 136 L54 136 L52 40 Z" fill="currentColor" opacity="0.85" />
      <g className="blades" fill="currentColor">
        <path d="M50 38 L46 34 L50 2 L54 34 Z" />
        <path d="M50 38 L46 34 L50 2 L54 34 Z" transform="rotate(120 50 38)" />
        <path d="M50 38 L46 34 L50 2 L54 34 Z" transform="rotate(240 50 38)" />
      </g>
      <circle cx="50" cy="38" r="4" fill="currentColor" />
    </svg>
  );
}

function ParkPlan({ turbines }: { turbines: Turbine[] }) {
  return (
    <>
      <div className="park">
        <svg className="park-roads" preserveAspectRatio="none" viewBox="0 0 100 100" aria-hidden="true">
          <path d="M0 78 C25 60 40 92 62 70 S88 40 100 48" fill="none" stroke="currentColor" strokeWidth="1" vectorEffect="non-scaling-stroke" />
          <path d="M18 0 C24 30 12 60 30 100" fill="none" stroke="currentColor" strokeWidth="1" vectorEffect="non-scaling-stroke" />
          <path d="M72 0 C66 34 84 60 76 100" fill="none" stroke="currentColor" strokeWidth="1" vectorEffect="non-scaling-stroke" />
        </svg>
        {turbines.map((turbine) => (
          <Link
            key={turbine.id}
            className="park-turbine"
            href={`/?turbine=${turbine.id}`}
            scroll={false}
            aria-label={`${turbine.name}: ${LIGHT[turbine.traffic_light].label}, Abweichung ${fmtPct(turbine.current_deviation_pct)}. Details öffnen`}
          >
            <Windmill spinning={turbine.traffic_light !== "grey"} />
            <div className={`plate tone-${turbine.traffic_light}`}>
              <div className="plate-name">{turbine.name}</div>
              <div className="plate-status">{LIGHT[turbine.traffic_light].short}</div>
              <div className="plate-dev">{fmtPct(turbine.current_deviation_pct)}</div>
            </div>
          </Link>
        ))}
      </div>
      <p className="park-note">Schematische Anordnung nach Standortnummer, keine Geodaten.</p>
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
          <span>Schwere: {SEVERITY[event.severity]}</span>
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
    <Tile title={turbine.name} className="span-3" menu={<LightBadge light={turbine.traffic_light} />}>
      <DeviationGauge name={turbine.name} value={turbine.current_deviation_pct} />
      <div className="gauge-value">
        <Kpi value={fmtPct(turbine.current_deviation_pct)} label="Aktuelle Abweichung" />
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
        <Tile title="Parkplan" className="span-8"><Skeleton height={320} /></Tile>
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
            erreicht ist, zeigt die Ampel „Keine aktuellen Daten“.
          </span>
        </div>
      ) : null}
      <div className="grid">
        <Tile title="Turbinen nach Status" className="span-3">
          <div className="status-counts">
            <span className="tone-green">Normal: <strong>{counts.green}</strong></span>
            <span className="tone-yellow">Leicht: <strong>{counts.yellow}</strong></span>
            <span className="tone-red">Deutlich: <strong>{counts.red}</strong></span>
            <span className="tone-grey">Keine Daten: <strong>{counts.grey}</strong></span>
          </div>
        </Tile>
        <Tile title="Offene Events" className="span-3">
          <Kpi value={fmtNumber(countOpenEvents(turbines))} label={`von ${turbines.length} Turbinen`} />
        </Tile>
        <Tile title="Mittlere Abweichung" className="span-3">
          <Kpi value={fmtPct(meanDeviation(turbines))} label="letzter bewertbarer Bin je Turbine" />
        </Tile>
        <Tile title="Datenstand" className="span-3">
          <div className="kpi-time"><TimeStamp value={latestSample(turbines)} /></div>
          <div className="kpi-label">letzter Messwert</div>
        </Tile>

        <Tile title="Parkplan" className="span-8"><ParkPlan turbines={turbines} /></Tile>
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
        {turbines.map((turbine) => <TurbineTile key={turbine.id} turbine={turbine} />)}
      </div>
    </>
  );
}
