"use client";

import type { ReactNode } from "react";

import { ConfigProvider } from "@/lib/config";
import type { RuntimeConfig } from "@/lib/runtime-config";

export function Providers({ config, children }: { config: RuntimeConfig; children: ReactNode }) {
  return <ConfigProvider value={config}>{children}</ConfigProvider>;
}
