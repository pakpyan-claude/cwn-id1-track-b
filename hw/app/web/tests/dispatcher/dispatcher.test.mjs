// Integration test ของ web/lib/dispatcher.ts กับ PostgreSQL จริง + AI server ปลอม (สัญญาเดียวกับ mock-ai)
// รัน: DATABASE_URL=... node --test dispatcher.test.mjs   (ไฟล์ dispatcher.ts/rules.ts ถูกคัดลอกมาไว้ข้างกัน)
import test, { before, after } from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import crypto from "node:crypto";

// ───── AI server ปลอม ─────
const KEY = "test-key";
const DELAY = 200;
const failCount = new Map(); // fail2: นับต่อข้อความ
const hits = new Map(); // จำนวนคำขอต่อข้อความ
let inFlight = 0;
let maxInFlight = 0;
let rr = 0;
const PREFIX = /^\[\[([^:\]]+):(\d{1,3})\]\] /;

const server = http.createServer((req, res) => {
  let data = "";
  req.on("data", (c) => (data += c));
  req.on("end", async () => {
    const upstream = rr++ % 2 === 0 ? "10.9.0.1:8000" : "10.9.0.2:8000";
    if (req.headers.authorization !== `Bearer ${KEY}`) {
      res.writeHead(401).end("unauthorized");
      return;
    }
    inFlight++;
    maxInFlight = Math.max(maxInFlight, inFlight);
    await new Promise((r) => setTimeout(r, DELAY));
    inFlight--;
    const body = JSON.parse(data);
    const text = body.messages[1].content;
    assert.equal(body.messages[0].role, "system");
    assert.equal(body.temperature, 0);
    assert.equal(body.max_tokens, 16);
    assert.equal(body.logprobs, true);
    assert.equal(body.top_logprobs, 1);
    assert.equal(body.stream, false);
    hits.set(text, (hits.get(text) ?? 0) + 1);
    const headers = {
      "Content-Type": "application/json",
      "X-Upstream": upstream,
      "X-Request-Id": crypto.randomBytes(16).toString("hex"),
    };
    if (text.includes("poison")) return res.writeHead(500, headers).end('{"error":"poison"}');
    if (text.includes("fail2")) {
      const n = (failCount.get(text) ?? 0) + 1;
      failCount.set(text, n);
      if (n <= 2) return res.writeHead(500, headers).end('{"error":"fail2"}');
    }
    const m = PREFIX.exec(text);
    const label = m ? m[1] : "neu";
    const conf = m ? Number(m[2]) : 90;
    const lp = conf >= 100 ? 0 : Math.log((conf + 0.5) / 100);
    let content = JSON.stringify({ label });
    content = content.replace(":", ": ");
    let tokens = [
      { token: '{"', logprob: 0 },
      { token: "label", logprob: 0 },
      { token: '":', logprob: 0 },
      { token: ' "', logprob: 0 },
      { token: label, logprob: lp },
      { token: '"}', logprob: 0 },
    ];
    if (text.includes("badjson")) {
      content = "label: neg";
      tokens = [{ token: "label: neg", logprob: -0.1 }];
    }
    if (text.includes("badbody")) return res.writeHead(200, headers).end("<html>not json</html>");
    res.writeHead(200, headers).end(
      JSON.stringify({
        model: "voc",
        choices: [{ message: { role: "assistant", content }, logprobs: { content: tokens }, finish_reason: "stop" }],
        usage: { completion_tokens: tokens.length },
      }),
    );
  });
});

let D; // โมดูล dispatcher
let pool;
let handle;

before(async () => {
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  process.env.AI_BASE_URL = `http://127.0.0.1:${server.address().port}`;
  process.env.AI_API_KEY = KEY;
  process.env.AI_MODE = "mock";
  process.env.BUG_MODE = "0";
  process.env.DISPATCHER_AUTOSTART = "0";
  D = await import("./dispatcher.ts");
  pool = D.getPool();
});

after(async () => {
  if (handle) await handle.stop();
  await pool.end();
  server.close();
});

