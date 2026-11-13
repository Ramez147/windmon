import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { SWRConfig } from "swr";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { CockpitView } from "@/components/CockpitView";
import { EventDetailView } from "@/components/EventDetailView";
import { EventsView } from "@/components/EventsView";
import { OverviewView } from "@/components/OverviewView";
import { MeasurementsView } from "@/components/MeasurementsView";
import { ParkView, rangeStart } from "@/components/ParkView";
import { binStats, PowerCurveView } from "@/components/PowerCurveView";
import { pipelineStages, PipelineView } from "@/components/PipelineView";
import { ReportsView } from "@/components/ReportsView";

import {
  EVENT_DETAIL,
  EVENT_ID,
  EVENTS,
  INSIGHTS,
  NO_EVENTS,
  PARK_DAILY,
  PIPELINE,
  PIPELINE_NO_BROKER,
  POWER_CURVE,
  TELEMETRY,
  TELEMETRY_EXTRAS,
  TURBINES,
} from "../fixtures";

const searchParams = { current: new URLSearchParams() };

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
  useRouter: () => ({ replace: vi.fn() }),
  useSearchParams: () => searchParams.current,
}));

// Leaflet needs real layout and network tiles; the map itself is covered by the browser tests.
vi.mock("@/components/ParkMap", () => ({
  ParkMap: ({ turbines }: { turbines: { name: string }[] }) => (
    <div data-testid="park-map">{turbines.length} Turbinen</div>
  ),
}));

type Routes = Record<string, unknown>;

/** Serves JSON by path prefix (longest first); null = backend down. */
function serve(routes: Routes | null) {
  const paths = routes ? Object.keys(routes).sort((a, b) => b.length - a.length) : [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    if (!routes) throw new TypeError("connection refused");
    const url = String(input);
    const match = paths.find((path) => url.startsWith(`/api/v1${path}`));
    if (!match) return new Response("", { status: 404 });
    return new Response(JSON.stringify(routes[match]));
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function show(view: ReactNode) {
  return render(
    <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0, errorRetryCount: 0 }}>{view}</SWRConfig>,
  );
}

const FULL: Routes = {
  "/turbines": TURBINES,
  [`/events/${EVENT_ID}`]: EVENT_DETAIL,
  "/events": EVENTS,
  "/pipeline/status": PIPELINE,
};

beforeEach(() => {
  searchParams.current = new URLSearchParams();
});

