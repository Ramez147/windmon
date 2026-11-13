// Charts that can be exported as images (M13). A chart registers itself under an id while it
// is mounted; the export menu asks for a PNG of the live canvas or re-renders the option as SVG.
import type { EChartsCoreOption, EChartsType } from "echarts/core";

interface Entry {
  instance: EChartsType;
  option: EChartsCoreOption;
  background: string;
}

const charts = new Map<string, Entry>();

export function registerChart(id: string, entry: Entry) {
  charts.set(id, entry);
  return () => {
    if (charts.get(id)?.instance === entry.instance) charts.delete(id);
  };
}

export function updateChartOption(id: string, option: EChartsCoreOption) {
  const entry = charts.get(id);
  if (entry) entry.option = option;
}

export const hasChart = (id: string) => charts.has(id);

/** PNG data URL at twice the screen resolution, on the chart's surface colour. */
export function chartPng(id: string): string | null {
  const entry = charts.get(id);
  return entry ? entry.instance.getDataURL({ type: "png", pixelRatio: 2, backgroundColor: entry.background }) : null;
}

/** Same option rendered with the SVG renderer (server-side mode, no DOM needed). */
export async function chartSvg(id: string): Promise<string | null> {
  const entry = charts.get(id);
  if (!entry) return null;
  const { echarts } = await import("./echarts");
  const svg = echarts.init(null, null, {
    renderer: "svg",
    ssr: true,
    width: entry.instance.getWidth(),
    height: entry.instance.getHeight(),
  });
  svg.setOption({ ...entry.option, animation: false, backgroundColor: entry.background }, true);
  const text = svg.renderToSVGString();
  svg.dispose();
  return text;
}

/** Saves a registered chart as PNG or SVG file. */
export async function saveChart(id: string, format: "png" | "svg", name: string) {
  const { download, MIME } = await import("@/lib/export");
  if (format === "png") {
    const url = chartPng(id);
    if (!url) throw new Error("Das Diagramm ist noch nicht gezeichnet.");
    download(name, await (await fetch(url)).blob(), "image/png");
    return;
  }
  const svg = await chartSvg(id);
  if (!svg) throw new Error("Das Diagramm ist noch nicht gezeichnet.");
  download(name, svg, MIME.svg);
}
