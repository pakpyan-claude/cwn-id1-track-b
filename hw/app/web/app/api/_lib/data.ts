/**
 * B06 · ตรรกะข้อมูลของ API ทั้งหมด (route handler เรียกที่นี่ · หน้าเว็บฝั่งเซิร์ฟเวอร์เรียกตรงได้)
 *
 *   submitBatch()   POST /api/batches          G1 · G2 · G3 (rules.validateBatch) · G6 (advisory lock 6006)
 *   listResults()   GET  /api/results          G12 · ทีมตัวเอง / ทุกทีม · ใหม่อยู่บน · ไม่แบ่งหน้า
 *   getItem()       GET  /api/results/:id      ผลเดิม + ประวัติการแก้ (US-24)
 *   applyOverride() POST /api/results/:id/override  G8
 *   loadReport()    GET  /api/report           G9 · G10 · G11
 *   loadTelemetry() GET  /api/telemetry        ตัวนับเท่านั้น · ไม่ SELECT คอลัมน์ข้อความ
 *   buildStamp()    GET  /api/build            build-stamp
 *   resetAll() · setPaused()  API ทดสอบ
 */
import { readFileSync } from "node:fs";
import {
  checkPendingCap,
  reportRow,
  todayBangkok,
  validateBatch,
  validateOverride,
  visibleUnits,
  type ReportRow,
} from "../../../lib/rules";
import type { Session } from "./session";
import { Rollback, query, withTx, withTxOrRollback } from "./db";

export const UNITS = ["U1", "U2"] as const;
export const G6_LOCK_KEY = 6006;

// ───────────────────────────── ส่งชุด ─────────────────────────────

export type SubmitResult =
  | {
      ok: true;
      status: 201;
      batch_id: number;
      unit: string;
      urgent: boolean;
      count: number;
      created_at: string;
      items: { id: string; item_no: number }[];
    }
  | {
      ok: false;
      status: 400 | 429;
      error: string;
      rule: string;
      code?: string;
      lines?: number[];
      retry_after?: number;
    };

export async function submitBatch(session: Session, text: string | readonly string[], urgent: boolean): Promise<SubmitResult> {
  // G1 · G2 · G3 ก่อนแตะฐานข้อมูล
  const v = validateBatch(text, urgent);
  if (!v.ok) {
    return { ok: false, status: 400, error: v.error, rule: v.rule, code: v.code, ...(v.lines ? { lines: v.lines } : {}) };
  }
  const unit = session.unit;
  if (!unit) return { ok: false, status: 400, error: "บัญชีนี้ไม่มีทีม จึงส่งงานไม่ได้", rule: "G12" };
  const n = v.items.length;

  return withTxOrRollback<SubmitResult>(async (c) => {
    // G6 · ส่งชุดเข้าคิวทีละชุด กันนับ P ซ้อน (DESIGN §6)
    await c.query("SELECT pg_advisory_xact_lock($1)", [G6_LOCK_KEY]);
    if (!v.urgent) {
      const { rows } = await c.query<{ p: number }>(
        "SELECT count(*)::int AS p FROM items WHERE urgent = false AND state IN ('QUEUED','PROCESSING')",
      );
      const cap = checkPendingCap(rows[0].p, n, false);
      if (!cap.ok) {
        throw new Rollback<SubmitResult>({
          ok: false, status: 429, error: cap.error, rule: cap.rule, code: "PENDING_CAP", retry_after: cap.retryAfter,
        });
      }
    }
    const b = await c.query<{ id: number; created_at: Date }>(
      "INSERT INTO batches (user_id, unit, urgent) VALUES ($1, $2, $3) RETURNING id, created_at",
      [session.uid, unit, v.urgent],
    );
    const batch = b.rows[0];
    // ทุกรายการในชุดมี created_at เดียวกัน → Dispatcher เรียงต่อด้วย id (= ลำดับบรรทัด)
    const ins = await c.query<{ id: string; item_no: number }>(
      `INSERT INTO items (batch_id, item_no, text_raw, text_model, length_l, unit, urgent, state, created_at)
       SELECT $1, x.item_no, x.text_raw, x.text_model, x.length_l, $2, $3, 'QUEUED', $4
         FROM unnest($5::int[], $6::text[], $7::text[], $8::int[]) WITH ORDINALITY
              AS x(item_no, text_raw, text_model, length_l, ord)
        ORDER BY x.ord
       RETURNING id::text AS id, item_no`,
      [
        batch.id, unit, v.urgent, batch.created_at,
        v.items.map((i) => i.item_no),
        v.items.map((i) => i.text_raw),
        v.items.map((i) => i.text_model),
        v.items.map((i) => i.length_l),
      ],
    );
    return {
      ok: true, status: 201, batch_id: batch.id, unit, urgent: v.urgent, count: n,
      created_at: batch.created_at.toISOString(),
      items: ins.rows.sort((a, b2) => a.item_no - b2.item_no),
    };
  });
}

