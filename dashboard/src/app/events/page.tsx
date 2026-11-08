import { Suspense } from "react";

import { EventsView } from "@/components/EventsView";

export const metadata = { title: "Events & Diagnose · WindMon" };

export default function Page() {
  return (
    <>
      <header className="page-head">
        <h1 className="page-title">Events &amp; Diagnose</h1>
        <p className="page-lead">Erkannte Unterleistungs-Phasen mit Schwere und regelbasierter Ursachen-Diagnose.</p>
      </header>
      <Suspense>
        <EventsView />
      </Suspense>
    </>
  );
}
