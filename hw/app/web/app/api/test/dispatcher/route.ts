/**
 * B06 · POST /api/test/dispatcher {"paused": true|false} — หยุด/เปิด Dispatcher (DESIGN 7.3)
 * ENABLE_TEST_API ≠ 1 → 404 · X-Test-Key ผิดหรือไม่มี → 403 · paused ไม่ใช่ boolean → 400
 * GET (ต้องมี X-Test-Key) → สถานะปัจจุบัน
 */
import { query } from "../../_lib/db";
import { setPaused } from "../../../../lib/dispatcher";
import { fail, guardTestApi, handler, json, readBody } from "../../_lib/http";

export const dynamic = "force-dynamic";

export const POST = handler(async (req: Request) => {
  const denied = guardTestApi(req);
  if (denied) return denied;
  const body = await readBody(req);
  if (typeof body.paused !== "boolean") return fail(400, 'body ต้องเป็น {"paused": true} หรือ {"paused": false}');
  await setPaused(body.paused);
  const rows = await query("SELECT paused, next_seq, urgent_streak FROM dispatcher_state WHERE id = 1");
  return json({ ok: true, ...(rows[0] ?? { paused: body.paused, next_seq: 1, urgent_streak: 0 }) });
});

export const GET = handler(async (req: Request) => {
  const denied = guardTestApi(req);
  if (denied) return denied;
  const rows = await query("SELECT paused, next_seq, urgent_streak FROM dispatcher_state WHERE id = 1");
  return json(rows[0] ?? { paused: false, next_seq: 1, urgent_streak: 0 });
});