/** ชุดล่าสุดของผู้ใช้ (หรือทุกชุดที่เห็นได้) พร้อมตัวนับสถานะ */
export async function listBatches(session: Session, limit = 50) {
  const units = visibleUnits(session.role, session.unit);
  return query(
    `SELECT b.id AS batch_id, b.unit, b.urgent, b.created_at, u.username AS submitted_by,
            count(i.*)::int AS total,
            count(*) FILTER (WHERE i.state = 'DONE')::int AS done,
            count(*) FILTER (WHERE i.status = 'OK')::int AS ok,
            count(*) FILTER (WHERE i.status = 'WARN')::int AS warn,
            count(*) FILTER (WHERE i.status = 'ALERT')::int AS alert,
            count(*) FILTER (WHERE i.status = 'INVALID')::int AS invalid,
            count(*) FILTER (WHERE i.status = 'ERROR')::int AS error
       FROM batches b
       JOIN users u ON u.id = b.user_id
       LEFT JOIN items i ON i.batch_id = b.id
      WHERE ($1::text[] IS NULL OR b.unit = ANY($1::text[]))
      GROUP BY b.id, u.username
      ORDER BY b.created_at DESC, b.id DESC
      LIMIT $2`,
    [units, Math.max(1, Math.min(500, limit))],
  );
}

// ───────────────────────────── ผล ─────────────────────────────

export interface ResultRow {
  id: string;
  batch_id: number;
  /** data-item · ลำดับของข้อความในชุด เริ่มที่ 1 */
  item_no: number;
  unit: string;
  urgent: boolean;
  state: "QUEUED" | "PROCESSING" | "DONE";
  status: string | null;
  original_status: string | null;
  seq: number | null;
  attempts: number;
  upstream: string | null;
  request_id: string | null;
  label: string | null;
  conf_pct: number | null;
  /** ข้อความตามที่วาง (แสดงด้วย textContent เท่านั้น) */
  text: string;
  length_l: number;
  last_error: string | null;
  override_count: number;
  created_at: string;
  finished_at: string | null;
}

export interface ResultFilter {
  status?: string | null;
  batchId?: number | null;
  unit?: string | null;
}

const RESULT_COLS = `
  i.id::text AS id, i.batch_id, i.item_no, i.unit, i.urgent, i.state, i.status, i.original_status,
  i.seq, i.attempts, i.upstream, i.request_id, i.label, i.conf_pct, i.text_raw AS text, i.length_l,
  i.last_error, i.created_at, i.finished_at,
  (SELECT count(*)::int FROM overrides o WHERE o.item_id = i.id) AS override_count`;

function toResult(r: Record<string, unknown>): ResultRow {
  return {
    ...(r as unknown as ResultRow),
    created_at: (r.created_at as Date).toISOString(),
    finished_at: r.finished_at ? (r.finished_at as Date).toISOString() : null,
  };
}

/** G12: staff เห็นเฉพาะทีมตัวเอง · reviewer เห็นทุกทีม · คืน null เมื่อไม่มีสิทธิ์ */
export async function listResults(session: Session, f: ResultFilter = {}): Promise<ResultRow[] | null> {
  const units = visibleUnits(session.role, session.unit);
  if (units && units.length === 0) return null;
  const rows = await query(
    `SELECT ${RESULT_COLS}
       FROM items i
      WHERE ($1::text[] IS NULL OR i.unit = ANY($1::text[]))
        AND ($2::text IS NULL OR i.status = $2::text)
        AND ($3::int IS NULL OR i.batch_id = $3::int)
        AND ($4::text IS NULL OR i.unit = $4::text)
      ORDER BY i.created_at DESC, i.batch_id DESC, i.item_no ASC`,
    [units, f.status ?? null, f.batchId ?? null, f.unit ?? null],
  );
  return rows.map(toResult);
}

