import { Suspense } from "react";

import { OverviewView } from "@/components/OverviewView";

export default function Page() {
  return (
    <Suspense>
      <OverviewView />
    </Suspense>
  );
}