async function reset() {
  await pool.query("DELETE FROM overrides; DELETE FROM items; DELETE FROM batches; DELETE FROM upstream_stats; DELETE FROM mock_attempts;");
  await pool.query("UPDATE dispatcher_state SET paused = false, next_seq = 1, urgent_streak = 0 WHERE id = 1");
  failCount.clear();
  hits.clear();
  maxInFlight = 0;
}
async function staff1() {
  return (await pool.query("SELECT id FROM users WHERE username = 'staff1'")).rows[0].id;
}
async function submit(lines, urgent) {
  return D.admitBatch({ userId: await staff1(), unit: "U1", urgent, text: lines.join("\n") });
}
async function waitDone(ms = 30000) {
  const t0 = Date.now();
  for (;;) {
    const r = await pool.query("SELECT count(*)::int AS n FROM items WHERE state <> 'DONE'");
    if (r.rows[0].n === 0) return Date.now() - t0;
    if (Date.now() - t0 > ms) throw new Error("timeout waiting for DONE");
    await new Promise((r2) => setTimeout(r2, 50));
  }
}
async function bySeq() {
  return (await pool.query("SELECT seq, urgent, text_raw, status, attempts FROM items ORDER BY seq")).rows;
}
const range = (a, b, f) => Array.from({ length: b - a + 1 }, (_, i) => f(a + i));
const pattern = (rows) => rows.map((r) => (r.urgent ? "U" : "N")).join("");

test("startDispatcher: 8 workers, idempotent", async () => {
  await reset();
  handle = D.startDispatcher();
  assert.equal(handle.workers, 8);
  assert.equal(D.startDispatcher(), handle);
});

test("TC-G4-1 · ปกติ 10 → ด่วน 5 → ด่วน 5 → เปิด", async () => {
  await reset();
  await D.setPaused(true);
  assert.equal((await submit(range(1, 10, (i) => `[[pos:90]] ปกติ ${i}`), false)).status, 201);
  assert.equal((await submit(range(1, 5, (i) => `[[neg:90]] ด่วน ${i}`), true)).status, 201);
  assert.equal((await submit(range(6, 10, (i) => `[[neg:90]] ด่วน ${i}`), true)).status, 201);
  await new Promise((r) => setTimeout(r, 400));
  assert.equal((await pool.query("SELECT count(*)::int n FROM items WHERE state='QUEUED'")).rows[0].n, 20, "paused → ไม่หยิบ");
  await D.setPaused(false);
  await waitDone();
  const rows = await bySeq();
  assert.deepEqual(rows.map((r) => r.seq), range(1, 20, (i) => i));
  assert.equal(pattern(rows), "UUUUNUUUUNUUNNNNNNNN");
  // ในกลุ่มเดียวกันเรียงตามลำดับที่รับ
  assert.deepEqual(rows.filter((r) => r.urgent).map((r) => r.text_raw), range(1, 10, (i) => `[[neg:90]] ด่วน ${i}`));
  assert.deepEqual(rows.filter((r) => !r.urgent).map((r) => r.text_raw), range(1, 10, (i) => `[[pos:90]] ปกติ ${i}`));
  const thirdNormal = rows.filter((r) => !r.urgent)[2].seq;
  assert.ok(rows.filter((r) => r.urgent).every((r) => r.seq < thirdNormal));
  assert.ok(rows.every((r) => r.attempts === 1));
  const st = await D.dispatcherState();
  assert.equal(st.next_seq, 21);
});

test("TC-G4-2 · ด่วน 5 + ด่วน 5 ไม่มีปกติ", async () => {
  await reset();
  await D.setPaused(true);
  await submit(range(1, 5, (i) => `ด่วน ${i}`), true);
  await submit(range(6, 10, (i) => `ด่วน ${i}`), true);
  await D.setPaused(false);
  await waitDone();
  const rows = await bySeq();
  assert.deepEqual(rows.map((r) => r.seq), range(1, 10, (i) => i));
  assert.equal(pattern(rows), "UUUUUUUUUU");
  assert.equal((await D.dispatcherState()).urgent_streak, 4, "streak จำกัดที่ 4 (CHECK 0–4)");
});

