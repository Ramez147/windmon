import { PipelineView } from "@/components/PipelineView";

export const metadata = { title: "Pipeline · WindMon" };

export default function Page() {
  return (
    <>
      <h1 className="page-title">Pipeline</h1>
      <PipelineView />
    </>
  );
}
