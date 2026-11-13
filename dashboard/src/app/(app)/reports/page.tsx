import { Suspense } from "react";

import { ReportsView } from "@/components/ReportsView";

export const metadata = { title: "Berichte & Export · WindMon" };

export default function Page() {
  return (
    <Suspense>
      <ReportsView />
    </Suspense>
  );
}
