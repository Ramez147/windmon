import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { SWRConfig } from "swr";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { EventDetailView } from "@/components/EventDetailView";
import { EventsView } from "@/components/EventsView";
import { OverviewView } from "@/components/OverviewView";
import { binStats, PowerCurveView } from "@/components/PowerCurveView";
import { pipelineStages, PipelineView } from "@/components/PipelineView";

import {
  EVENT_DETAIL,
  EVENT_ID,
  EVENTS,
  NO_EVENTS,
  PIPELINE,
  PIPELINE_NO_BROKER,
  POWER_CURVE,
  TELEMETRY,
  TURBINES,
} from "../fixtures";

const searchParams = { current: new URLSearchParams() };

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
  useRouter: () => ({ replace: vi.fn() }),
  useSearchParams: () => searchParams.current,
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

    expect(await screen.findByRole("link", { name: /^T1: Normalbetrieb/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^T2: Deutliche Unterleistung/ })).toHaveAttribute(
      "href",
      `/?turbine=${TURBINES.items[1]?.id}`,
    );
    expect(await screen.findByText("Fehlausrichtung der Gondel (Yaw-Error)")).toBeInTheDocument();
    expect(screen.getByText("Deutliche Unterleistung")).toBeInTheDocument();
    expect(screen.queryByText(/Backfill läuft/)).not.toBeInTheDocument();
  });

  it("announces a running backfill", async () => {
    serve({ ...FULL, "/turbines": { ...TURBINES, backfill_running: true } });
    show(<OverviewView />);

    expect(await screen.findByText("Backfill läuft:")).toBeInTheDocument();
  });

  it("handles an empty park", async () => {
    serve({ "/turbines": { items: [], backfill_running: false } });
    show(<OverviewView />);

    expect(await screen.findByText("Noch keine Turbinen vorhanden.")).toBeInTheDocument();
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
