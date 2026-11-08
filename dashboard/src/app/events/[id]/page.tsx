import { EventDetailView } from "@/components/EventDetailView";

export const metadata = { title: "Event · WindMon" };

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <>
      <h1 className="page-title">Events &amp; Diagnose</h1>
      <EventDetailView id={id} />
    </>
  );
}
