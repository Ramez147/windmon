import { Suspense } from "react";

import { PowerCurveView } from "@/components/PowerCurveView";

export const metadata = { title: "Power Curve · WindMon" };

export default function Page() {
  return (
    <Suspense>
      <PowerCurveView />
    </Suspense>
  );
}
