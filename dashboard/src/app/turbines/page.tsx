import { TurbinesView } from "@/components/TurbinesView";

export const metadata = { title: "Turbinen · WindMon" };

export default function Page() {
  return (
    <>
      <h1 className="page-title">Turbinen</h1>
      <TurbinesView />
    </>
  );
}
