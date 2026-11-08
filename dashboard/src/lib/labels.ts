import type { EventStatus, FilterReason, Severity, TrafficLight } from "./api";

export const LIGHT: Record<TrafficLight, { label: string; short: string }> = {
  green: { label: "Normalbetrieb", short: "Normal" },
  yellow: { label: "Leichte Unterleistung", short: "Leicht" },
  red: { label: "Deutliche Unterleistung", short: "Deutlich" },
  grey: { label: "Keine aktuellen Daten", short: "Keine Daten" },
};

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
