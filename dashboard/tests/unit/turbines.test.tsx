import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { SWRConfig } from "swr";
import { describe, expect, it, vi } from "vitest";

import { TurbinesView } from "@/components/TurbinesView";
import type { TurbineDetail } from "@/lib/api";
import {
  curveToCsv,
  EMPTY_FORM,
  parseCurve,
  parseDecimal,
  parsePosition,
  validateTurbineForm,
  type TurbineForm,
} from "@/lib/turbines";

import { T1, TURBINES } from "../fixtures";

vi.mock("next/navigation", () => ({
  usePathname: () => "/turbines",
  useRouter: () => ({ replace: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
}));

const DETAIL: TurbineDetail = {
  id: T1,
  name: "T1",
  location: "Demo-Windpark (simuliert), Standort 1",
  cut_in_speed_ms: 3,
  cut_out_speed_ms: 25,
  rated_power_kw: 2000,
  latitude: 54.05,
  longitude: 8.95,
  power_curve: [
    { wind_speed_ms: 0, power_kw: 0 },
    { wind_speed_ms: 3, power_kw: 25 },
    { wind_speed_ms: 12, power_kw: 2000 },
  ],
};

const FORM: TurbineForm = {
  name: " T9 ",
  location: "Feld 9",
  cutIn: "3,5",
  cutOut: "25",
  ratedPower: "2000",
  curve: "wind_speed_ms,power_kw\n0,0\n3,25\n12,2000",
  latitude: "",
  longitude: "",
};

describe("turbine form helpers", () => {
  it("parses German and English decimals", () => {
    expect(parseDecimal("3,5")).toBe(3.5);
    expect(parseDecimal(" 12.25 ")).toBe(12.25);
    expect(parseDecimal("")).toBeNull();
    expect(parseDecimal("12a")).toBeNull();
    expect(parseDecimal("1,2,3")).toBeNull();
  });

  it("reads comma and semicolon curves and round-trips the CSV", () => {
    expect(parseCurve("0,0\n12,2000")).toEqual({
      points: [
        { wind_speed_ms: 0, power_kw: 0 },
        { wind_speed_ms: 12, power_kw: 2000 },
      ],
    });
    expect(parseCurve("# Kommentar\n3,5;25,5\n12;2000")).toEqual({
      points: [
        { wind_speed_ms: 3.5, power_kw: 25.5 },
        { wind_speed_ms: 12, power_kw: 2000 },
      ],
    });
    expect(parseCurve(curveToCsv(DETAIL.power_curve))).toEqual({ points: DETAIL.power_curve });
  });

  it.each([
    ["0,0", "mindestens 2"],
    ["0,0\n0,10", "aufsteigend"],
    ["0,0\nx,10", "Zeile 2"],
    ["0,0\n5,-1", "negativ"],
  ])("rejects curve %j", (text, message) => {
    const result = parseCurve(text);
    expect("error" in result && result.error).toContain(message);
  });

  it("builds the request body from a valid form", () => {
    expect(validateTurbineForm(FORM)).toEqual({
      value: {
        name: "T9",
        location: "Feld 9",
        cut_in_speed_ms: 3.5,
        cut_out_speed_ms: 25,
        rated_power_kw: 2000,
        power_curve: DETAIL.power_curve,
      },
    });
  });

  it("reports German messages per field", () => {
    const result = validateTurbineForm({ ...EMPTY_FORM, cutIn: "30", cutOut: "25", ratedPower: "0" });
    expect("errors" in result && result.errors).toMatchObject({
      name: "Bitte einen Namen eingeben.",
      location: "Bitte einen Standort eingeben.",
      cutOut: "Muss größer als die Einschaltgeschwindigkeit sein.",
      ratedPower: "Bitte eine Zahl > 0 eingeben.",
      curve: "Die Kennlinie braucht mindestens 2 Stützpunkte.",
    });
  });

  it("adds coordinates only when both are given", () => {
    const result = validateTurbineForm({ ...FORM, latitude: "54,0512", longitude: "-8.97" });
    expect("value" in result && result.value).toMatchObject({ latitude: 54.0512, longitude: -8.97 });
    const none = validateTurbineForm(FORM);
    expect("value" in none && none.value).not.toHaveProperty("latitude");
  });

  it.each([
    ["54", "", "longitude", "auch die Länge"],
    ["", "8,9", "latitude", "auch die Breite"],
    ["91", "8", "latitude", "−90 bis 90"],
    ["54", "181", "longitude", "−180 bis 180"],
    ["Nord", "8", "latitude", "−90 bis 90"],
  ] as const)("rejects coordinates %j / %j", (latitude, longitude, field, message) => {
    const result = validateTurbineForm({ ...FORM, latitude, longitude });
    expect("errors" in result && result.errors[field]).toContain(message);
  });

  it("parses a map position: both, none or an error", () => {
    expect(parsePosition(" 54,0262 ", "8.8876")).toEqual({ value: { latitude: 54.0262, longitude: 8.8876 } });
    expect(parsePosition("", " ")).toEqual({ value: null });
    expect(parsePosition("54", "")).toEqual({
      errors: { longitude: "Bitte auch die Länge angeben (oder beide Felder leer lassen)." },
    });
  });

  it("requires the curve to end at rated power", () => {
    const result = validateTurbineForm({ ...FORM, ratedPower: "3000" });
    expect("errors" in result && result.errors.curve).toContain("Nennleistung (3000 kW)");
  });
});

function serve(post: (body: unknown) => Response) {
  const posted: unknown[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (init?.method === "POST" || init?.method === "PUT") {
      const body: unknown = JSON.parse(String(init.body));
      posted.push(body);
      return post(body);
    }
    if (url === `/api/v1/turbines/${T1}`) return new Response(JSON.stringify(DETAIL));
    if (url === "/api/v1/turbines") return new Response(JSON.stringify(TURBINES));
    return new Response("", { status: 404 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return { fetchMock, posted };
}

function show() {
  return render(
    <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0, errorRetryCount: 0 }}>
      <TurbinesView />
    </SWRConfig>,
  );
}

describe("turbines page", () => {
  it("lists turbines and prefills the form from the first turbine", async () => {
    serve(() => new Response("", { status: 500 }));
    show();

    const table = await screen.findByRole("table");
    expect(within(table).getAllByRole("row")).toHaveLength(TURBINES.items.length + 1);
    expect(within(table).getByText("T2")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByLabelText(/Nennleistung \(kW\)/)).toHaveValue("2000"));
    expect(screen.getByLabelText(/Soll-Kennlinie/)).toHaveValue(curveToCsv(DETAIL.power_curve));
  });

  it("shows field errors without calling the API", async () => {
    const { posted } = serve(() => new Response("", { status: 500 }));
    show();
    await waitFor(() => expect(screen.getByLabelText(/Nennleistung \(kW\)/)).toHaveValue("2000"));

    await userEvent.click(screen.getByRole("button", { name: /Turbine anlegen/ }));

    expect(screen.getByText("Bitte einen Namen eingeben.")).toBeInTheDocument();
    expect(screen.getByLabelText(/^Name/)).toHaveAttribute("aria-invalid", "true");
    expect(posted).toEqual([]);
  });

  it("creates a turbine and confirms it", async () => {
    const { posted } = serve((body) => new Response(JSON.stringify({ ...(body as object), id: "x" }), { status: 201 }));
    show();
    await waitFor(() => expect(screen.getByLabelText(/Nennleistung \(kW\)/)).toHaveValue("2000"));

    await userEvent.type(screen.getByLabelText(/^Name/), "T9");
    await userEvent.type(screen.getByLabelText(/^Standort/), "Feld 9");
    expect(screen.getByLabelText(/^Breite/)).toHaveValue("");
    await userEvent.type(screen.getByLabelText(/^Breite/), "54,0512");
    await userEvent.type(screen.getByLabelText(/^Länge/), "8,9776");
    await userEvent.click(screen.getByRole("button", { name: /Turbine anlegen/ }));

    expect(await screen.findByText(/Turbine „T9“ angelegt/)).toBeInTheDocument();
    expect(posted).toEqual([
      {
        name: "T9",
        location: "Feld 9",
        cut_in_speed_ms: 3,
        cut_out_speed_ms: 25,
        rated_power_kw: 2000,
        power_curve: DETAIL.power_curve,
        latitude: 54.0512,
        longitude: 8.9776,
      },
    ]);
    expect(screen.getByLabelText(/^Name/)).toHaveValue("");
  });

  it("sets the map position of an existing turbine", async () => {
    const { posted, fetchMock } = serve((body) => new Response(JSON.stringify({ ...DETAIL, ...(body as object) })));
    show();
    const table = await screen.findByRole("table");

    const t4 = TURBINES.items[3]!;
    expect(within(table).getAllByText("nicht auf der Karte")).toHaveLength(1);
    await userEvent.click(within(table).getByRole("button", { name: `Position setzen für ${t4.name}` }));
    const editor = screen.getByRole("form", { name: `Position von ${t4.name}` });
    await userEvent.type(within(editor).getByLabelText(/Breite/), "54,0262");
    await userEvent.click(within(editor).getByRole("button", { name: "Speichern" }));
    expect(await within(editor).findByText(/auch die Länge/)).toBeInTheDocument();
    expect(posted).toEqual([]);

    await userEvent.type(within(editor).getByLabelText(/Länge/), "8,8876");
    await userEvent.click(within(editor).getByRole("button", { name: "Speichern" }));

    await waitFor(() => expect(screen.queryByRole("form", { name: `Position von ${t4.name}` })).not.toBeInTheDocument());
    expect(posted).toEqual([{ latitude: 54.0262, longitude: 8.8876 }]);
    expect(fetchMock).toHaveBeenCalledWith(`/api/v1/turbines/${t4.id}/position`, expect.objectContaining({ method: "PUT" }));
  });

  it("shows a name conflict from the API at the name field", async () => {
    serve(() => new Response(JSON.stringify({ detail: "Eine Turbine mit dem Namen „T1“ gibt es schon." }), { status: 409 }));
    show();
    await waitFor(() => expect(screen.getByLabelText(/Nennleistung \(kW\)/)).toHaveValue("2000"));

    await userEvent.type(screen.getByLabelText(/^Name/), "T1");
    await userEvent.type(screen.getByLabelText(/^Standort/), "Feld 1");
    await userEvent.click(screen.getByRole("button", { name: /Turbine anlegen/ }));

    expect(await screen.findAllByText("Eine Turbine mit dem Namen „T1“ gibt es schon.")).toHaveLength(2);
    expect(screen.getByLabelText(/^Name/)).toHaveAttribute("aria-invalid", "true");
  });
});
