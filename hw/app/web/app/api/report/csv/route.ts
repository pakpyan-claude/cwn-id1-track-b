/**
 * B06 · GET /api/report/csv?date=YYYY-MM-DD — ดาวน์โหลดรายงานรายวันเป็น CSV (G11) reviewer เท่านั้น
 * หัวคอลัมน์ตามลำดับ date,unit,total,ok,warn,alert,invalid,error,ok_rate · ตัวเลขตรงกับ report-row
 * ไม่ใส่ BOM (บรรทัดแรกต้องเป็นหัวคอลัมน์พอดี) · ข้อมูลเป็น ASCII ทั้งหมด เปิดใน Excel ได้
 */
import { loadReport, parseReportDate } from "../../_lib/data";
import { authorize, csvResponse, fail, handler } from "../../_lib/http";

export const dynamic = "force-dynamic";

export const GET = handler(async (req: Request) => {
  const auth = await authorize(req, "api:report");
  if (!auth.ok) return auth.response;
  const date = parseReportDate(new URL(req.url).searchParams.get("date"));
  if (!date) return fail(400, "วันที่ต้องอยู่ในรูปแบบ YYYY-MM-DD");
  return csvResponse(date, await loadReport(date));
});
