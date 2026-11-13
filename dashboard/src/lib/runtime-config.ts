/** Read from the container environment at request time, see app/layout.tsx. */
export interface RuntimeConfig {
  refreshMs: number;
  apiTimeoutMs: number;
  reportTimeoutMs: number;
  deviationThresholdPct: number;
  severityMediumPct: number;
  severityHighPct: number;
  /** Longest range one /park/daily or /insights call may cover; reports split longer ones (M13). */
  reportChunkDays: number;
}

export const DEFAULT_CONFIG: RuntimeConfig = {
  refreshMs: 15_000,
  apiTimeoutMs: 5_000,
  reportTimeoutMs: 60_000,
  deviationThresholdPct: 12,
  severityMediumPct: 20,
  severityHighPct: 35,
  reportChunkDays: 31,
};
