/**
 * B06 · GET /api/report?date=YYYY-MM-DD — รายงานรายวัน (G9 · G10) reviewer เท่านั้น
 * ไม่ส่ง date → วันนี้ตามเวลา Asia/Bangkok · 1 แถวต่อ 1 ทีม (U1 · U2 เสมอ แม้ไม่มีรายการ)
 * rows[] = {date, unit, total, ok, warn, alert, invalid, error, ok_rate ("60.0"|"NA"), alert_color ("red"|"none")}
 * &format=csv → ไฟล์ CSV เดียวกับ /api/report/csv (G11)
 */
import { CSV_HEADER } from "../../../lib/rules";
import { loadReport, parseReportDate } from "../_lib/data";
import { authorize, csvResponse, fail, handler, json } from "../_lib/http";

export const dynamic = "force-dynamic";

export const GET = handler(async (req: Request) => {
  const auth = await authorize(req, "api:report");
  if (!auth.ok) return auth.response;
  const sp = new URL(req.url).searchParams;
  const date = parseReportDate(sp.get("date"));
  if (!date) return fail(400, "วันที่ต้องอยู่ในรูปแบบ YYYY-MM-DD");
  const rows = await loadReport(date);
  if (sp.get("format") === "csv") return csvResponse(date, rows);
  return json({ date, timezone: "Asia/Bangkok", columns: CSV_HEADER.split(","), rows });
});
