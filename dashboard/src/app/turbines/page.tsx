import { TurbinesView } from "@/components/TurbinesView";
import { PageHeader } from "@/components/ui";

export const metadata = { title: "Turbinen · WindMon" };

export default function Page() {
  return (
    <>
      <PageHeader title="Turbinen" lead="Stammdaten und Kartenposition aller Anlagen; neue Turbinen mit eigener Soll-Kennlinie anlegen." />
      <TurbinesView />
    </>
  );
}
