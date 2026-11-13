import { Suspense } from "react";

import { MeasurementsView } from "@/components/MeasurementsView";

export const metadata = { title: "Messwerte · WindMon" };

export default function Page() {
  return (
    <Suspense>
      <MeasurementsView />
    </Suspense>
  );
}
