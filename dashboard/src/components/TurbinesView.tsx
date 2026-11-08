"use client";

import { CheckCircle2, MapPin, Plus } from "lucide-react";
import { Fragment, useId, useState, type FormEvent } from "react";
import { useSWRConfig } from "swr";

import { EmptyState, ErrorState, LightBadge, Skeleton, Tile, TimeStamp } from "@/components/ui";
import { ApiError, apiPost, apiPut, type Turbine, type TurbineDetail } from "@/lib/api";
import { useConfig } from "@/lib/config";
import { fmtCoordinates, fmtNumber } from "@/lib/format";
import { useTurbineDetail, useTurbines } from "@/lib/hooks";
import {
  curveToCsv,
  decimalText,
  EMPTY_FORM,
  parsePosition,
  validateTurbineForm,
  type FormErrors,
  type FormField,
  type Position,
  type PositionErrors,
  type TurbineForm,
} from "@/lib/turbines";

function PositionEditor({ turbine, onDone }: { turbine: Turbine; onDone: () => void }) {
  const { apiTimeoutMs } = useConfig();
  const { mutate } = useSWRConfig();
  const id = useId();
  const [latitude, setLatitude] = useState(decimalText(turbine.latitude));
  const [longitude, setLongitude] = useState(decimalText(turbine.longitude));
  const [errors, setErrors] = useState<PositionErrors>({});
  const [failure, setFailure] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function save(position: Position | null) {
    setSaving(true);
    setFailure(null);
    try {
      await apiPut<TurbineDetail>(
        `/turbines/${turbine.id}/position`,
        position ?? { latitude: null, longitude: null },
        apiTimeoutMs,
      );
    } catch (error) {
      setFailure(error instanceof ApiError ? error.message : "Unbekannter Fehler beim Speichern.");
      setSaving(false);
      return;
    }
    await mutate("/turbines");
    void mutate(`/turbines/${turbine.id}`);
    onDone();
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const result = parsePosition(latitude, longitude);
    if ("errors" in result) {
      setErrors(result.errors);
      return;
    }
    void save(result.value);
  }

  const input = (name: "latitude" | "longitude", label: string, value: string, onChange: (v: string) => void) => (
    <label className="field" htmlFor={`${id}-${name}`}>
      {label}
      <input
        id={`${id}-${name}`}
        value={value}
        inputMode="decimal"
        autoComplete="off"
        placeholder={name === "latitude" ? "z. B. 54,0262" : "z. B. 8,8876"}
        aria-invalid={errors[name] ? true : undefined}
        aria-describedby={errors[name] ? `${id}-${name}-error` : undefined}
        onChange={(event) => {
          onChange(event.target.value);
          setErrors((current) => ({ ...current, [name]: undefined }));
        }}
      />
      {errors[name] ? <span id={`${id}-${name}-error`} className="field-error">{errors[name]}</span> : null}
    </label>
  );

  return (
    <form className="position-form" onSubmit={submit} noValidate aria-label={`Position von ${turbine.name}`}>
      {input("latitude", "Breite (°)", latitude, setLatitude)}
      {input("longitude", "Länge (°)", longitude, setLongitude)}
      <div className="position-actions">
        <button type="submit" className="btn btn-primary" disabled={saving}>
          {saving ? "Speichert …" : "Speichern"}
        </button>
        {turbine.latitude != null ? (
          <button type="button" className="btn btn-quiet" disabled={saving} onClick={() => void save(null)}>
            Position entfernen
          </button>
        ) : null}
        <button type="button" className="btn btn-quiet" disabled={saving} onClick={onDone}>
          Abbrechen
        </button>
      </div>
      <p className="field-hint position-hint">
        WGS84 in Dezimalgrad, Nord und Ost positiv. Koordinaten z. B. aus Google Maps (Rechtsklick auf den Ort).
      </p>
      {failure ? <p className="field-error" role="alert">{failure}</p> : null}
    </form>
  );
}

