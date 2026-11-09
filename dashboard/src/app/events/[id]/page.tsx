import { EventDetailView } from "@/components/EventDetailView";

export const metadata = { title: "Event · WindMon" };

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <>
      <header className="page-head">
        <h1 className="page-title">Events &amp; Diagnose</h1>
        <p className="page-lead">Verlauf der Abweichung und mögliche Ursachen mit Konfidenz.</p>
      </header>
      <EventDetailView id={id} />
    </>
  );
}
