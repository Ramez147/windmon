import { Suspense } from "react";

import { MeasurementsView } from "@/components/MeasurementsView";

export const metadata = { title: "Messwerte · WindMon" };

export default function Page() {
  return (
    <>
      <h1 className="page-title">Messwerte</h1>
      <Suspense>
        <MeasurementsView />
      </Suspense>
    </>
  );
}
