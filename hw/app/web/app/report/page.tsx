/**
 * B07 · /report — reviewer เท่านั้น (G12) · เปิดมาเป็นวันนี้ตามเวลา Asia/Bangkok
 * report-date · report-row (data-unit · data-ok-rate · data-alert · data-total · data-n-*) · report-export-csv
 */
import { todayBangkok } from "../../lib/rules";
import { loadReport, parseReportDate } from "../api/_lib/data";
import { requirePage } from "../_lib/page";
import ReportView from "./ReportView";

export const dynamic = "force-dynamic";

export default async function ReportPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  await requirePage("page:/report");
  const sp = await searchParams;
  const raw = typeof sp.date === "string" ? sp.date : null;
  const date = parseReportDate(raw) ?? todayBangkok();
  const rows = await loadReport(date);
  return (
    <section>
      <h1>รายงานรายวัน</h1>
      <ReportView initialDate={date} initialRows={rows} />
    </section>
  );
}
