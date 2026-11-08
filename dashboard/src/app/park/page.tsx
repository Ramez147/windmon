import { Suspense } from "react";

import { ParkView } from "@/components/ParkView";

export const metadata = { title: "Park-Vergleich · WindMon" };

export default function Page() {
  return (
    <>
      <h1 className="page-title">Park-Vergleich</h1>
      <Suspense>
        <ParkView />
      </Suspense>
    </>
  );
}