export interface OverrideRow {
  id: string;
  old_status: string;
  new_status: string;
  reason: string;
  reviewer: string;
  created_at: string;
}

export type ItemLookup =
  | { ok: true; item: ResultRow & { raw: unknown }; overrides: OverrideRow[] }
  | { ok: false; status: 403 | 404; error: string };

export async function getItem(session: Session, id: string): Promise<ItemLookup> {
  const rows = await query(`SELECT ${RESULT_COLS}, i.raw FROM items i WHERE i.id = $1::bigint`, [id]);
  if (rows.length === 0) return { ok: false, status: 404, error: "ไม่พบรายการ" };
  const units = visibleUnits(session.role, session.unit);
  if (units && !units.includes(String(rows[0].unit))) return { ok: false, status: 403, error: "ไม่มีสิทธิ์ดูรายการนี้" };
  const hist = await query(
    `SELECT o.id::text AS id, o.old_status, o.new_status, o.reason, u.username AS reviewer, o.created_at
       FROM overrides o JOIN users u ON u.id = o.reviewer_id
      WHERE o.item_id = $1::bigint ORDER BY o.created_at, o.id`,
    [id],
  );
  return {
    ok: true,
    item: { ...toResult(rows[0]), raw: rows[0].raw ?? null },
    overrides: hist.map((h) => ({ ...(h as unknown as OverrideRow), created_at: (h.created_at as Date).toISOString() })),
  };
}

// ───────────────────────────── แก้ผล (G8) ─────────────────────────────

export type OverrideResult =
  | { ok: true; item: ResultRow; override: OverrideRow }
  | { ok: false; status: 400 | 403 | 404; error: string };

export async function applyOverride(session: Session, id: string, newStatus: unknown, reason: unknown): Promise<OverrideResult> {
  // บทบาทก่อน: staff/admin ได้ 403 เสมอ ไม่ว่ารายการจะมีอยู่หรือไม่
  const pre = validateOverride({ role: session.role, oldStatus: "OK", newStatus: "OK", reason: "x".repeat(10) });
  if (!pre.ok && pre.http === 403) return { ok: false, status: 403, error: pre.error };

  return withTxOrRollback<OverrideResult>(async (c) => {
    const found = await c.query<{ state: string; status: string | null }>(
      "SELECT state, status FROM items WHERE id = $1::bigint FOR UPDATE",
      [id],
    );
    if (found.rows.length === 0) throw new Rollback<OverrideResult>({ ok: false, status: 404, error: "ไม่พบรายการ" });
    const cur = found.rows[0];
    const chk = validateOverride({
      role: session.role,
      oldStatus: cur.state === "DONE" ? cur.status : null,
      newStatus: typeof newStatus === "string" ? newStatus.trim().toUpperCase() : null,
      reason: typeof reason === "string" ? reason : null,
    });
    if (!chk.ok) throw new Rollback<OverrideResult>({ ok: false, status: chk.http, error: chk.error });

    await c.query("UPDATE items SET status = $2 WHERE id = $1::bigint", [id, chk.newStatus]);
    const o = await c.query(
      `INSERT INTO overrides (item_id, old_status, new_status, reason, reviewer_id)
       VALUES ($1::bigint, $2, $3, $4, $5)
       RETURNING id::text AS id, old_status, new_status, reason, created_at`,
      [id, cur.status, chk.newStatus, chk.reason, session.uid],
    );
    const item = await c.query(`SELECT ${RESULT_COLS} FROM items i WHERE i.id = $1::bigint`, [id]);
    const ov = o.rows[0];
    return {
      ok: true,
      item: toResult(item.rows[0]),
      override: { ...ov, reviewer: session.username, created_at: (ov.created_at as Date).toISOString() } as OverrideRow,
    };
  });
}

// ───────────────────────────── รายงาน (G9 · G10 · G11) ─────────────────────────────