function TurbineTable({ turbines }: { turbines: Turbine[] }) {
  const [editing, setEditing] = useState<string | null>(null);
  if (!turbines.length) return <EmptyState>Noch keine Turbinen angelegt.</EmptyState>;
  return (
    <div className="table-wrap">
      <table>
        <caption className="sr-only">Alle Turbinen mit Stammdaten, Position und Status</caption>
        <thead>
          <tr>
            <th scope="col">Name</th>
            <th scope="col">Standort</th>
            <th scope="col" className="num">Nennleistung</th>
            <th scope="col">Position</th>
            <th scope="col">Status</th>
            <th scope="col">Letzter Messwert</th>
          </tr>
        </thead>
        <tbody>
          {turbines.map((turbine) => (
            <Fragment key={turbine.id}>
              <tr>
                <th scope="row">{turbine.name}</th>
                <td>{turbine.location}</td>
                <td className="num">{fmtNumber(turbine.rated_power_kw)} kW</td>
                <td>
                  <span className="position-cell">
                    {turbine.latitude != null && turbine.longitude != null ? (
                      <span>{fmtCoordinates(turbine.latitude, turbine.longitude)}</span>
                    ) : (
                      <span className="muted">nicht auf der Karte</span>
                    )}
                    <button
                      type="button"
                      className="link-btn"
                      aria-expanded={editing === turbine.id}
                      aria-label={`${turbine.latitude != null ? "Position ändern" : "Position setzen"} für ${turbine.name}`}
                      onClick={() => setEditing(editing === turbine.id ? null : turbine.id)}
                    >
                      <MapPin size={14} aria-hidden="true" />
                      {turbine.latitude != null ? "Ändern" : "Position setzen"}
                    </button>
                  </span>
                </td>
                <td><LightBadge light={turbine.traffic_light} /></td>
                <td><TimeStamp value={turbine.latest_sample_at} /></td>
              </tr>
              {editing === turbine.id ? (
                <tr className="edit-row">
                  <td colSpan={6}>
                    <PositionEditor turbine={turbine} onDone={() => setEditing(null)} />
                  </td>
                </tr>
              ) : null}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Technical values a template turbine contributes to the form. */
function fromTemplate(detail: TurbineDetail | undefined): Partial<TurbineForm> {
  if (!detail) return {};
  const num = (value: number) => String(value).replace(".", ",");
  return {
    cutIn: num(detail.cut_in_speed_ms),
    cutOut: num(detail.cut_out_speed_ms),
    ratedPower: num(detail.rated_power_kw),
    curve: curveToCsv(detail.power_curve),
  };
}

type Status = { kind: "idle" } | { kind: "saving" } | { kind: "error"; message: string } | { kind: "done"; name: string };

function AddTurbineForm({ turbines }: { turbines: Turbine[] }) {
  const { apiTimeoutMs } = useConfig();
  const { mutate } = useSWRConfig();
  const formId = useId();
  const [templateId, setTemplateId] = useState<string | null>(null);
  const [edits, setEdits] = useState<Partial<TurbineForm>>({});
  const [errors, setErrors] = useState<FormErrors>({});
  const [status, setStatus] = useState<Status>({ kind: "idle" });

  const activeTemplate = templateId ?? turbines[0]?.id ?? null;
  const template = useTurbineDetail(activeTemplate);
  const form: TurbineForm = { ...EMPTY_FORM, ...fromTemplate(template.data), ...edits };

  const set = (field: FormField) => (value: string) => {
    setEdits((current) => ({ ...current, [field]: value }));
    setErrors((current) => ({ ...current, [field]: undefined }));
  };

  async function submit(event: FormEvent) {
    event.preventDefault();
    const result = validateTurbineForm(form);
    if ("errors" in result) {
      setErrors(result.errors);
      setStatus({ kind: "idle" });
      return;
    }
    setStatus({ kind: "saving" });
    try {
      await apiPost<TurbineDetail>("/turbines", result.value, apiTimeoutMs);
    } catch (error) {
      const message = error instanceof ApiError ? error.message : "Unbekannter Fehler beim Speichern.";
      if (error instanceof ApiError && error.status === 409) setErrors({ name: message });
      setStatus({ kind: "error", message });
      return;
    }
    // keep the template: the new turbine may sort before it in the refreshed list
    setTemplateId(activeTemplate);
    setEdits({});
    setErrors({});
    setStatus({ kind: "done", name: result.value.name });
    void mutate("/turbines");
  }

  const field = (name: FormField, label: string, hint?: string, inputMode?: "decimal") => {
    const id = `${formId}-${name}`;
    const error = errors[name];
    return (
      <label className="field" htmlFor={id}>
        {label}
        <input
          id={id}
          name={name}
          value={form[name]}
          inputMode={inputMode}
          autoComplete="off"
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${id}-error` : hint ? `${id}-hint` : undefined}
          onChange={(event) => set(name)(event.target.value)}
        />
        {error ? <span id={`${id}-error`} className="field-error">{error}</span> : null}
        {!error && hint ? <span id={`${id}-hint`} className="field-hint">{hint}</span> : null}
      </label>
    );
  };

  const curveId = `${formId}-curve`;
  return (
    <form className="turbine-form" onSubmit={submit} noValidate aria-label="Turbine hinzufügen">
      <div className="form-grid">
        {field("name", "Name", "Eindeutig, z. B. „T5“")}
        {field("location", "Standort", "Freitext, z. B. „Windpark Nord, Standort 5“")}
        <label className="field" htmlFor={`${formId}-template`}>
          Vorlage für Technik und Kennlinie
          <select
            id={`${formId}-template`}
            value={activeTemplate ?? ""}
            onChange={(event) => {
              setTemplateId(event.target.value);
              setEdits(({ name, location, latitude, longitude }) => ({ name, location, latitude, longitude }));
              setErrors({});
            }}
          >
            {turbines.map((turbine) => (
              <option key={turbine.id} value={turbine.id}>{turbine.name}</option>
            ))}
          </select>
          <span className="field-hint">Übernimmt Werte und Kennlinie, danach frei änderbar</span>
        </label>
        {field("cutIn", "Einschaltwind (m/s)", undefined, "decimal")}
        {field("cutOut", "Abschaltwind (m/s)", undefined, "decimal")}
        {field("ratedPower", "Nennleistung (kW)", undefined, "decimal")}
        {field("latitude", "Breite (°, optional)", "WGS84, z. B. „54,0512“; Nord positiv", "decimal")}
        {field("longitude", "Länge (°, optional)", "WGS84, z. B. „8,9776“; Ost positiv", "decimal")}
      </div>
      <label className="field" htmlFor={curveId}>
        Soll-Kennlinie (eine Zeile je Stützpunkt: Wind in m/s, Leistung in kW)
        <textarea
          id={curveId}
          name="curve"
          rows={8}
          spellCheck={false}
          value={form.curve}
          aria-invalid={errors.curve ? true : undefined}
          aria-describedby={errors.curve ? `${curveId}-error` : `${curveId}-hint`}
          onChange={(event) => set("curve")(event.target.value)}
        />
        {errors.curve ? (
          <span id={`${curveId}-error`} className="field-error">{errors.curve}</span>
        ) : (
          <span id={`${curveId}-hint`} className="field-hint">
            Format „8,910“ oder „8,5;910,5“. Die Windwerte steigen, die letzte Zeile ist die Nennleistung.
          </span>
        )}
      </label>
      <div className="form-actions">
        <button type="submit" className="btn btn-primary" disabled={status.kind === "saving"}>
          <Plus size={15} aria-hidden="true" /> {status.kind === "saving" ? "Wird angelegt …" : "Turbine anlegen"}
        </button>
        <div role="status" aria-live="polite">
          {status.kind === "error" ? <span className="field-error">{status.message}</span> : null}
          {status.kind === "done" ? (
            <span className="form-success">
              <CheckCircle2 size={15} aria-hidden="true" /> Turbine „{status.name}“ angelegt. Der Simulator übernimmt sie
              beim nächsten Abgleich (etwa 1–2 Minuten); erste Werte erscheinen nach dem ersten 10-Min-Bin.
            </span>
          ) : null}
        </div>
      </div>
    </form>
  );
}

export function TurbinesView() {
  const { data, error, isLoading, mutate } = useTurbines();

  if (error && !data) {
    return <Tile title="Turbinen"><ErrorState message={error.message} onRetry={() => void mutate()} /></Tile>;
  }
  if (isLoading || !data) {
    return <Tile title="Turbinen"><Skeleton height={200} /></Tile>;
  }
  return (
    <div className="grid">
      <Tile title={`Turbinen (${data.items.length})`}>
        <TurbineTable turbines={data.items} />
      </Tile>
      <Tile title="Turbine hinzufügen">
        <AddTurbineForm turbines={data.items} />
      </Tile>
    </div>
  );
}
