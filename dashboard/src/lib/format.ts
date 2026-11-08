// German number and time formatting. Times are shown in the browser's zone, UTC in the tooltip.
const number = (digits: number) =>
  new Intl.NumberFormat("de-DE", { minimumFractionDigits: digits, maximumFractionDigits: digits });

const localTime = new Intl.DateTimeFormat("de-DE", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

const utcTime = new Intl.DateTimeFormat("de-DE", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
  timeZone: "UTC",
});

export const fmtNumber = (value: number, digits = 0) => number(digits).format(value);

export const fmtPct = (value: number | null | undefined, digits = 1) =>
  value === null || value === undefined ? "–" : `${number(digits).format(value)} %`;

export const fmtTime = (value: string | null | undefined) =>
  value ? localTime.format(new Date(value)) : "–";

export const fmtUtc = (value: string | null | undefined) =>
  value ? `${utcTime.format(new Date(value))} UTC` : "";

export function fmtAge(value: string | null | undefined, now: number = Date.now()) {
  if (!value) return "–";
  const seconds = Math.max(0, (now - new Date(value).getTime()) / 1000);
  if (seconds < 120) return `vor ${fmtNumber(seconds)} s`;
  if (seconds < 7200) return `vor ${fmtNumber(seconds / 60)} min`;
  return `vor ${fmtNumber(seconds / 3600, 1)} h`;
}
