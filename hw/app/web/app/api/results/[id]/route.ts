/** B06 · GET /api/results/:id → {item (รวม raw), overrides[]} · ผลเดิมดูได้จาก original_status (US-24) */
import { getItem } from "../../_lib/data";
import { authorize, fail, handler, json, parseId } from "../../_lib/http";

export const dynamic = "force-dynamic";

export const GET = handler(async (req: Request, ctx: { params: Promise<{ id: string }> }) => {
  const auth = await authorize(req, "api:results");
  if (!auth.ok) return auth.response;
  const id = parseId((await ctx.params).id);
  if (!id) return fail(404, "ไม่พบรายการ");
  const r = await getItem(auth.session, id);
  if (!r.ok) return fail(r.status, r.error);
  return json({ item: r.item, overrides: r.overrides });
});
