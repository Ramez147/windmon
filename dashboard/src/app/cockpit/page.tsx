import { Suspense } from "react";

import { CockpitView } from "@/components/CockpitView";

export const metadata = { title: "Anlagen-Cockpit · WindMon" };

export default function Page() {
  return (
    <>
      <header className="page-head">
        <h1 className="page-title">Anlagen-Cockpit</h1>
        <p className="page-lead">Leistung, Temperaturen, Komponentenzustand und Energieverluste einer einzelnen Turbine.</p>
      </header>
      <Suspense>
        <CockpitView />
      </Suspense>
    </>
  );
}
