import { Suspense } from "react";

import { OverviewView } from "@/components/OverviewView";

export default function Page() {
  return (
    <>
      <header className="page-head">
        <h1 className="page-title">Übersicht</h1>
        <p className="page-lead">Zustand aller Turbinen auf einen Blick: Ampel, offene Meldungen und Lage im Park.</p>
      </header>
      <Suspense>
        <OverviewView />
      </Suspense>
    </>
  );
}