describe("every view reports a failing API with a retry button", () => {
  const views: [string, ReactNode][] = [
    ["overview", <OverviewView key="o" />],
    ["power curve", <PowerCurveView key="p" />],
    ["events", <EventsView key="e" />],
    ["event detail", <EventDetailView key="d" id={EVENT_ID} />],
    ["pipeline", <PipelineView key="l" />],
    ["measurements", <MeasurementsView key="m" />],
    ["park", <ParkView key="k" />],
    ["cockpit", <CockpitView key="c" />],
  ];

  it.each(views)("%s", async (_name, view) => {
    serve(null);
    show(view);

    expect(await screen.findByText(/Daten derzeit nicht verfügbar/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Erneut versuchen" })).toBeEnabled();
  });

  it("retry recovers without reloading", async () => {
    serve(null);
    show(<PipelineView />);
    const retry = await screen.findByRole("button", { name: "Erneut versuchen" });

    serve({ "/pipeline/status": PIPELINE });
    await userEvent.click(retry);

    expect(await screen.findByText("5.565")).toBeInTheDocument();
    expect(screen.queryByText(/Daten derzeit nicht verfügbar/)).not.toBeInTheDocument();
  });
});

describe("overview", () => {
  it("shows a skeleton while loading", () => {
    vi.stubGlobal("fetch", vi.fn(() => new Promise(() => undefined)));
    show(<OverviewView />);

    expect(screen.getAllByRole("status", { name: "Daten werden geladen" }).length).toBeGreaterThan(0);
  });

  it("shows turbines, status as text and alerts with their cause", async () => {
    serve(FULL);
    show(<OverviewView />);

    expect(await screen.findByRole("link", { name: /^T1: Normal \(kein offenes Event\)/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^T2: Kritisch \(deutliche Unterleistung/ })).toHaveAttribute(
      "href",
      `/uebersicht?turbine=${TURBINES.items[1]?.id}`,
    );
    expect(await screen.findByText("Fehlausrichtung der Gondel (Yaw-Error)")).toBeInTheDocument();
    // one word per state everywhere: attention list and turbine table
    expect(screen.getAllByText("Kritisch").length).toBeGreaterThan(1);
    // colour only for deviations: "Normal" is plain text, not a coloured badge (M13b)
    expect(screen.getAllByText("Normal")[0]!.closest(".badge")).toBeNull();
    expect(screen.getAllByText("Kritisch")[0]!.closest(".badge")).not.toBeNull();
    // the answer to the page's question comes first
    expect(screen.getByRole("heading", { name: /brauch(t|en) Aufmerksamkeit/ })).toBeInTheDocument();
    expect(screen.queryByText(/Backfill läuft/)).not.toBeInTheDocument();
  });

  it("shows the park map and lists turbines without coordinates", async () => {
    serve(FULL);
    show(<OverviewView />);

    expect(await screen.findByTestId("park-map")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^T4: .*ohne Koordinaten/ })).toBeInTheDocument();
    expect(screen.getByText(/nicht auf der Karte: T4/)).toBeInTheDocument();
  });

  it("announces a running backfill", async () => {
    serve({ ...FULL, "/turbines": { ...TURBINES, backfill_running: true } });
    show(<OverviewView />);

    expect(await screen.findByText("Backfill läuft:")).toBeInTheDocument();
  });

  it("handles an empty park", async () => {
    serve({ "/turbines": { items: [], backfill_running: false } });
    show(<OverviewView />);

    expect(await screen.findByText(/Noch keine Turbinen vorhanden\./)).toBeInTheDocument();
  });

  it("opens the turbine details from the URL", async () => {
    searchParams.current = new URLSearchParams({ turbine: TURBINES.items[1]!.id });
    serve(FULL);
    show(<OverviewView />);

    expect(await screen.findByRole("region", { name: "Details T2" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Power Curve öffnen" })).toBeInTheDocument();
  });
});

describe("power curve", () => {
  it("counts bins by filter reason", () => {
    const stats = binStats(POWER_CURVE);

    expect(stats).toMatchObject({ total: 3, valid: 1, filtered: 2 });
    expect(stats.byReason.get("storm")).toBe(1);
  });

  it("shows the selection and the bin figures", async () => {
    serve({ ...FULL, [`/turbines/${TURBINES.items[0]!.id}/power-curve`]: POWER_CURVE });
    show(<PowerCurveView />);

    expect(await screen.findByRole("img", { name: /Leistungskennlinie/ })).toBeInTheDocument();
    expect(screen.getByLabelText("Turbine")).toHaveValue(TURBINES.items[0]!.id);
    expect(screen.getByText("Sturm-Schutzabschaltung")).toBeInTheDocument();
  });

  it("explains an empty period", async () => {
    serve({ ...FULL, [`/turbines/${TURBINES.items[0]!.id}/power-curve`]: { ...POWER_CURVE, points: [] } });
    show(<PowerCurveView />);

    expect(await screen.findByText(/noch keine 10-Minuten-Werte/)).toBeInTheDocument();
  });
});

describe("events", () => {
  it("lists events with a stable link", async () => {
    serve(FULL);
    show(<EventsView />);

    expect(await screen.findByRole("link", { name: "T2" })).toHaveAttribute("href", `/events/${EVENT_ID}`);
    expect(screen.getByRole("table")).toBeInTheDocument();
  });

  it("takes the filter from the URL and sends it to the API", async () => {
    searchParams.current = new URLSearchParams({ status: "closed" });
    const fetchMock = serve({ ...FULL, "/events": NO_EVENTS });
    show(<EventsView />);

    expect(await screen.findByText("Keine Events für diese Auswahl.")).toBeInTheDocument();
    await waitFor(() =>
      expect(fetchMock.mock.calls.map(([url]) => String(url))).toContainEqual(expect.stringContaining("status=closed")),
    );
  });

  it("explains the diagnosis in plain language", async () => {
    serve({ ...FULL, [`/turbines/${EVENT_DETAIL.turbine_id}/telemetry`]: TELEMETRY });
    show(<EventDetailView id={EVENT_ID} />);

    expect(await screen.findByText(/Mittlerer Yaw-Fehler 20,0°/)).toBeInTheDocument();
    expect(screen.getByText("Was bedeutet das?")).toBeInTheDocument();
    expect(screen.getByText("Empfohlene Prüfung:")).toBeInTheDocument();
    expect(screen.getByText(/Event wurde 2× kurz unterbrochen/)).toBeInTheDocument();
    expect(screen.getByRole("meter", { name: "Konfidenz" })).toHaveAttribute("aria-valuenow", "100");
  });

  it("omits the interruption note without reopenings", async () => {
    serve({ ...FULL, [`/events/${EVENT_ID}`]: { ...EVENT_DETAIL, reopen_count: 0 }, [`/turbines/${EVENT_DETAIL.turbine_id}/telemetry`]: TELEMETRY });
    show(<EventDetailView id={EVENT_ID} />);

    await screen.findByText(/Mittlerer Yaw-Fehler/);
    expect(screen.queryByText(/kurz unterbrochen/)).not.toBeInTheDocument();
  });
});

describe("pipeline", () => {
  it("shows queue figures and reception per turbine", async () => {
    serve(FULL);
    show(<PipelineView />);

    expect(await screen.findByText("5.565")).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "T1" })).toBeInTheDocument();
    expect(screen.getByText("erreichbar")).toBeInTheDocument();
  });

  it("shows partial results without the broker", async () => {
    serve({ "/pipeline/status": PIPELINE_NO_BROKER });
    show(<PipelineView />);

    expect(await screen.findByText("RabbitMQ-Management nicht erreichbar.")).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "T1" })).toBeInTheDocument();
    expect(screen.getByText("nicht erreichbar")).toBeInTheDocument();
  });

  it("does not invent a status for stages the API does not report", () => {
    const stages = pipelineStages(PIPELINE);

    expect(stages.map((stage) => stage.name)).toEqual(["Simulator", "RabbitMQ", "Ingestion", "Aggregation", "Analyse"]);
    expect(stages[0]?.state).toBe("kein eigener Status");
    expect(stages[4]?.state).toBe("kein eigener Status");
  });
});

