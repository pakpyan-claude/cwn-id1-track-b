/**
 * B06 · POST /api/batches — ส่งชุดข้อความ (Outbox) · GET /api/batches — ชุดล่าสุดที่เห็นได้
 *
 * ┌──────────────────────────── ดัชนี API ของเว็บ (B06) ────────────────────────────┐
 * │ ไม่ได้ล็อกอิน → 401 {"error"} · ล็อกอินแล้วไม่มีสิทธิ์ (G12) → 403 {"error"}       │
 * │ ทุกคำตอบเป็น JSON (ยกเว้น CSV) มีช่อง "error" เป็นภาษาไทยเมื่อปฏิเสธ              │
 * ├──────────────────────────────────────────────────────────────────────────────────┤
 * │ GET  /api/health                    → 200 {"status":"ok"} (503 ขณะ db ยังไม่พร้อม) │
 * │ GET  /api/build                     → build-stamp {student_tag, ai_mode, commit,   │
 * │                                       utc, instance_id} (ไม่ต้องล็อกอิน)           │
 * │ POST /api/auth/login  {username, password} → 200 {user, home} + cookie voc_session │
 * │                                       ผิด → 401 · ส่งเป็น form → 303 ไป home/login │
 * │ POST /api/auth/logout               → 200 ล้าง cookie                              │
 * │ GET  /api/auth/me                   → 200 {user, home} · 401                       │
 * │ POST /api/batches  {text, urgent}   staff → 201 {batch_id, count, items[]}         │
 * │                                       400 G1/G2/G3 {error, rule, code, lines?}     │
 * │                                       429 G6 + header Retry-After {retry_after}    │
 * │ GET  /api/batches                   staff/reviewer → {batches[]}                   │
 * │ GET  /api/results[?status=&batch_id=&unit=] staff (ทีมตัวเอง) · reviewer (ทุกทีม)  │
 * │                                     → {items: ResultRow[], all_done, can_override} │
 * │ GET  /api/results/:id               → {item (รวม raw), overrides[]}                │
 * │ POST /api/results/:id/override {status, reason} reviewer → 200 {item, override}    │
 * │                                       400 เหตุผล < 10 / ERROR · 403 · 404          │
 * │ GET  /api/report[?date=YYYY-MM-DD][&format=csv] reviewer → {date, rows[]}          │
 * │ GET  /api/report/csv[?date=]        reviewer → text/csv (G11)                      │
 * │ GET  /api/telemetry                 admin → {pending, queue, dispatcher,           │
 * │                                       upstreams[{upstream,state,count}]} ไม่มีข้อความ│
 * │ POST /api/test/reset                X-Test-Key → 200 · ไม่มี/ผิด → 403             │
 * │ POST /api/test/dispatcher {paused}  X-Test-Key → 200 {paused}                      │
 * └──────────────────────────────────────────────────────────────────────────────────┘
 * ResultRow = {id, batch_id, item_no(data-item), unit, urgent, state, status, original_status,
 *              seq, attempts, upstream, request_id, label, conf_pct, text, length_l,
 *              last_error, override_count, created_at, finished_at}
 * ฟังก์ชันเดียวกันเรียกตรงจาก server component ได้ที่ app/api/_lib/data.ts และ session.ts
 *
 * ลำดับการตรวจของ POST: สิทธิ์ (G12) → แยกบรรทัด → G1 → G2 → G3 → (ใน transaction ที่ถือ
 * pg_advisory_xact_lock(6006)) G6 → INSERT batch + items (QUEUED) · ปฏิเสธข้อใดไม่มีแถวใดถูกบันทึก
 */
import { listBatches } from "../_lib/data";
import { admitBatch } from "../../../lib/dispatcher";
import { authorize, fail, handler, json, readBody, truthy } from "../_lib/http";

export const dynamic = "force-dynamic";

export const POST = handler(async (req: Request) => {
  const auth = await authorize(req, "api:submit");
  if (!auth.ok) return auth.response;

  const body = await readBody(req);
  // รับเฉพาะข้อความ (FR-02): text = เนื้อหา submit-text ทั้งก้อน หรือ lines = บรรทัดที่แยกแล้ว
  let input: string | string[];
  if (typeof body.text === "string") input = body.text;
  else if (Array.isArray(body.lines) && body.lines.every((l) => typeof l === "string")) input = body.lines as string[];
  else if (body.text == null && body.lines == null) input = "";
  else return fail(400, "ข้อมูลต้องเป็นข้อความ (text) เท่านั้น");

  const r = await admitBatch(
    { userId: auth.session.uid, unit: auth.session.unit ?? "", text: input, urgent: truthy(body.urgent) },
    { mock: process.env.AI_MODE === "mock" },
  );
  return json(r.body, r.status, r.headers);
});

export const GET = handler(async (req: Request) => {
  const auth = await authorize(req, "api:results");
  if (!auth.ok) return auth.response;
  const limit = Number(new URL(req.url).searchParams.get("limit") ?? 50);
  return json({ batches: await listBatches(auth.session, Number.isFinite(limit) ? limit : 50) });
});
