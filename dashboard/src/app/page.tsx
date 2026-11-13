import { Suspense } from "react";

import { OverviewView } from "@/components/OverviewView";
import { PageHeader } from "@/components/ui";

export default function Page() {
  return (
    <>
      <PageHeader title="Übersicht" lead="Zustand aller Turbinen auf einen Blick: Ampel, offene Meldungen und Lage im Park." />
      <Suspense>
        <OverviewView />
      </Suspense>
    </>
  );
}