describe("measurements", () => {
  it("shows stats and the wind rose table for the selected turbine", async () => {
    searchParams.current = new URLSearchParams({ turbine: TURBINES.items[1]?.id ?? "" });
    const fetchMock = serve({ "/turbines": TURBINES, [`/turbines/${TURBINES.items[1]?.id}/telemetry`]: TELEMETRY_EXTRAS });
    show(<MeasurementsView />);

    expect(await screen.findByText("Zeitreihen T2")).toBeInTheDocument();
    const wind = screen.getByRole("row", { name: /Windgeschwindigkeit/ });
    expect(wind).toHaveTextContent("6,0");
    expect(wind).toHaveTextContent("10,0");
    expect(wind).toHaveTextContent("14,0");
    expect(screen.getByRole("row", { name: /^WSW/ })).toHaveTextContent("50,0 %");
    // 24 h before the newest bin by default
    expect(String(fetchMock.mock.calls.at(-1)?.[0])).toContain("from=2026-11-02T11%3A50%3A00.000Z");
  });

  it("says so when the period has no bins", async () => {
    serve({ "/turbines": TURBINES, "/turbines/": TELEMETRY });
    show(<MeasurementsView />);
    expect(await screen.findByText(/noch keine 10-Minuten-Werte/)).toBeInTheDocument();
  });
});

describe("park comparison", () => {
  it("shows park KPIs and the per-turbine table", async () => {
    serve({ "/park/daily": PARK_DAILY });
    show(<ParkView />);

    expect(await screen.findByText("57,0")).toBeInTheDocument();
    const rows = screen.getAllByRole("row", { name: /^T2/ });
    expect(rows.some((row) => row.textContent?.includes("97,2 %"))).toBe(true); // totals table
    expect(rows.some((row) => row.textContent?.includes("20,0 %"))).toBe(true); // heatmap table
    expect(screen.getAllByRole("columnheader", { name: "2026-11-03" }).length).toBe(1);
  });

  it("requests whole UTC days", () => {
    expect(rangeStart(8, Date.parse("2026-11-08T13:20:00Z"))).toBe("2026-11-01T00:00:00.000Z");
  });
});

