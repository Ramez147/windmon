import type { ReactNode } from "react";

import { AppShell } from "@/components/AppShell";

/** Dashboard pages: navigation and top bar. The landing page and sign-in have no shell (M14). */
export default function DashboardLayout({ children }: { children: ReactNode }) {
  return <AppShell>{children}</AppShell>;
}
