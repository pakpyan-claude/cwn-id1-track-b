/**
 * B07 · /results — staff เห็นทีมตัวเอง · reviewer เห็นทุกทีม (G12) · admin → /login
 * render แถวแรกจากเซิร์ฟเวอร์ (listResults) แล้ว ResultsTable โหลดใหม่ทุก 1 วินาที
 */
import { redirect } from "next/navigation";
import { listResults } from "../api/_lib/data";
import { requirePage } from "../_lib/page";
import ResultsTable from "./ResultsTable";

export const dynamic = "force-dynamic";

export default async function ResultsPage() {
  const session = await requirePage("page:/results");
  const rows = await listResults(session);
  if (!rows) redirect("/login");
  return (
    <section>
      <h1>ผล{session.role === "staff" && session.unit ? ` · ทีม ${session.unit}` : " · ทุกทีม"}</h1>
      <ResultsTable initial={rows} canOverride={session.role === "reviewer"} />
    </section>
  );
}
