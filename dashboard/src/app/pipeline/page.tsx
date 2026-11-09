import { PipelineView } from "@/components/PipelineView";

export const metadata = { title: "Pipeline · WindMon" };

export default function Page() {
  return (
    <>
      <header className="page-head">
        <h1 className="page-title">Pipeline</h1>
        <p className="page-lead">Datenfluss vom Simulator bis zur Diagnose, mit Warteschlangen und Aktualität je Turbine.</p>
      </header>
      <PipelineView />
    </>
  );
}
