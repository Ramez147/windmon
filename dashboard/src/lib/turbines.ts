// Pure helpers for the "add turbine" form (SPEC §8 page 5, M9). The checks mirror the
// backend rules (SPEC §3) so the user gets German messages before anything is sent;
// the backend stays the authority and its 409/422 answers are shown as well.
import type { CurvePoint, TurbineCreate } from "./api";

export const CURVE_HEADER = "wind_speed_ms,power_kw";

export interface TurbineForm {
  name: string;
  location: string;
  cutIn: string;
  cutOut: string;
  ratedPower: string;
  curve: string;
  /** Optional WGS84 position in degrees (SPEC §3, M12); both or neither. */
  latitude: string;
  longitude: string;
}

export type FormField = keyof TurbineForm;
export type FormErrors = Partial<Record<FormField, string>>;

export const EMPTY_FORM: TurbineForm = {
  name: "",
  location: "",
  cutIn: "",
  cutOut: "",
  ratedPower: "",
  curve: "",
  latitude: "",
  longitude: "",
};

export type Position = { latitude: number; longitude: number };
export type PositionErrors = { latitude?: string; longitude?: string };

/**
 * Two optional text fields → WGS84 position. Both empty means "no position" (null);
 * otherwise both must be numbers in range (SPEC §3).
 */
export function parsePosition(latText: string, lonText: string): { value: Position | null } | { errors: PositionErrors } {
  const lat = latText.trim();
  const lon = lonText.trim();
  if (!lat && !lon) return { value: null };
  const latitude = parseDecimal(lat);
  const longitude = parseDecimal(lon);
  const errors: PositionErrors = {};
  if (!lat) errors.latitude = "Bitte auch die Breite angeben (oder beide Felder leer lassen).";
  else if (latitude === null || latitude < -90 || latitude > 90) errors.latitude = "Bitte eine Zahl von −90 bis 90 eingeben.";
  if (!lon) errors.longitude = "Bitte auch die Länge angeben (oder beide Felder leer lassen).";
  else if (longitude === null || longitude < -180 || longitude > 180) errors.longitude = "Bitte eine Zahl von −180 bis 180 eingeben.";
  if (errors.latitude || errors.longitude || latitude === null || longitude === null) return { errors };
  return { value: { latitude, longitude } };
}

/** Number → form text with decimal comma ("" for no value). */
export const decimalText = (value: number | null | undefined) => (value == null ? "" : String(value).replace(".", ","));

function parseCoordinates(form: TurbineForm, errors: FormErrors): Position | null {
  const result = parsePosition(form.latitude, form.longitude);
  if ("errors" in result) {
    Object.assign(errors, result.errors);
    return null;
  }
  return result.value;
}

/** German or English decimal notation; "" and garbage give null. */
export function parseDecimal(text: string): number | null {
  const trimmed = text.trim().replace(",", ".");
  if (!/^[+-]?(\d+\.?\d*|\.\d+)$/.test(trimmed)) return null;
  const value = Number(trimmed);
  return Number.isFinite(value) ? value : null;
}

export function curveToCsv(points: CurvePoint[]): string {
  return [CURVE_HEADER, ...points.map((p) => `${p.wind_speed_ms},${p.power_kw}`)].join("\n");
}

/**
 * Curve text, one point per line. "8,910" (comma separated) or "8;910" / "8,5;910,5"
 * (semicolon separated, decimal comma allowed). Header and `#` comments are optional.
 */
export function parseCurve(text: string): { points: CurvePoint[] } | { error: string } {
  const points: CurvePoint[] = [];
  const lines = text.split(/\r?\n/);
  for (const [index, raw] of lines.entries()) {
    const line = raw.trim();
    if (!line || line.startsWith("#") || line.replace(/\s/g, "") === CURVE_HEADER) continue;
    const cells = line.includes(";") || line.includes("\t") ? line.split(/[;\t]/) : line.split(",");
    const [wind, power] = cells.map((cell) => parseDecimal(cell));
    if (cells.length !== 2 || wind === null || power === null || wind === undefined || power === undefined) {
      return { error: `Zeile ${index + 1}: erwartet „Wind, Leistung“, z. B. „8,910“.` };
    }
    if (wind < 0 || power < 0) {
      return { error: `Zeile ${index + 1}: Wind und Leistung dürfen nicht negativ sein.` };
    }
    points.push({ wind_speed_ms: wind, power_kw: power });
  }
  if (points.length < 2) return { error: "Die Kennlinie braucht mindestens 2 Stützpunkte." };
  if (points.some((point, i) => i > 0 && point.wind_speed_ms <= (points[i - 1]?.wind_speed_ms ?? -Infinity))) {
    return { error: "Die Windgeschwindigkeiten müssen streng aufsteigend sein." };
  }
  return { points };
}

/** Form → request body, or German messages per field. */
export function validateTurbineForm(form: TurbineForm): { value: TurbineCreate } | { errors: FormErrors } {
  const errors: FormErrors = {};
  const name = form.name.trim();
  const location = form.location.trim();
  if (!name) errors.name = "Bitte einen Namen eingeben.";
  else if (name.length > 100) errors.name = "Höchstens 100 Zeichen.";
  if (!location) errors.location = "Bitte einen Standort eingeben.";
  else if (location.length > 200) errors.location = "Höchstens 200 Zeichen.";

  const cutIn = parseDecimal(form.cutIn);
  const cutOut = parseDecimal(form.cutOut);
  const rated = parseDecimal(form.ratedPower);
  if (cutIn === null || cutIn < 0) errors.cutIn = "Bitte eine Zahl ≥ 0 eingeben.";
  if (cutOut === null || cutOut <= 0) errors.cutOut = "Bitte eine Zahl > 0 eingeben.";
  else if (cutIn !== null && cutIn >= cutOut) errors.cutOut = "Muss größer als die Einschaltgeschwindigkeit sein.";
  if (rated === null || rated <= 0) errors.ratedPower = "Bitte eine Zahl > 0 eingeben.";

  const position = parseCoordinates(form, errors);
  const curve = parseCurve(form.curve);
  if ("error" in curve) errors.curve = curve.error;
  else if (rated !== null && rated > 0) {
    const peak = Math.max(...curve.points.map((p) => p.power_kw));
    const last = curve.points.at(-1)?.power_kw;
    if (peak !== rated || last !== rated) {
      errors.curve = `Die Kennlinie muss mit der Nennleistung (${rated} kW) enden und darf sie nicht überschreiten.`;
    }
  }

  if (Object.keys(errors).length || "error" in curve || cutIn === null || cutOut === null || rated === null) {
    return { errors };
  }
  return {
    value: {
      name,
      location,
      cut_in_speed_ms: cutIn,
      cut_out_speed_ms: cutOut,
      rated_power_kw: rated,
      power_curve: curve.points,
      ...(position ?? {}),
    },
  };
}
