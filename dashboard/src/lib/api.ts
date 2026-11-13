// Typed access to the backend API. Browser calls are relative (same origin via
// the Nginx gateway), so there is no CORS and no API URL to configure.
// The only write call is creating a turbine (M9).
import type { components } from "./api-types";

type Schemas = components["schemas"];
export type TurbineList = Schemas["TurbineList"];
export type Turbine = Schemas["TurbineOverview"];
export type EventSummary = Schemas["EventSummary"];
export type EventDetail = Schemas["EventDetail"];
export type EventPage = Schemas["Page_EventSummary_"];
export type TelemetryPage = Schemas["Page_TelemetryBin_"];
export type PowerCurve = Schemas["PowerCurve"];
export type PowerCurvePoint = Schemas["PowerCurvePoint"];
export type PipelineStatus = Schemas["PipelineStatus"];
export type Severity = Schemas["Severity"];
export type EventStatus = Schemas["EventStatus"];
export type TrafficLight = Schemas["TrafficLight"];
export type FilterReason = Schemas["FilterReason"];
export type CurvePoint = Schemas["CurvePoint"];
export type TurbineCreate = Schemas["TurbineCreate"];
export type TurbineDetail = Schemas["TurbineDetail"];
export type TelemetryBin = Schemas["TelemetryBin"];
export type ParkDaily = Schemas["ParkDaily"];
export type TurbineInsights = Schemas["TurbineInsights"];
export type TimeCategory = Schemas["TimeCategory"];
export type LossCause = Schemas["LossCause"];
export type ComponentStatus = Schemas["ComponentStatus"];

/** A failed API call with a German message that can be shown to the user. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status?: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export async function apiGet<T>(path: string, timeoutMs: number): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      signal: AbortSignal.timeout(timeoutMs),
      headers: { accept: "application/json" },
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "TimeoutError") {
      throw new ApiError(`Das Backend hat nicht innerhalb von ${timeoutMs / 1000} s geantwortet.`);
    }
    throw new ApiError("Das Backend ist nicht erreichbar.");
  }
  if (response.status === 404) {
    throw new ApiError("Der angeforderte Eintrag wurde nicht gefunden.", 404);
  }
  if (!response.ok) {
    throw new ApiError(`Das Backend antwortet mit Fehler ${response.status}.`, response.status);
  }
  try {
    return (await response.json()) as T;
  } catch {
    // the timeout can also hit while the body is still being read
    throw new ApiError(`Das Backend hat nicht innerhalb von ${timeoutMs / 1000} s geantwortet.`);
  }
}

/** FastAPI error body → short text: a string detail as is, validation errors joined. */
function errorDetail(body: unknown): string | null {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => {
        const { loc, msg } = item as { loc?: unknown[]; msg?: string };
        const field = Array.isArray(loc) ? loc.filter((part) => part !== "body").join(".") : "";
        return msg ? (field ? `${field}: ${msg}` : msg) : null;
      })
      .filter(Boolean);
    return messages.length ? messages.join("; ") : null;
  }
  return null;
}

export type TurbinePosition = Schemas["TurbinePosition"];

export const apiPost = <T>(path: string, body: unknown, timeoutMs: number) => apiSend<T>("POST", path, body, timeoutMs);
export const apiPut = <T>(path: string, body: unknown, timeoutMs: number) => apiSend<T>("PUT", path, body, timeoutMs);

async function apiSend<T>(method: "POST" | "PUT", path: string, body: unknown, timeoutMs: number): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      signal: AbortSignal.timeout(timeoutMs),
      headers: { accept: "application/json", "content-type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "TimeoutError") {
      throw new ApiError(`Das Backend hat nicht innerhalb von ${timeoutMs / 1000} s geantwortet.`);
    }
    throw new ApiError("Das Backend ist nicht erreichbar.");
  }
  const payload: unknown = await response.json().catch(() => null);
  if (response.status === 404) {
    throw new ApiError("Der Eintrag wurde nicht gefunden.", 404);
  }
  if (response.status === 409) {
    throw new ApiError(errorDetail(payload) ?? "Der Eintrag existiert bereits.", 409);
  }
  if (response.status === 422) {
    const detail = errorDetail(payload);
    throw new ApiError(`Die API hat die Eingabe abgelehnt${detail ? `: ${detail}` : "."}`, 422);
  }
  if (!response.ok) {
    throw new ApiError(`Das Backend antwortet mit Fehler ${response.status}.`, response.status);
  }
  return payload as T;
}

/** Query string from the defined values only; empty when nothing is set. */
export function query(params: Record<string, string | number | null | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== null && value !== undefined && value !== "") search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

/** Event list plus the diagnosis of each event, a few requests at a time (exports, M13). */
export async function withDiagnoses(events: EventSummary[], timeoutMs: number): Promise<(EventSummary & { diagnoses: EventDetail["diagnoses"] })[]> {
  const result: (EventSummary & { diagnoses: EventDetail["diagnoses"] })[] = [];
  for (let i = 0; i < events.length; i += 6) {
    const batch = events.slice(i, i + 6);
    const details = await Promise.all(batch.map((e) => apiGet<EventDetail>(`/events/${e.id}`, timeoutMs)));
    details.forEach((detail, k) => result.push({ ...batch[k]!, diagnoses: detail.diagnoses }));
  }
  return result;
}
