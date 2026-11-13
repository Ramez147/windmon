import { Suspense } from "react";

import { EventsView } from "@/components/EventsView";

export const metadata = { title: "Events & Diagnose · WindMon" };

export default function Page() {
  return (
    <Suspense>
      <EventsView />
    </Suspense>
  );
}
