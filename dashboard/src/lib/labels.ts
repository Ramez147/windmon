import type { ComponentStatus, EventStatus, FilterReason, LossCause, Severity, TimeCategory, TrafficLight } from "./api";

/** Traffic light (SPEC §8): one short word everywhere, the detail as tooltip and for screen readers. */
export const LIGHT: Record<TrafficLight, { label: string; detail: string }> = {
  green: { label: "Normal", detail: "kein offenes Event" },
  yellow: { label: "Warnung", detail: "leichte Unterleistung, offenes Event mit Schwere niedrig" },
  red: { label: "Kritisch", detail: "deutliche Unterleistung, offenes Event mit Schwere mittel oder hoch" },
  grey: { label: "Offline", detail: "keine aktuellen Daten" },
};

export const lightText = (light: TrafficLight) => `${LIGHT[light].label} (${LIGHT[light].detail})`;

export const SEVERITY: Record<Severity, string> = { low: "niedrig", medium: "mittel", high: "hoch" };

export const STATUS: Record<EventStatus, string> = { open: "offen", closed: "geschlossen" };

export const FILTER_REASON: Record<FilterReason, string> = {
  storm: "Sturm-Schutzabschaltung",
  low_wind: "Schwachwind",
  status: "Anlage gestoppt, in Wartung oder gedrosselt",
  fault: "Gemeldete Störung",
  insufficient_samples: "Zu wenige Messwerte",
};

/** Plain-language help for service technicians, keyed by the API's root cause text. */
export const EXPLANATIONS: Record<string, { meaning: string; action: string }> = {
  "Fehlausrichtung der Gondel (Yaw-Error)": {
    meaning: "Die Gondel steht dauerhaft schräg zum Wind. Der Rotor erntet dadurch weniger Energie.",
    action: "Windrichtungsgeber und Azimut-/Yaw-System prüfen, Ausrichtung kalibrieren.",
  },
  "Pitch-Fehlstellung": {
    meaning:
      "Die Rotorblätter sind bei Teillast stärker verstellt als nötig und nehmen weniger Kraft aus dem Wind.",
    action: "Pitch-Antriebe, Blattwinkel-Sensoren und Pitch-Regelung prüfen.",
  },
  "Generator-Überhitzung / Leistungsreduzierung": {
    meaning: "Der Generator ist zu heiß. Die Anlage reduziert ihre Leistung zum Schutz.",
    action: "Kühlung (Lüfter, Filter, Kühlmittel) und Lager prüfen.",
  },
  "Verschmutzung / Rotorblatt-Ineffizienz": {
    meaning:
      "Die Leistung sinkt langsam über Tage, ohne Auffälligkeiten bei Yaw, Pitch oder Temperatur. Das ist typisch für Schmutz, Insekten oder Erosion an den Blättern.",
    action: "Rotorblätter inspizieren und bei Bedarf reinigen bzw. die Vorderkante instand setzen.",
  },
  "Unklare Ursache – manuelle Prüfung empfohlen": {
    meaning: "Die Unterleistung ist eindeutig, aber keine der hinterlegten Regeln erklärt sie.",
    action: "Anlage vor Ort prüfen und die Messwerte oben als Ausgangspunkt nutzen.",
  },
};

/** IEC 61400-26-1 time categories (M11), in display order. */
export const TIME_CATEGORY: Record<TimeCategory, string> = {
  full_performance: "Volle Leistung",
  partial_performance: "Teilleistung (Unterleistung)",
  out_of_environmental_spec: "Außerhalb Umweltspezifikation",
  curtailment: "Abregelung",
  planned_maintenance: "Geplante Wartung",
  forced_outage: "Störung",
  other_stop: "Sonstiger Stillstand",
};

export const LOSS_CAUSE: Record<LossCause, string> = {
  forced_outage: "Störung",
  planned_maintenance: "Geplante Wartung",
  curtailment: "Abregelung",
  other_stop: "Sonstiger Stillstand",
  underperformance: "Unterleistung",
};

export const COMPONENT_STATUS: Record<ComponentStatus, string> = {
  ok: "In Ordnung",
  warning: "Warnung",
  critical: "Befund",
  unknown: "Keine Daten",
};

export const COMPONENT: Record<string, string> = {
  blades: "Rotorblätter",
  pitch: "Pitchsystem",
  yaw: "Gierantrieb",
  main_bearing: "Hauptlager",
  gearbox: "Getriebe",
  generator: "Generator",
};
