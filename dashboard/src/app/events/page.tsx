import { Suspense } from "react";

import { EventsView } from "@/components/EventsView";

export const metadata = { title: "Events & Diagnose · WindMon" };

export default function Page() {
  return (
    <>
      <h1 className="page-title">Events &amp; Diagnose</h1>
      <Suspense>
        <EventsView />
      </Suspense>
    </>
  );
}
