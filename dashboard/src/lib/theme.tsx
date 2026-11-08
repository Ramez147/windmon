"use client";

import { useSyncExternalStore } from "react";

export type Theme = "dark" | "light";

const STORAGE_KEY = "windmon-theme";
const listeners = new Set<() => void>();

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

// The inline script in the layout applies the stored theme before the first paint
const snapshot = (): Theme => (document.documentElement.dataset.theme === "light" ? "light" : "dark");
const serverSnapshot = (): Theme => "dark";

function toggleTheme() {
  const next: Theme = snapshot() === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  try {
    localStorage.setItem(STORAGE_KEY, next);
  } catch {
    // Private mode: the theme still applies for this page view
  }
  listeners.forEach((listener) => listener());
}

export function useTheme() {
  const theme = useSyncExternalStore(subscribe, snapshot, serverSnapshot);
  return { theme, toggle: toggleTheme };
}

/** Colours for the canvas charts, which cannot read CSS variables directly. */
export function chartColors(theme: Theme) {
  return theme === "dark"
    ? {
        text: "#a3b3c2",
        strong: "#e8eef4",
        grid: "#2c3a4b",
        tooltip: "#1a2330",
        accent: "#4ade80",
        points: "#60a5fa",
        filtered: "#8493a3",
        green: "#4ade80",
        yellow: "#facc15",
        red: "#f87171",
        // validated (dataviz validator) against the tile surface #1a2330
        series: ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#008300", "#9085e9", "#e66767"],
        windClasses: ["#1c5cab", "#2a78d6", "#5598e7", "#86b6ef", "#b7d3f6"],
        diverging: ["#3987e5", "#383835", "#e66767"],
        neutral: "#6b7a8a",
      }
    : {
        text: "#4d5d6c",
        strong: "#15202b",
        grid: "#d3dce5",
        tooltip: "#ffffff",
        accent: "#15803d",
        points: "#1d4ed8",
        filtered: "#7b8794",
        green: "#15803d",
        yellow: "#ca8a04",
        red: "#b91c1c",
        // validated against #ffffff; series 3-5 below 3:1, so every chart has a table view
        series: ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"],
        windClasses: ["#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"],
        diverging: ["#2a78d6", "#f0efec", "#e34948"],
        neutral: "#9aa5b1",
      };
}
