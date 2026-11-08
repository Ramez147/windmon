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
      };
}
