import { Suspense } from "react";

import { CockpitView } from "@/components/CockpitView";

export const metadata = { title: "Anlagen-Cockpit · WindMon" };

export default function Page() {
  return (
    <>
      <h1 className="page-title">Anlagen-Cockpit</h1>
      <Suspense>
        <CockpitView />
      </Suspense>
    </>
  );
}
