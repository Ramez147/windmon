import { Suspense } from "react";

import { PowerCurveView } from "@/components/PowerCurveView";

export const metadata = { title: "Power Curve · WindMon" };

export default function Page() {
  return (
    <>
      <header className="page-head">
        <h1 className="page-title">Power Curve</h1>
        <p className="page-lead">Gemessene Leistung gegen die Soll-Kennlinie. Werte unterhalb der Toleranz zählen als Unterleistung.</p>
      </header>
      <Suspense>
        <PowerCurveView />
      </Suspense>
    </>
  );
}
