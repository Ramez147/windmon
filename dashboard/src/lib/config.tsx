"use client";

import { createContext, useContext, type ReactNode } from "react";

import { DEFAULT_CONFIG, type RuntimeConfig } from "./runtime-config";

const ConfigContext = createContext<RuntimeConfig>(DEFAULT_CONFIG);

export function ConfigProvider({ value, children }: { value: RuntimeConfig; children: ReactNode }) {
  return <ConfigContext.Provider value={value}>{children}</ConfigContext.Provider>;
}

export function useConfig(): RuntimeConfig {
  return useContext(ConfigContext);
}
