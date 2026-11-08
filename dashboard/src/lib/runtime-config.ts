/** Read from the container environment at request time, see app/layout.tsx. */
export interface RuntimeConfig {
  refreshMs: number;
  apiTimeoutMs: number;
  deviationThresholdPct: number;
  severityMediumPct: number;
  severityHighPct: number;
}

export const DEFAULT_CONFIG: RuntimeConfig = {
  refreshMs: 15_000,
  apiTimeoutMs: 5_000,
  deviationThresholdPct: 12,
  severityMediumPct: 20,
  severityHighPct: 35,
};
