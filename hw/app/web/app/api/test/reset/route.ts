/**
 * B06 · POST /api/test/reset (DESIGN 7.3) — ต้องมี ENABLE_TEST_API=1 (ไม่เช่นนั้น 404) และ X-Test-Key ตรง (ไม่เช่นนั้น 403)
 * ลบ items · batches · overrides · upstream_stats · mock_attempts คงบัญชี · paused=false · next_seq=1 · urgent_streak=0
 */
import { resetAll } from "../../_lib/data";
import { currentDispatcher, setPaused, startDispatcher } from "../../../../lib/dispatcher";
import { guardTestApi, handler, json } from "../../_lib/http";

export const dynamic = "force-dynamic";

export const POST = handler(async (req: Request) => {
  const denied = guardTestApi(req);
  if (denied) return denied;
  // Quiesce claims and drain active attempts before TRUNCATE to avoid fighting worker locks.
  await setPaused(true);
  await currentDispatcher()?.stop();
  const state = await resetAll();
  startDispatcher();
  return json({ ok: true, dispatcher: state });
});
