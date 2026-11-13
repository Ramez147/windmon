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
        text: "#8b97a8",
        strong: "#e7ecf3",
        grid: "#1f2838",
        tooltip: "#161f30",
        surface: "#0f1623",
        accent: "#5aa2ff",
        points: "#5aa2ff",
        below: "#f0716b",
        filtered: "#66727f",
        green: "#3ecf8e",
        yellow: "#f2c94c",
        red: "#f0716b",
        // validated (dataviz validator) against the tile surface #0f1623
        series: ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#008300", "#9085e9", "#e66767"],
        windClasses: ["#1c5cab", "#2a78d6", "#5598e7", "#86b6ef", "#b7d3f6"],
        diverging: ["#3987e5", "#383835", "#e66767"],
        neutral: "#6b7a8a",
        // "everything as expected" recedes: quiet slate for the normal share (M13b)
        normal: "#344155",
      }
    : {
        text: "#586273",
        strong: "#111827",
        grid: "#e2e7ee",
        tooltip: "#ffffff",
        surface: "#ffffff",
        accent: "#1f6feb",
        points: "#1f6feb",
        below: "#c4302b",
        filtered: "#7b8594",
        green: "#18794e",
        yellow: "#946200",
        red: "#c4302b",
        // validated against #ffffff; series 3-5 below 3:1, so every chart has a table view
        series: ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"],
        windClasses: ["#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"],
        diverging: ["#2a78d6", "#f0efec", "#e34948"],
        neutral: "#9aa5b1",
        normal: "#d3dae3",
      };
}
