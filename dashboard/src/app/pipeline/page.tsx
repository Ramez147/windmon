import { PipelineView } from "@/components/PipelineView";
import { PageHeader } from "@/components/ui";

export const metadata = { title: "Pipeline · WindMon" };

export default function Page() {
  return (
    <>
      <PageHeader title="Pipeline" lead="Datenfluss vom Simulator bis zur Diagnose, mit Warteschlangen und Aktualität je Turbine." />
      <PipelineView />
    </>
  );
}
