import "@fontsource-variable/inter";
import "./globals.css";

import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

import { AppShell } from "@/components/AppShell";
import { Providers } from "@/components/Providers";
import { DEFAULT_CONFIG, type RuntimeConfig } from "@/lib/runtime-config";

// Rendered per request: the settings below must come from the container environment at
// runtime. NEXT_PUBLIC_* values would be baked in at build time.
export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "WindMon",
  description: "Erklärbares Underperformance-Monitoring für Windkraftanlagen (simulierte Daten)",
};

export const viewport: Viewport = { themeColor: "#0f1620", width: "device-width", initialScale: 1 };

const THEME_SCRIPT = `try{var t=localStorage.getItem("windmon-theme");if(t==="light")document.documentElement.dataset.theme="light"}catch(e){}`;

function positive(name: string, fallback: number): number {
  const value = Number(process.env[name]);
  return Number.isFinite(value) && value > 0 ? value : fallback;
}

function runtimeConfig(): RuntimeConfig {
  return {
    refreshMs: positive("DASHBOARD_REFRESH_S", DEFAULT_CONFIG.refreshMs / 1000) * 1000,
    apiTimeoutMs: positive("DASHBOARD_API_TIMEOUT_S", DEFAULT_CONFIG.apiTimeoutMs / 1000) * 1000,
    reportTimeoutMs: positive("DASHBOARD_REPORT_TIMEOUT_S", DEFAULT_CONFIG.reportTimeoutMs / 1000) * 1000,
    deviationThresholdPct: positive("DEVIATION_THRESHOLD_PCT", DEFAULT_CONFIG.deviationThresholdPct),
    severityMediumPct: positive("SEVERITY_MEDIUM_PCT", DEFAULT_CONFIG.severityMediumPct),
    severityHighPct: positive("SEVERITY_HIGH_PCT", DEFAULT_CONFIG.severityHighPct),
    reportChunkDays: Math.floor(
      Math.min(
        positive("PARK_DAILY_MAX_DAYS", DEFAULT_CONFIG.reportChunkDays),
        positive("INSIGHTS_MAX_DAYS", DEFAULT_CONFIG.reportChunkDays),
      ),
    ),
  };
}

export default function RootLayout({ children }: { children: ReactNode }) {
  const config = runtimeConfig();
  return (
    <html lang="de" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body data-refresh-ms={config.refreshMs}>
        <Providers config={config}>
          <AppShell>{children}</AppShell>
        </Providers>
      </body>
    </html>
  );
}
