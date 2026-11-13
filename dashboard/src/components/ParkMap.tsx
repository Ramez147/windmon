"use client";

// Interactive park map (SPEC §8 page 1, M12). Client only: Leaflet needs `window`, so the
// overview loads this module with next/dynamic and ssr: false.
import "leaflet/dist/leaflet.css";

import L from "leaflet";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef } from "react";
import { LayersControl, MapContainer, Marker, Popup, ScaleControl, TileLayer, useMap } from "react-leaflet";

import type { Turbine } from "@/lib/api";
import { fmtCoordinates, fmtPct } from "@/lib/format";
import { LIGHT, lightText } from "@/lib/labels";

const SATELLITE_URL =
  "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}";
const SATELLITE_ATTRIBUTION =
  "Bilder &copy; Esri, Maxar, Earthstar Geographics und die GIS User Community";
const LABELS_URL =
  "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}";
const OSM_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const OSM_ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>-Mitwirkende';
const MAX_ZOOM = 19;
const SINGLE_TURBINE_ZOOM = 15;

type Located = Turbine & { latitude: number; longitude: number };

export const hasPosition = (t: Turbine): t is Located =>
  typeof t.latitude === "number" && typeof t.longitude === "number";

function escapeHtml(text: string) {
  return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

/** Marker = coloured dot plus name and status text, so state is never colour alone. */
function markerIcon(turbine: Turbine, selected: boolean) {
  const light = turbine.traffic_light;
  return L.divIcon({
    className: "map-marker-host",
    html: `<div class="map-marker tone-${light}${selected ? " selected" : ""}"><span class="map-marker-dot"></span><span class="map-marker-text"><strong>${escapeHtml(turbine.name)}</strong> ${escapeHtml(LIGHT[light].label)}</span></div>`,
    iconSize: [0, 0],
    iconAnchor: [9, 9],
    popupAnchor: [0, -10],
  });
}

function boundsOf(turbines: Located[]) {
  return L.latLngBounds(turbines.map((t) => [t.latitude, t.longitude] as [number, number]));
}

function fit(map: L.Map, turbines: Located[]) {
  if (!turbines.length) return;
  if (turbines.length === 1) {
    const [only] = turbines;
    if (only) map.setView([only.latitude, only.longitude], SINGLE_TURBINE_ZOOM);
    return;
  }
  map.fitBounds(boundsOf(turbines), { padding: [48, 48], maxZoom: 17 });
}

/**
 * Fits the view when the map appears and again when the set of turbines changes. The page
 * layout can still shift while data loads, so the map also follows its container size and
 * refits until the user has moved or zoomed it.
 */
function FitOnChange({ turbines }: { turbines: Located[] }) {
  const map = useMap();
  const key = turbines.map((t) => `${t.id}:${t.latitude}:${t.longitude}`).join("|");
  const last = useRef<string | null>(null);
  const touched = useRef(false);
  const latest = useRef(turbines);

  useEffect(() => {
    latest.current = turbines;
    if (last.current === key) return;
    last.current = key;
    map.invalidateSize();
    fit(map, turbines);
  }, [key, map, turbines]);

  useEffect(() => {
    const container = map.getContainer();
    const markTouched = () => {
      touched.current = true;
    };
    const events = ["mousedown", "wheel", "touchstart", "keydown"] as const;
    events.forEach((name) => container.addEventListener(name, markTouched, { passive: true }));
    const observer = new ResizeObserver(() => {
      map.invalidateSize();
      if (!touched.current) fit(map, latest.current);
    });
    observer.observe(container);
    return () => {
      observer.disconnect();
      events.forEach((name) => container.removeEventListener(name, markTouched));
    };
  }, [map]);
  return null;
}

function FitButton({ turbines }: { turbines: Located[] }) {
  const map = useMap();
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (ref.current) L.DomEvent.disableClickPropagation(ref.current);
  }, []);
  return (
    <div ref={ref} className="leaflet-top leaflet-left map-fit">
      <div className="leaflet-control leaflet-bar">
        <button type="button" onClick={() => fit(map, turbines)} title="Alle Turbinen zeigen">
          Alle Turbinen
        </button>
      </div>
    </div>
  );
}

export function ParkMap({ turbines, selectedId }: { turbines: Turbine[]; selectedId: string | null }) {
  const router = useRouter();
  const located = useMemo(() => turbines.filter(hasPosition), [turbines]);
  const start = located[0];

  if (!start) {
    return <div className="park-map park-map-empty">Keine Turbine hat Koordinaten.</div>;
  }
  return (
    <MapContainer
      className="park-map"
      center={[start.latitude, start.longitude]}
      zoom={SINGLE_TURBINE_ZOOM}
      maxZoom={MAX_ZOOM}
      scrollWheelZoom
      zoomControl
      attributionControl
    >
      <LayersControl position="topright">
        <LayersControl.BaseLayer checked name="Satellit">
          <TileLayer url={SATELLITE_URL} attribution={SATELLITE_ATTRIBUTION} maxZoom={MAX_ZOOM} maxNativeZoom={18} />
        </LayersControl.BaseLayer>
        <LayersControl.BaseLayer name="Karte">
          <TileLayer url={OSM_URL} attribution={OSM_ATTRIBUTION} maxZoom={MAX_ZOOM} />
        </LayersControl.BaseLayer>
        <LayersControl.Overlay checked name="Ortsnamen">
          <TileLayer url={LABELS_URL} attribution="Beschriftung &copy; Esri" maxZoom={MAX_ZOOM} maxNativeZoom={18} />
        </LayersControl.Overlay>
      </LayersControl>
      <ScaleControl position="bottomleft" imperial={false} />
      <FitOnChange turbines={located} />
      <FitButton turbines={located} />
      {located.map((turbine) => (
        <Marker
          key={turbine.id}
          position={[turbine.latitude, turbine.longitude]}
          icon={markerIcon(turbine, turbine.id === selectedId)}
          title={`${turbine.name}: ${lightText(turbine.traffic_light)}`}
          alt={`${turbine.name}: ${lightText(turbine.traffic_light)}`}
          eventHandlers={{ click: () => router.replace(`/uebersicht?turbine=${turbine.id}`, { scroll: false }) }}
        >
          <Popup>
            <div className="map-popup">
              <strong>{turbine.name}</strong> · {LIGHT[turbine.traffic_light].label}
              <div>Abweichung {fmtPct(turbine.current_deviation_pct)}</div>
              <div className="map-popup-coords">{fmtCoordinates(turbine.latitude, turbine.longitude)}</div>
              <div className="map-popup-links">
                <Link href={`/cockpit?turbine=${turbine.id}`}>Cockpit</Link>
                <Link href={`/measurements?turbine=${turbine.id}`}>Messwerte</Link>
              </div>
            </div>
          </Popup>
        </Marker>
      ))}
    </MapContainer>
  );
}
