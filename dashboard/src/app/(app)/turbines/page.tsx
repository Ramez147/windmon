import { TurbinesView } from "@/components/TurbinesView";
import { PageHeader } from "@/components/ui";

export const metadata = { title: "Turbinen · WindMon" };

export default function Page() {
  return (
    <>
      <PageHeader title="Turbinen" />
      <TurbinesView />
    </>
  );
}
