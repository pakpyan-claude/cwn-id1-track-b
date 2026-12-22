/**
 * B06 · GET /api/results — ผลทุกรายการที่ผู้ใช้มีสิทธิ์เห็น (G12) ในคำตอบเดียว ไม่แบ่งหน้า · ใหม่อยู่บน
 * staff → ทีมตัวเอง · reviewer → ทุกทีม · admin → 403
 * ตัวกรอง (ไม่บังคับ): ?status=ALERT · ?batch_id=12 · ?unit=U1
 * all_done = ทุกแถวได้สถานะสุดท้ายแล้ว (หน้า /results หยุดโหลดซ้ำทุก 1 วินาทีได้)
 */
import { STATUSES } from "../../../lib/rules";
import { listResults } from "../_lib/data";
import { authorize, fail, handler, json } from "../_lib/http";

export const dynamic = "force-dynamic";

export const GET = handler(async (req: Request) => {
  const auth = await authorize(req, "api:results");
  if (!auth.ok) return auth.response;

  const sp = new URL(req.url).searchParams;
  const status = sp.get("status")?.trim().toUpperCase() || null;
  if (status && !(STATUSES as readonly string[]).includes(status)) return fail(400, "status ไม่ถูกต้อง");
  const batchRaw = sp.get("batch_id");
  const batchId = batchRaw ? Number(batchRaw) : null;
  if (batchRaw && !(Number.isInteger(batchId) && (batchId as number) > 0 && (batchId as number) < 2 ** 31)) {
    return fail(400, "batch_id ไม่ถูกต้อง");
  }
  const unit = sp.get("unit")?.trim().toUpperCase() || null;

  const items = await listResults(auth.session, { status, batchId, unit });
  if (!items) return fail(403, "ไม่มีสิทธิ์ดูผล");
  return json({
    items,
    count: items.length,
    all_done: items.every((i) => i.state === "DONE"),
    can_override: auth.session.role === "reviewer",
  });
});
