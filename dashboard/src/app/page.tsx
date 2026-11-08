import { Suspense } from "react";

import { OverviewView } from "@/components/OverviewView";

export default function Page() {
  return (
    <>
      <h1 className="page-title">Übersicht</h1>
      <Suspense>
        <OverviewView />
      </Suspense>
    </>
  );
}
