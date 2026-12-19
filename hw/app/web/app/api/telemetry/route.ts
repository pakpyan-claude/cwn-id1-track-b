/**
 * B06 · GET /api/telemetry — สถานะระบบสำหรับ admin เท่านั้น (G12 · FR-13)
 * {pending (= telemetry-pending: ปกติ QUEUED + PROCESSING), queue, dispatcher,
 *  upstreams[{upstream, state "up"|"down", count, last_result, last_ok_at, last_fail_at}], server_time}
 * ไม่มีข้อความลูกค้า: query อ่านเฉพาะตัวนับและ upstream_stats ไม่ SELECT text_raw/text_model/raw
 */
import { loadTelemetry } from "../_lib/data";
import { authorize, handler, json } from "../_lib/http";

export const dynamic = "force-dynamic";

export const GET = handler(async (req: Request) => {
  const auth = await authorize(req, "api:telemetry");
  if (!auth.ok) return auth.response;
  return json(await loadTelemetry());
});
