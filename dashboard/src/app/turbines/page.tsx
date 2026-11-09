import { TurbinesView } from "@/components/TurbinesView";

export const metadata = { title: "Turbinen · WindMon" };

export default function Page() {
  return (
    <>
      <header className="page-head">
        <h1 className="page-title">Turbinen</h1>
        <p className="page-lead">Stammdaten und Kartenposition aller Anlagen; neue Turbinen mit eigener Soll-Kennlinie anlegen.</p>
      </header>
      <TurbinesView />
    </>
  );
}
