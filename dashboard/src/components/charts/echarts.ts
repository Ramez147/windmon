// Only the modules we use, loaded on demand, to keep the page bundles small.
import { BarChart, GaugeChart, HeatmapChart, LineChart, PieChart, ScatterChart } from "echarts/charts";
import {
  AxisPointerComponent,
  DataZoomComponent,
  GridComponent,
  LegendComponent,
  MarkLineComponent,
  PolarComponent,
  TitleComponent,
  TooltipComponent,
  VisualMapComponent,
} from "echarts/components";
import * as echarts from "echarts/core";
import { CanvasRenderer, SVGRenderer } from "echarts/renderers";

echarts.use([
  BarChart,
  HeatmapChart,
  PieChart,
  AxisPointerComponent,
  DataZoomComponent,
  MarkLineComponent,
  PolarComponent,
  TitleComponent,
  VisualMapComponent,
  GaugeChart,
  LineChart,
  ScatterChart,
  GridComponent,
  LegendComponent,
  TooltipComponent,
  CanvasRenderer,
  // only for image exports (M13); the screen uses the canvas
  SVGRenderer,
]);

export { echarts };
