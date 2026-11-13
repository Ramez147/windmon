"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useSearchParams } from "next/navigation";

import { EmptyState, ErrorState, LightBadge, Num, PageHeader, Skeleton, Tile, TimeStamp } from "@/components/ui";
import type { Turbine } from "@/lib/api";
import { fmtCoordinates, fmtNumber, fmtPct } from "@/lib/format";
import { useEvent, useTurbines } from "@/lib/hooks";
import { lightText } from "@/lib/labels";
import { countByLight, meanDeviation } from "@/lib/park";

// Leaflet needs the browser: load the map on the client only (M12)
const ParkMap = dynamic(() => import("@/components/ParkMap").then((m) => m.ParkMap), {
  ssr: false,
  loading: () => <Skeleton height={400} label="Karte wird geladen" />,
});

const hasPosition = (t: Turbine) => typeof t.latitude === "number" && typeof t.longitude === "number";

/** Most urgent first: Kritisch, Warnung, Offline; within a state the larger deviation first. */
const URGENCY = { red: 0, yellow: 1, grey: 2, green: 3 } as const;
const byUrgency = (a: Turbine, b: Turbine) =>
  URGENCY[a.traffic_light] - URGENCY[b.traffic_light] || (b.current_deviation_pct ?? -Infinity) - (a.current_deviation_pct ?? -Infinity);

function Deviation({ value }: { value: number | null | undefined }) {
  return value === null || value === undefined ? <span className="muted">–</span> : <Num value={fmtNumber(value, 1)} unit="%" />;
}

/** One turbine that needs attention: what, why, since when, where to go next. */
function AttentionRow({ turbine }: { turbine: Turbine }) {
  const event = turbine.open_event;
  const { data, error } = useEvent(event?.id ?? null);
  const cause = event
    ? (data?.diagnoses[0]?.root_cause ?? (error ? "Ursache derzeit nicht abrufbar" : "Diagnose wird geladen …"))
    : "Keine aktuellen Daten";
  return (
    <li className={`attention-row tone-${turbine.traffic_light}`}>
      <div className="attention-status"><LightBadge light={turbine.traffic_light} /></div>
      <div className="attention-main">
        <Link className="attention-name" href={event ? `/events/${event.id}` : `/cockpit?turbine=${turbine.id}`}>
          {turbine.name}
        </Link>
        <span className="attention-cause">{cause}</span>
      </div>
      <div className="attention-value">
        <Deviation value={turbine.current_deviation_pct} />
        <span className="attention-sub">Abweichung</span>
      </div>
      <div className="attention-since">
        {event ? (
          <>seit <TimeStamp value={event.start_time} /></>
        ) : (
          <>letzter Wert <TimeStamp value={turbine.latest_sample_at} /></>
        )}
      </div>
      <div className="attention-links">
        <Link href={`/cockpit?turbine=${turbine.id}`}>Cockpit</Link>
        <Link href={`/power-curve?turbine=${turbine.id}`}>Kennlinie</Link>
      </div>
    </li>
  );
}

/** The page's one question, answered in one sentence plus the list behind it. */
function Attention({ turbines }: { turbines: Turbine[] }) {
  const counts = countByLight(turbines);
  const needs = turbines.filter((t) => t.traffic_light !== "green").sort(byUrgency);
  const mean = meanDeviation(turbines);
  const facts = [
    counts.red ? `${counts.red} kritisch` : null,
    counts.yellow ? `${counts.yellow} Warnung` : null,
    counts.grey ? `${counts.grey} offline` : null,
    `${counts.green} normal`,
    mean === null ? null : `mittlere Abweichung ${fmtPct(mean)}`,
  ].filter(Boolean);
  const headline = needs.length
    ? `${needs.length} von ${turbines.length} ${turbines.length === 1 ? "Turbine braucht" : "Turbinen brauchen"} Aufmerksamkeit`
    : `Alle ${turbines.length} Turbinen ohne Befund`;
  return (
    <section className="attention" aria-labelledby="attention-title">
      <h2 id="attention-title" className="attention-title">{headline}</h2>
      <p className="attention-facts">{facts.join(" · ")}</p>
      {needs.length ? (
        <ol className="attention-list">
          {needs.map((turbine) => <AttentionRow key={turbine.id} turbine={turbine} />)}
        </ol>
      ) : null}
    </section>
  );
}