/** YYYY-MM-DD ที่เป็นวันจริง · ไม่ส่ง → วันนี้ (Asia/Bangkok) · ผิดรูปแบบ → null */
export function parseReportDate(raw: string | null | undefined): string | null {
  if (raw == null || raw === "") return todayBangkok();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(raw)) return null;
  const d = new Date(`${raw}T00:00:00Z`);
  return Number.isFinite(d.getTime()) && d.toISOString().slice(0, 10) === raw ? raw : null;
}

/** 1 แถวต่อ 1 ทีม (U1 · U2 เสมอ) ของวันที่ส่งตามเวลา Asia/Bangkok · ใช้สถานะหลังแก้ */
export async function loadReport(date: string): Promise<ReportRow[]> {
  const rows = await query<{ unit: string; status: string; n: number }>(
    `SELECT unit, status, count(*)::int AS n
       FROM items
      WHERE state = 'DONE' AND status IS NOT NULL
        AND (created_at AT TIME ZONE 'Asia/Bangkok')::date = $1::date
      GROUP BY unit, status`,
    [date],
  );
  const units = new Set<string>(UNITS);
  for (const r of rows) units.add(r.unit);
  return [...units].sort().map((unit) => {
    const c = { ok: 0, warn: 0, alert: 0, invalid: 0, error: 0 };
    for (const r of rows) {
      if (r.unit !== unit) continue;
      const k = r.status.toLowerCase() as keyof typeof c;
      if (k in c) c[k] += r.n;
    }
    return reportRow(date, unit, c);
  });
}

// ───────────────────────────── telemetry (ไม่มีข้อความลูกค้า) ─────────────────────────────

export interface UpstreamRow {
  upstream: string;
  state: "up" | "down";
  count: number;
  last_result: "ok" | "fail" | null;
  last_ok_at: string | null;
  last_fail_at: string | null;
}

export interface Telemetry {
  /** telemetry-pending = ปกติที่ QUEUED + PROCESSING */
  pending: number;
  queue: { normal_queued: number; normal_processing: number; urgent_queued: number; urgent_processing: number; done: number };
  dispatcher: { paused: boolean; next_seq: number; urgent_streak: number };
  upstreams: UpstreamRow[];
  server_time: string;
}

export const UPSTREAM_STALE_SEC = 30;

export async function loadTelemetry(): Promise<Telemetry> {
  // อ่านเฉพาะตัวนับ · ไม่ SELECT text_raw / text_model / raw
  const [q] = await query<{
    nq: number; np: number; uq: number; up: number; done: number; now: Date;
  }>(
    `SELECT count(*) FILTER (WHERE urgent = false AND state = 'QUEUED')::int     AS nq,
            count(*) FILTER (WHERE urgent = false AND state = 'PROCESSING')::int AS np,
            count(*) FILTER (WHERE urgent = true  AND state = 'QUEUED')::int     AS uq,
            count(*) FILTER (WHERE urgent = true  AND state = 'PROCESSING')::int AS up,
            count(*) FILTER (WHERE state = 'DONE')::int                          AS done,
            now() AS now
       FROM items`,
  );
  const ds = await query<{ paused: boolean; next_seq: number; urgent_streak: number }>(
    "SELECT paused, next_seq, urgent_streak FROM dispatcher_state WHERE id = 1",
  );
  const ups = await query<{
    upstream: string; count: number; last_result: "ok" | "fail" | null; last_ok_at: Date | null; last_fail_at: Date | null; recent: boolean;
  }>(
    `SELECT upstream, count, last_result, last_ok_at, last_fail_at,
            COALESCE(last_ok_at >= now() - make_interval(secs => $1), false) AS recent
       FROM upstream_stats ORDER BY upstream`,
    [UPSTREAM_STALE_SEC],
  );
  const anyRecent = ups.some((u) => u.recent);
  return {
    pending: q.nq + q.np,
    queue: { normal_queued: q.nq, normal_processing: q.np, urgent_queued: q.uq, urgent_processing: q.up, done: q.done },
    dispatcher: ds[0] ?? { paused: false, next_seq: 1, urgent_streak: 0 },
    upstreams: ups.map((u) => ({
      upstream: u.upstream,
      // down: คำขอล่าสุดล้มเหลว หรือไม่มีคำตอบใน 30 วินาทีล่าสุดขณะที่ upstream อื่นมี
      state: u.last_result === "fail" || (anyRecent && !u.recent) ? "down" : "up",
      count: u.count,
      last_result: u.last_result,
      last_ok_at: u.last_ok_at ? u.last_ok_at.toISOString() : null,
      last_fail_at: u.last_fail_at ? u.last_fail_at.toISOString() : null,
    })),
    server_time: q.now.toISOString(),
  };
}

