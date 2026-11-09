"use client";

import useSWR, { type SWRConfiguration } from "swr";

import {
  apiGet,
  query,
  type EventDetail,
  type EventPage,
  type PipelineStatus,
  type PowerCurve,
  type TelemetryPage,
  type ParkDaily,
  type TurbineDetail,
  type TurbineInsights,
  type TurbineList,
} from "./api";
import { useConfig } from "./config";

/**
 * SWR compares responses deeply, so a poll with unchanged data does not re-render.
 * It keeps polling after errors, which is what makes the pages recover by themselves.
 */
function usePolled<T>(path: string | null, options: SWRConfiguration = {}) {
  const { refreshMs, apiTimeoutMs } = useConfig();
  return useSWR<T>(path, (url: string) => apiGet<T>(url, apiTimeoutMs), {
    refreshInterval: refreshMs,
    refreshWhenHidden: false,
    revalidateOnFocus: true,
    errorRetryInterval: Math.min(refreshMs, 5_000),
    keepPreviousData: true,
    ...options,
  });
}

export const useTurbines = () => usePolled<TurbineList>("/turbines");

export const useEvents = (filters: {
  turbine_id?: string | null;
  status?: string | null;
  severity?: string | null;
}) => usePolled<EventPage>(`/events${query({ ...filters, limit: 500 })}`);

export const useEvent = (id: string | null) => usePolled<EventDetail>(id ? `/events/${id}` : null);

export const usePowerCurve = (turbineId: string | null, from: string | null) =>
  usePolled<PowerCurve>(
    turbineId ? `/turbines/${turbineId}/power-curve${query({ from })}` : null,
  );

export const useTelemetry = (turbineId: string | null, from: string | null, to: string | null) =>
  usePolled<TelemetryPage>(
    turbineId ? `/turbines/${turbineId}/telemetry${query({ from, to, limit: 2000 })}` : null,
  );

/** Master data and curve of one turbine; changes only when created, so no polling. */
export const useTurbineDetail = (turbineId: string | null) =>
  usePolled<TurbineDetail>(turbineId ? `/turbines/${turbineId}` : null, { refreshInterval: 0 });

/** Daily park statistics; `from` = null uses the backend default range. */
export const useParkDaily = (from: string | null) => usePolled<ParkDaily>(`/park/daily${query({ from })}`);

/** Cockpit figures of one turbine (M11). */
export const useInsights = (turbineId: string | null, from: string | null) =>
  usePolled<TurbineInsights>(turbineId ? `/turbines/${turbineId}/insights${query({ from })}` : null);

export const usePipeline = () => usePolled<PipelineStatus>("/pipeline/status");

export const useHealth = () =>
  usePolled<{ status: string }>("/health", { keepPreviousData: false });
