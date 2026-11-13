import { Suspense } from "react";

import { CockpitView } from "@/components/CockpitView";

export const metadata = { title: "Anlagen-Cockpit · WindMon" };

export default function Page() {
  return (
    <Suspense>
      <CockpitView />
    </Suspense>
  );
}
