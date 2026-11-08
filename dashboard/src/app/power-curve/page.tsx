import { Suspense } from "react";

import { PowerCurveView } from "@/components/PowerCurveView";

export const metadata = { title: "Power Curve · WindMon" };

export default function Page() {
  return (
    <>
      <h1 className="page-title">Power Curve</h1>
      <Suspense>
        <PowerCurveView />
      </Suspense>
    </>
  );
}