test("TC-G4-3 · ปกติ 3 → ด่วน 3", async () => {
  await reset();
  await D.setPaused(true);
  await submit(range(1, 3, (i) => `ปกติ ${i}`), false);
  await submit(range(1, 3, (i) => `ด่วน ${i}`), true);
  await D.setPaused(false);
  await waitDone();
  assert.equal(pattern(await bySeq()), "UUUNNN");
});

test("TC-G4-4 · ปกติ 2 → ด่วน 5 → ด่วน 5", async () => {
  await reset();
  await D.setPaused(true);
  await submit(range(1, 2, (i) => `ปกติ ${i}`), false);
  await submit(range(1, 5, (i) => `ด่วน ${i}`), true);
  await submit(range(6, 10, (i) => `ด่วน ${i}`), true);
  await D.setPaused(false);
  await waitDone();
  const rows = await bySeq();
  assert.equal(pattern(rows), "UUUUNUUUUNUU");
  assert.deepEqual(rows.map((r) => r.seq), range(1, 12, (i) => i));
});

test("worker 8 ตัวทำพร้อมกัน · ชุด 30 ข้อความเสร็จเร็ว · กระจาย 2 upstream", async () => {
  await reset();
  const r = await submit(range(1, 30, (i) => `[[pos:90]] up ${i}`), false);
  assert.equal(r.status, 201);
  const ms = await waitDone();
  assert.equal(maxInFlight, 8, `max in-flight = ${maxInFlight}`);
  assert.ok(ms < 5000, `ใช้เวลา ${ms} ms`);
  const rows = await bySeq();
  assert.ok(rows.every((x) => x.status === "OK"));
  const ups = await D.upstreamRows();
  assert.equal(ups.length, 2);
  assert.ok(ups.every((u) => u.count > 0 && u.state === "up"));
  const one = (await pool.query("SELECT upstream, request_id, raw, label, conf_pct, original_status FROM items LIMIT 1")).rows[0];
  assert.match(one.upstream, /^10\.9\.0\.[12]:8000$/);
  assert.match(one.request_id, /^[0-9a-f]{32}$/);
  assert.equal(one.label, "pos");
  assert.equal(one.conf_pct, 90);
  assert.equal(one.original_status, "OK");
  assert.equal(one.raw.text, '{"label": "pos"}');
  assert.equal(one.raw.completion_tokens, 6);
  assert.deepEqual(one.raw.logprobs.map((t) => t.token), ["pos"]);
});

test("TC-G5-1..3 · fail2 / poison / ปกติ ในชุดเดียวกัน + JSON แปลงไม่ได้", async () => {
  await reset();
  const lines = [
    "[[neg:85]] fail2 ส่งช้ามาก",
    "[[pos:90]] poison ดีมาก",
    "[[q:70]] มีสีดำไหม",
    "สินค้าถึงแล้ว",
    "[[neg:90]] badjson ตอบไม่ใช่ JSON",
    "badbody body ไม่ใช่ JSON",
  ];
  const t0 = Date.now();
  assert.equal((await submit(lines, false)).status, 201);
  await waitDone();
  const elapsed = Date.now() - t0;
  const rows = (await pool.query("SELECT item_no, status, original_status, attempts, label, conf_pct, last_error FROM items ORDER BY item_no")).rows;
  const got = rows.map((r) => [r.status, r.attempts]);
  assert.deepEqual(got, [["ALERT", 3], ["ERROR", 3], ["WARN", 1], ["OK", 1], ["ERROR", 3], ["ERROR", 3]]);
  assert.equal(rows[0].label, "neg");
  assert.equal(rows[0].conf_pct, 85);
  assert.equal(rows[0].last_error, null);
  assert.equal(rows[1].label, null);
  assert.equal(rows[1].conf_pct, null);
  assert.equal(rows[1].original_status, "ERROR");
  assert.match(rows[1].last_error, /attempt 3: HTTP 500/);
  assert.match(rows[4].last_error, /attempt 3: แปลงคำตอบไม่ได้/);
  assert.match(rows[5].last_error, /attempt 3: body/);
  // ไม่มีครั้งที่ 4
  assert.equal(hits.get(lines[1]), 3);
  assert.equal(hits.get(lines[0]), 3);
  assert.equal(hits.get(lines[4]), 3);
  assert.equal(hits.get(lines[2]), 1);
  // รอ 500 ms ระหว่าง attempt: 3 attempt × 200 ms + 2 × 500 ms ≈ 1.6 s
  assert.ok(elapsed >= 1600, `elapsed ${elapsed}`);
  // poison 500 → upstream ล่าสุดเป็น fail ตามนิยาม "คำขอล่าสุดล้มเหลว"
});

