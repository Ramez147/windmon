import { Suspense } from "react";

import { MeasurementsView } from "@/components/MeasurementsView";

export const metadata = { title: "Messwerte · WindMon" };

export default function Page() {
  return (
    <>
      <header className="page-head">
        <h1 className="page-title">Messwerte</h1>
        <p className="page-lead">Zeitreihen der 10-Minuten-Werte und Windrose einer Turbine.</p>
      </header>
      <Suspense>
        <MeasurementsView />
      </Suspense>
    </>
  );
}
