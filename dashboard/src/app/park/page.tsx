import { Suspense } from "react";

import { ParkView } from "@/components/ParkView";

export const metadata = { title: "Park-Vergleich · WindMon" };

export default function Page() {
  return (
    <>
      <header className="page-head">
        <h1 className="page-title">Park-Vergleich</h1>
        <p className="page-lead">Alle Turbinen nebeneinander: Energie, Verfügbarkeit und Abweichung je Tag.</p>
      </header>
      <Suspense>
        <ParkView />
      </Suspense>
    </>
  );
}