test("TC-G5-4 · ส่ง poison ซ้ำเป็นชุดใหม่ → รายการใหม่ ERROR · รายการเดิมไม่เปลี่ยน", async () => {
  const before0 = (await pool.query("SELECT id, status, attempts, finished_at FROM items WHERE text_raw LIKE '%poison%'")).rows;
  assert.equal(before0.length, 1);
  await submit(["[[pos:90]] poison ดีมาก"], false);
  await waitDone();
  const all = (await pool.query("SELECT id, status, attempts, finished_at FROM items WHERE text_raw LIKE '%poison%' ORDER BY id")).rows;
  assert.equal(all.length, 2);
  assert.deepEqual(all[0], before0[0]);
  assert.equal(all[1].status, "ERROR");
  assert.equal(all[1].attempts, 3);
});

test("TC-G6-1..4 · P = 199 → 200 รับ → 201 ได้ 429 Retry-After 60 → ด่วนรับ", async () => {
  await reset();
  await D.setPaused(true);
  for (let b = 0; b < 6; b++) assert.equal((await submit(range(1, 30, (i) => `p${b}-${i}`), false)).status, 201);
  assert.equal((await submit(range(1, 19, (i) => `q-${i}`), false)).status, 201);
  assert.equal(await D.countPending(pool), 199);
  const r200 = await submit(["หนึ่ง"], false);
  assert.equal(r200.status, 201);
  assert.equal(await D.countPending(pool), 200);
  const r201 = await submit(["สอง"], false);
  assert.equal(r201.status, 429);
  assert.equal(r201.headers["Retry-After"], "60");
  assert.equal(r201.body.retry_after, 60);
  assert.equal(r201.body.error, "ระบบเต็ม ส่งใหม่ในอีก 1 นาที");
  assert.equal((await pool.query("SELECT count(*)::int n FROM items WHERE text_raw = 'สอง'")).rows[0].n, 0);
  assert.equal((await pool.query("SELECT count(*)::int n FROM batches")).rows[0].n, 8, "429 ไม่บันทึก batch");
  const urg = await submit(range(1, 5, (i) => `ด่วน ${i}`), true);
  assert.equal(urg.status, 201);
  assert.equal(await D.countPending(pool), 200, "ชุดด่วนไม่นับใน P");
});

test("TC-G6-5 · P = 192 + 17 = 209 → 429 Retry-After 120 · 208 → 60", async () => {
  await reset();
  await D.setPaused(true);
  for (let b = 0; b < 6; b++) await submit(range(1, 30, (i) => `p${b}-${i}`), false);
  await submit(range(1, 12, (i) => `q-${i}`), false);
  assert.equal(await D.countPending(pool), 192);
  const r209 = await submit(range(1, 17, (i) => `r-${i}`), false);
  assert.equal(r209.status, 429);
  assert.equal(r209.headers["Retry-After"], "120");
  assert.equal(r209.body.error, "ระบบเต็ม ส่งใหม่ในอีก 2 นาที");
  const r208 = await submit(range(1, 16, (i) => `r-${i}`), false);
  assert.equal(r208.status, 429);
  assert.equal(r208.headers["Retry-After"], "60");
  assert.equal(await D.countPending(pool), 192);
});

test("G6 · ส่งพร้อมกัน 2 ชุดที่ P = 190 (ชุดละ 10) → รับได้ชุดเดียว (advisory lock)", async () => {
  await reset();
  await D.setPaused(true);
  for (let b = 0; b < 6; b++) await submit(range(1, 30, (i) => `p${b}-${i}`), false);
  await submit(range(1, 10, (i) => `q-${i}`), false);
  const rs = await Promise.all(range(1, 4, (k) => submit(range(1, 10, (i) => `c${k}-${i}`), false)));
  assert.deepEqual(rs.map((r) => r.status).sort(), [201, 429, 429, 429]);
  assert.equal(await D.countPending(pool), 200);
});

