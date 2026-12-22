/**
 * B06 · POST /api/results/:id/override {status, reason} — แก้ผล (G8)
 * reviewer เท่านั้น (staff/admin → 403) · เหตุผล ≥ 10 code point หลังตัดช่องว่าง (9 → 400)
 * สถานะเดิมและใหม่ต้องเป็น OK/WARN/ALERT/INVALID (ERROR หรือยังไม่เสร็จ → 400)
 * เก็บประวัติใน overrides (old_status · new_status · reason · reviewer_id · created_at)
 * original_status ไม่เปลี่ยน · ปฏิเสธ → สถานะไม่เปลี่ยน
 */
import { applyOverride } from "../../../_lib/data";
import { authorize, fail, handler, json, parseId, readBody } from "../../../_lib/http";

export const dynamic = "force-dynamic";

export const POST = handler(async (req: Request, ctx: { params: Promise<{ id: string }> }) => {
  const auth = await authorize(req, "api:override");
  if (!auth.ok) return auth.response;
  const id = parseId((await ctx.params).id);
  if (!id) return fail(404, "ไม่พบรายการ");
  const body = await readBody(req);
  const r = await applyOverride(auth.session, id, body.status ?? body.new_status, body.reason);
  if (!r.ok) return fail(r.status, r.error);
  return json({ item: r.item, override: r.override });
});
