import { EventDetailView } from "@/components/EventDetailView";
import { PageHeader } from "@/components/ui";

export const metadata = { title: "Event · WindMon" };

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <>
      <PageHeader title="Events & Diagnose" />
      <EventDetailView id={id} />
    </>
  );
}