test("G1–G3 ผ่าน admitBatch → 400 ไม่บันทึก", async () => {
  await reset();
  const r31 = await submit(range(1, 31, (i) => `x${i}`), false);
  assert.equal(r31.status, 400);
  assert.equal(r31.body.rule, "G1");
  const r6 = await submit(range(1, 6, (i) => `x${i}`), true);
  assert.equal(r6.status, 400);
  assert.equal(r6.body.rule, "G3");
  const rEmpty = await submit(["ok", "   ", "ok"], false);
  assert.equal(rEmpty.status, 400);
  assert.deepEqual(rEmpty.body.lines, [2]);
  assert.equal((await pool.query("SELECT count(*)::int n FROM items")).rows[0].n, 0);
});

test("คืนรายการ PROCESSING ที่ค้างตอนเริ่ม process ใหม่ · คง seq เดิม", async () => {
  await handle.stop();
  handle = undefined;
  await reset();
  await D.setPaused(true);
  await submit(["ค้าง 1", "ค้าง 2"], false);
  const ids = (await pool.query("SELECT id FROM items ORDER BY id")).rows.map((r) => r.id);
  await pool.query("UPDATE items SET state='PROCESSING', seq=1, attempts=1 WHERE id=$1", [ids[0]]);
  await pool.query("UPDATE dispatcher_state SET next_seq = 2, paused = false");
  handle = D.startDispatcher();
  await waitDone();
  const rows = (await pool.query("SELECT id, seq, attempts, status FROM items ORDER BY id")).rows;
  assert.deepEqual(rows.map((r) => [r.seq, r.attempts, r.status]), [[1, 2, "OK"], [2, 1, "OK"]]);
  assert.equal((await D.dispatcherState()).next_seq, 3);
});

test("รายการ attempts = 3 ที่ค้าง → ERROR ทันที ไม่มีครั้งที่ 4", async () => {
  await handle.stop();
  handle = undefined;
  await reset();
  await D.setPaused(true);
  await submit(["ค้างครบ 3"], false);
  await pool.query("UPDATE items SET state='PROCESSING', seq=1, attempts=3");
  await pool.query("UPDATE dispatcher_state SET next_seq = 2, paused = false");
  handle = D.startDispatcher();
  await waitDone();
  const r = (await pool.query("SELECT attempts, status FROM items")).rows[0];
  assert.deepEqual([r.attempts, r.status], [3, "ERROR"]);
  assert.equal(hits.get("ค้างครบ 3") ?? 0, 0);
});

test("API key ผิด → 401 → attempt ล้มเหลว → ERROR", async () => {
  await reset();
  process.env.AI_API_KEY = "wrong";
  try {
    await submit(["คีย์ผิด"], false);
    await waitDone();
    const r = (await pool.query("SELECT attempts, status, last_error FROM items")).rows[0];
    assert.deepEqual([r.attempts, r.status], [3, "ERROR"]);
    assert.match(r.last_error, /HTTP 401/);
  } finally {
    process.env.AI_API_KEY = KEY;
  }
});

test("เชื่อมต่อไม่ได้ → attempt ล้มเหลว", async () => {
  const cfg = { baseUrl: "http://127.0.0.1:1", apiKey: KEY, model: "voc", systemPrompt: "x" };
  const o = await D.callModel(cfg, "hi");
  assert.equal(o.ok, false);
  assert.equal(o.httpStatus, 0);
  assert.match(o.error, /เชื่อมต่อไม่ได้/);
});

test("splitUpstreams · recordUpstreams (NGINX ลองซ้ำ)", async () => {
  await reset();
  assert.deepEqual(D.splitUpstreams("10.0.0.2:8000, 10.0.0.1:8000"), ["10.0.0.2:8000", "10.0.0.1:8000"]);
  await D.recordUpstreams(pool, "10.0.0.2:8000, 10.0.0.1:8000", 200);
  const ups = await D.upstreamRows();
  assert.deepEqual(ups.map((u) => [u.upstream, u.state, u.count]), [["10.0.0.1:8000", "up", 1], ["10.0.0.2:8000", "down", 1]]);
});