describe("cockpit", () => {
  it("shows power, temperatures, components and IEC shares of the selected turbine", async () => {
    searchParams.current = new URLSearchParams({ turbine: TURBINES.items[0]?.id ?? "" });
    const fetchMock = serve({ "/turbines": TURBINES, [`/turbines/${TURBINES.items[0]?.id}/insights`]: INSIGHTS });
    show(<CockpitView />);

    expect(await screen.findByText("Energieverluste nach Ursache")).toBeInTheDocument();
    expect(screen.getByText("13,4 U/min")).toBeInTheDocument();
    expect(screen.getByText("71,3 °C")).toBeInTheDocument();
    expect(screen.getByText("Getriebe: Maximum 72,0 °C über der Warngrenze 70 °C.")).toBeInTheDocument();
    expect(screen.getByText("Volle Leistung")).toBeInTheDocument();
    expect(screen.getByText("75 %")).toBeInTheDocument();
    expect(screen.getByRole("row", { name: /Störung/ })).toHaveTextContent("2,40");
    expect(String(fetchMock.mock.calls.at(-1)?.[0])).toContain(`/turbines/${TURBINES.items[0]?.id}/insights?from=`);
  });

  it("says so when the turbine has no bins yet", async () => {
    serve({ "/turbines": TURBINES, "/turbines/": { ...INSIGHTS, latest: null } });
    show(<CockpitView />);
    expect(await screen.findByText(/noch keine 10-Minuten-Werte/)).toBeInTheDocument();
  });
});

describe("exports", () => {
  function captureDownloads() {
    const files: { name: string; blob: Blob }[] = [];
    let last: Blob | null = null;
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: (blob: Blob) => ((last = blob), "blob:test"), revokeObjectURL: () => undefined }));
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      if (last) files.push({ name: this.download, blob: last });
    });
    return files;
  }

  it("offers the event history as CSV with the main cause of each event", async () => {
    const files = captureDownloads();
    serve(FULL);
    show(<EventsView />);

    await screen.findByRole("link", { name: "T2" });
    await userEvent.click(screen.getByRole("button", { name: /Exportieren/ }));
    expect(screen.getByRole("menuitem", { name: /Wartungsprotokoll \(PDF\)/ })).toBeEnabled();
    await userEvent.click(screen.getByRole("menuitem", { name: /Event-Historie \(CSV\)/ }));

    await waitFor(() => expect(files).toHaveLength(1));
    expect(files[0]!.name).toBe("windmon_events.csv");
    const text = await files[0]!.blob.text();
    expect(text).toContain("Turbine;Beginn (UTC)");
    expect(text).toContain("Fehlausrichtung der Gondel (Yaw-Error)");
  });

  it("closes the menu with Escape and returns focus to the button", async () => {
    serve(FULL);
    show(<EventsView />);
    await screen.findByRole("link", { name: "T2" });
    const button = screen.getByRole("button", { name: /Exportieren/ });
    await userEvent.click(button);
    expect(screen.getByRole("menu")).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(button).toHaveFocus();
  });

  it("disables the export while there is nothing to export", async () => {
    serve({ ...FULL, "/events": NO_EVENTS });
    show(<EventsView />);
    await screen.findByText("Keine Events für diese Auswahl.");
    expect(screen.getByRole("button", { name: /Exportieren/ })).toBeDisabled();
  });
});

describe("reports", () => {
  const routes: Routes = { ...FULL, "/park/daily": PARK_DAILY };
  for (const turbine of TURBINES.items) {
    routes[`/turbines/${turbine.id}/insights`] = { ...INSIGHTS, turbine_id: turbine.id, name: turbine.name };
    routes[`/turbines/${turbine.id}/power-curve`] = POWER_CURVE;
  }

  it("builds a preview with the chosen modules and enables PDF and ZIP", async () => {
    searchParams.current = new URLSearchParams({ modules: "kpi,iec" });
    serve(routes);
    show(<ReportsView />);

    expect(await screen.findByRole("article", { name: "Berichtsvorschau" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "KPI-Zusammenfassung" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /IEC 61400-26/ })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Leistungskennlinien" })).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Prüfvermerke" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Als PDF speichern/ })).toBeEnabled();
    expect(screen.getByRole("button", { name: /Komplettpaket als ZIP/ })).toBeEnabled();
    expect(screen.getByRole("checkbox", { name: "Leistungskennlinien" })).not.toBeChecked();
  });

  it("asks for a turbine when none is selected", async () => {
    searchParams.current = new URLSearchParams({ turbines: "" });
    serve(routes);
    show(<ReportsView />);
    expect(await screen.findByText("Bitte mindestens eine Turbine wählen.")).toBeInTheDocument();
  });

  it("rejects a custom period that ends before it starts", async () => {
    searchParams.current = new URLSearchParams({ period: "custom", from: "2026-11-05", to: "2026-11-01" });
    serve(routes);
    show(<ReportsView />);
    expect(await screen.findByText(/gültigen Zeitraum/)).toBeInTheDocument();
  });
});