/** Every turbine in one quiet table; the name link opens the details (and is the map's keyboard access). */
function TurbineTable({ turbines, selectedId }: { turbines: Turbine[]; selectedId: string | null }) {
  return (
    <div className="table-compact">
      <table>
        <thead>
          <tr>
            <th scope="col">Turbine</th>
            <th scope="col">Status</th>
            <th scope="col" className="num">Abweichung</th>
          </tr>
        </thead>
        <tbody>
          {turbines.map((turbine) => (
            <tr key={turbine.id} aria-current={turbine.id === selectedId ? "true" : undefined}>
              <th scope="row">
                <Link
                  href={`/uebersicht?turbine=${turbine.id}`}
                  scroll={false}
                  aria-label={`${turbine.name}: ${lightText(turbine.traffic_light)}, Abweichung ${fmtPct(turbine.current_deviation_pct)}${hasPosition(turbine) ? "" : ", ohne Koordinaten"}. Details öffnen`}
                >
                  {turbine.name}
                </Link>
              </th>
              <td><LightBadge light={turbine.traffic_light} /></td>
              <td className="num"><Deviation value={turbine.current_deviation_pct} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function TurbineDetail({ turbine }: { turbine: Turbine }) {
  return (
    <Tile title={`Details ${turbine.name}`} menu={<Link href="/uebersicht" scroll={false}>Schließen</Link>}>
      <dl className="dl dl-columns">
        <div><dt>Status</dt><dd><LightBadge light={turbine.traffic_light} /></dd></div>
        <div><dt>Standort</dt><dd>{turbine.location}</dd></div>
        <div>
          <dt>Koordinaten</dt>
          <dd>{hasPosition(turbine) ? fmtCoordinates(turbine.latitude!, turbine.longitude!) : "–"}</dd>
        </div>
        <div><dt>Nennleistung</dt><dd><Num value={fmtNumber(turbine.rated_power_kw)} unit="kW" /></dd></div>
        <div><dt>Aktuelle Abweichung</dt><dd><Deviation value={turbine.current_deviation_pct} /></dd></div>
        <div><dt>Letzter Messwert</dt><dd><TimeStamp value={turbine.latest_sample_at} /></dd></div>
        <div><dt>Letzter 10-Min-Bin</dt><dd><TimeStamp value={turbine.latest_bin_at} /></dd></div>
        <div>
          <dt>Offenes Event</dt>
          <dd>{turbine.open_event ? <Link href={`/events/${turbine.open_event.id}`}>Event öffnen</Link> : "keines"}</dd>
        </div>
        <div><dt>Kennlinie</dt><dd><Link href={`/power-curve?turbine=${turbine.id}`}>Power Curve öffnen</Link></dd></div>
      </dl>
    </Tile>
  );
}

function Body() {
  const { data, error, isLoading, mutate } = useTurbines();
  const selected = useSearchParams().get("turbine");

  if (error) {
    return <ErrorState message={error.message} onRetry={() => void mutate()} />;
  }
  if (isLoading || !data) {
    return (
      <div className="overview-loading">
        <Skeleton height={32} />
        <Skeleton height={160} />
        <Skeleton height={400} />
      </div>
    );
  }

  const turbines = data.items;
  if (turbines.length === 0) {
    return <EmptyState>Noch keine Turbinen vorhanden. Unter „Turbinen“ lässt sich die erste anlegen.</EmptyState>;
  }
  const detail = turbines.find((turbine) => turbine.id === selected);
  const unplaced = turbines.filter((t) => !hasPosition(t));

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
      <Attention turbines={turbines} />
      <div className="grid">
        {detail ? <TurbineDetail turbine={detail} /> : null}
        <Tile title="Parkkarte" className="span-8">
          <ParkMap turbines={turbines} selectedId={selected} />
          {unplaced.length ? (
            <p className="park-note">
              Ohne Koordinaten, nicht auf der Karte: {unplaced.map((t) => t.name).join(", ")}.{" "}
              <Link href="/turbines">Position unter „Turbinen“ setzen</Link>
            </p>
          ) : null}
        </Tile>
        <Tile title="Alle Turbinen" className="span-4">
          <TurbineTable turbines={turbines} selectedId={selected} />
        </Tile>
      </div>
    </>
  );
}

export function OverviewView() {
  // the data age sits in the top bar on every page; no second copy here
  return (
    <>
      <PageHeader title="Übersicht" />
      <Body />
    </>
  );
}