// ───────────────────────────── build-stamp ─────────────────────────────

export interface BuildStamp {
  student_tag: string;
  ai_mode: string;
  commit: string;
  utc: string;
  instance_id: string | null;
}

/** HEAD of a git dir without the git binary (docker-compose.yml mounts the repo's .git read-only at /repo-git). */
function readGitHead(dir: string): string {
  try {
    const head = readFileSync(`${dir}/HEAD`, "utf8").trim();
    if (!head.startsWith("ref:")) return head;
    const ref = head.slice(4).trim();
    try {
      return readFileSync(`${dir}/${ref}`, "utf8").trim();
    } catch {
      const line = readFileSync(`${dir}/packed-refs`, "utf8").split("\n").find((l) => l.trim().endsWith(` ${ref}`));
      return line ? line.split(" ")[0] : "";
    }
  } catch {
    return "";
  }
}

export function buildStamp(now: Date = new Date()): BuildStamp {
  const env = process.env;
  const fromEnv = [env.GIT_COMMIT, env.COMMIT_SHA, env.SOURCE_COMMIT, env.GITHUB_SHA].find((v) => v && v !== "unknown");
  const commit = fromEnv || readGitHead(env.GIT_DIR_MOUNT || "/repo-git") || "unknown";
  const aiMode = env.AI_MODE || "mock";
  return {
    student_tag: env.STUDENT_TAG || "hw-1b-m8nn37",
    ai_mode: aiMode,
    commit: commit === "unknown" ? commit : commit.slice(0, 7),
    utc: now.toISOString().replace(/\.\d{3}Z$/, "Z"),
    instance_id: aiMode === "mock" ? null : env.VAST_INSTANCE_ID || env.INSTANCE_ID || null,
  };
}

// ───────────────────────────── API ทดสอบ ─────────────────────────────

/**
 * ลบ items · batches · overrides · upstream_stats · mock_attempts คงบัญชี · paused=false · next_seq=1 · urgent_streak=0
 * ไม่ RESTART IDENTITY ของ items: worker ที่ยังถือรายการเก่าค้างอยู่จะได้ไม่เขียนทับรายการใหม่ที่ได้ id ซ้ำ
 */
export async function resetAll(): Promise<{ paused: boolean; next_seq: number; urgent_streak: number }> {
  // workers lock dispatcher_state before items; take the locks in the same order so a reset cannot deadlock
  return withTx(async (c) => {
    await c.query("INSERT INTO dispatcher_state (id, paused, next_seq, urgent_streak) VALUES (1, false, 1, 0) ON CONFLICT (id) DO NOTHING");
    await c.query("SELECT 1 FROM dispatcher_state WHERE id = 1 FOR UPDATE");
    await c.query("TRUNCATE overrides, items, batches, upstream_stats, mock_attempts");
    const r = await c.query<{ paused: boolean; next_seq: number; urgent_streak: number }>(
      `INSERT INTO dispatcher_state (id, paused, next_seq, urgent_streak) VALUES (1, false, 1, 0)
       ON CONFLICT (id) DO UPDATE SET paused = false, next_seq = 1, urgent_streak = 0
       RETURNING paused, next_seq, urgent_streak`,
    );
    return r.rows[0];
  });
}

export async function setPaused(paused: boolean): Promise<{ paused: boolean; next_seq: number; urgent_streak: number }> {
  const r = await query<{ paused: boolean; next_seq: number; urgent_streak: number }>(
    `INSERT INTO dispatcher_state (id, paused) VALUES (1, $1)
     ON CONFLICT (id) DO UPDATE SET paused = EXCLUDED.paused
     RETURNING paused, next_seq, urgent_streak`,
    [paused],
  );
  return r[0];
}
