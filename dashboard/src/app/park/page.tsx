import { Suspense } from "react";

import { ParkView } from "@/components/ParkView";

export const metadata = { title: "Park-Vergleich · WindMon" };

export default function Page() {
  return (
    <Suspense>
      <ParkView />
    </Suspense>
  );
}
