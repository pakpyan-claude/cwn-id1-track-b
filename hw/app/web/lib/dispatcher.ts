/**
 * VoiceOfCustomer · Outbox Dispatcher (G4 · G5) + การรับชุดเข้าคิว (G6)
 *
 * อ้างอิง: hw/docs/DESIGN.md §5 (contract กับ NGINX) · §6 (Outbox · G4 · G5 · G6)
 *          hw/docs/REQUIREMENTS.md FR-05 · FR-06 · FR-07 · BR-G4 · BR-G5 · BR-G6
 *          hw/docs/TEST-DATA.md หัวข้อ 3 (TC-G4-*) · 4 (TC-G5-*) · 5 (TC-G6-*)
 *
 * กติกาทั้งหมด (ลำดับ 4:1 · ลองซ้ำ · สูตร Retry-After · การแปลงคำตอบ · R1–R4/G7) มาจาก
 * ./rules.ts ไฟล์นี้ทำเฉพาะส่วนฐานข้อมูล/เครือข่าย:
 *
 *   admitBatch()       API ส่งชุด: G1–G3 (validateBatch) → advisory lock → นับ P → G6 → INSERT
 *   claimNext()        หยิบรายการถัดไปตาม G4 ใน transaction ที่ล็อก dispatcher_state
 *                      + `FOR UPDATE SKIP LOCKED` · ตั้ง PROCESSING · ให้ seq ครั้งแรก
 *   processItem()      ส่งไป NGINX ไม่เกิน 3 attempt (G5) · บันทึก raw/label/conf_pct/สถานะ
 *   startDispatcher()  worker 8 ตัวใน process ของ web (idempotent ต่อ process)
 *   setPaused()        หยุด/เปิด Dispatcher (POST /api/test/dispatcher)
 *
 * เขียนเฉพาะไวยากรณ์ TypeScript ที่ตัดชนิดทิ้งได้ (เหมือน rules.ts) · ใช้ไลบรารี `pg`
 * ไม่ log ข้อความลูกค้า (log เฉพาะ id ของรายการและสาเหตุ)
 */

import { readFile } from "node:fs/promises";
import { Pool } from "pg";
import type { PoolClient, QueryResult } from "pg";
import {
  ATTEMPT_TIMEOUT_MS,
  MAX_ATTEMPTS,
  RETRY_DELAY_MS,
  canRetry,
  checkPendingCap,
  isAttemptSuccess,
  isTimeout,
  parseCompletion,
  pickNextGroup,
  statusOf,
  validateBatch,
} from "./rules";
import type { Answer, BatchItem, RawAnswer, Status } from "./rules";

// ───────────────────────────── ค่าคงที่ ─────────────────────────────

/** จำนวน worker ต่อ process (DESIGN §1) */
export const WORKER_COUNT = 8;
/** paused = true → COMMIT แล้วรอ 200 ms (DESIGN §6 G4) */
export const PAUSE_POLL_MS = 200;
/** คิวว่าง → รอก่อนดูใหม่ · admitBatch()/setPaused() ปลุก worker ทันทีอยู่แล้ว */
export const IDLE_POLL_MS = 250;
/** worker เจอข้อผิดพลาดของฐานข้อมูล → พักก่อนลองใหม่ */
export const ERROR_BACKOFF_MS = 1000;
/** advisory lock ของการรับชุด (DESIGN §6 G6) */
export const ADMIT_LOCK_KEY = 6006;
/**
 * BR-G5 วัดเวลาเป็นวินาที: ตอบใน 60 วินาที → สำเร็จ · 61 วินาที → timeout
 * จึงตัดสินด้วย isTimeout(วินาทีเต็มที่ผ่านไป × 1000) และตั้ง AbortController ไว้ที่
 * วินาทีแรกที่ถือว่าเกิน (61.000 s) · คำตอบที่มาถึงก่อนนั้นใช้ได้
 */
export const ABORT_AFTER_MS = ATTEMPT_TIMEOUT_MS + 1000;

/** system prompt สำรอง = ข้อความเดียวกับ ai/train/prepare_data.py (PROMPT) ที่เขียน results/train/prompt.md */
export const DEFAULT_SYSTEM_PROMPT =
  "จัดประเภทข้อความลูกค้าภาษาไทยเป็น pos (เชิงบวก), neu (กลาง), neg (เชิงลบ) หรือ q (คำถาม) " +
  "พิจารณาเฉพาะข้อความที่ให้มา ห้ามแต่งข้อมูลเพิ่ม ตอบเป็น JSON เท่านั้น ตามรูปแบบ " +
  '{"label": "neg"} โดย label ต้องเป็นหนึ่งใน pos, neu, neg, q.';

// ───────────────────────────── สภาพแวดล้อมและ connection pool ─────────────────────────────

function env(name: string): string | undefined {
  return typeof process !== "undefined" && process.env ? process.env[name] : undefined;
}

/** client ใด ๆ ที่มี query() ของ pg (Pool หรือ PoolClient) */
export interface Queryable {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  query(text: string, values?: any[]): Promise<QueryResult>;
}

type DispatcherGlobal = {
  __vocDispatcherPool?: Pool;
  __vocDispatcher?: DispatcherHandle;
  __vocSystemPrompt?: string;
};
const G = globalThis as unknown as DispatcherGlobal;

/**
 * pool กลางของ Dispatcher · ใช้ร่วมกับโมดูลอื่นได้ด้วย setPool() · เก็บบน globalThis
 * เพื่อให้ hot reload ของ Next.js และ route หลายตัวใช้ pool เดียวกันใน process เดียว
 */
export function getPool(): Pool {
  if (!G.__vocDispatcherPool) {
    const connectionString = env("DATABASE_URL");
    if (!connectionString) throw new Error("DATABASE_URL ไม่ได้ตั้งค่า");
    // worker 8 ตัวถือ connection เฉพาะตอนคุยกับฐานข้อมูล (ไม่ถือระหว่างรอ NGINX) + เผื่อ API
    const pool = new Pool({ connectionString, max: WORKER_COUNT + 8 });
    pool.on("error", (e: Error) => console.error("[dispatcher] pg pool error:", e.message));
    G.__vocDispatcherPool = pool;
  }
  return G.__vocDispatcherPool;
}

/** ใช้ pool ที่โมดูลอื่นสร้างไว้แล้ว (เรียกก่อน startDispatcher()/admitBatch()) */
export function setPool(pool: Pool): void {
  G.__vocDispatcherPool = pool;
}

async function inTransaction<T>(pool: Pool, fn: (c: PoolClient) => Promise<T>): Promise<T> {
  const client = await pool.connect();
  try {
    await client.query("BEGIN");
    const out = await fn(client);
    await client.query("COMMIT");
    return out;
  } catch (e) {
    try {
      await client.query("ROLLBACK");
    } catch {
      /* connection เสียแล้ว — ปล่อยให้ release ทิ้ง */
    }
    throw e;
  } finally {
    client.release();
  }
}

// ───────────────────────────── G6 · รับชุดเข้าคิว (admitBatch) ─────────────────────────────

/** P = รายการปกติที่ QUEUED + PROCESSING ทั้งระบบ (ใช้ได้ทั้งใน admitBatch และ /telemetry) */
export async function countPending(db: Queryable): Promise<number> {
  const r = await db.query(
    "SELECT count(*)::int AS p FROM items WHERE urgent = false AND state IN ('QUEUED', 'PROCESSING')",
  );
  return r.rows[0].p as number;
}

export interface AdmitInput {
  userId: number;
  /** หน่วยงานของผู้ส่ง (U1 | U2) */
  unit: string;
  urgent: boolean;
  /** ข้อความดิบจาก submit-text หรือบรรทัดที่แยกแล้ว · ตรวจ G1–G3 ด้วย validateBatch() */
  text?: string | readonly string[];
  /** หรือรายการที่ผ่าน validateBatch() มาแล้ว (ข้ามการตรวจ G1–G3) */
  items?: readonly BatchItem[];
}

export interface AdmitOptions {
  pool?: Pool;
  /** ส่งต่อให้ validateBatch() (ค่าตั้งต้นตาม AI_MODE) */
  mock?: boolean;
}

/** ผลที่ route ส่งต่อได้ตรง ๆ: NextResponse.json(r.body, { status: r.status, headers: r.headers }) */
export type AdmitResult =
  | {
      ok: true;
      status: 201;
      headers: Record<string, string>;
      body: {
        ok: true;
        batch_id: number;
        n: number;
        urgent: boolean;
        items: { id: number; item_no: number }[];
      };
    }
  | {
      ok: false;
      status: 400 | 403 | 429;
      headers: Record<string, string>;
      body: {
        ok: false;
        rule?: string;
        code?: string;
        error: string;
        lines?: number[];
        retry_after?: number;
      };
    };

const UNITS = new Set(["U1", "U2"]);
const ITEM_COLS = 9;

/**
 * API ส่งชุด (FR-03 · DESIGN §3 · §6):
 *   G1 · G2 · G3 (400) → BEGIN · pg_advisory_xact_lock(6006) · นับ P
 *   ชุดปกติและ P + n > 200 → ROLLBACK · 429 + Retry-After = max(60, ⌈(P + n − 200) ÷ 8⌉ × 60)
 *   ผ่าน → INSERT batch + items (QUEUED) · COMMIT · 201
 * ปฏิเสธด้วยกติกาใดก็ไม่มีแถวใดถูกบันทึก · สิทธิ์ของผู้ใช้ (G12) ตรวจที่ route ก่อนเรียก
 * created_at ของชุดใช้ clock_timestamp() หลังได้ lock จึงเรียงตามลำดับที่รับจริง (G4)
 */
export async function admitBatch(input: AdmitInput, opts: AdmitOptions = {}): Promise<AdmitResult> {
  const urgent = Boolean(input.urgent);

  let items: readonly BatchItem[];
  if (input.items) {
    items = input.items;
  } else {
    const v = validateBatch(input.text ?? "", urgent, { mock: opts.mock });
    if (!v.ok) {
      return {
        ok: false, status: 400, headers: {},
        body: { ok: false, rule: v.rule, code: v.code, error: v.error, lines: v.lines },
      };
    }
    items = v.items;
  }
  if (!UNITS.has(input.unit)) {
    return {
      ok: false, status: 403, headers: {},
      body: { ok: false, rule: "G12", error: "บัญชีนี้ไม่มีหน่วยงานสำหรับส่งงาน" },
    };
  }
  const n = items.length;
  const pool = opts.pool ?? getPool();

  const result = await inTransaction(pool, async (c): Promise<AdmitResult> => {
    await c.query("SELECT pg_advisory_xact_lock($1)", [ADMIT_LOCK_KEY]);
    // ชุดด่วนข้ามการตรวจ G6 จึงไม่ต้องนับ P
    const P = urgent ? 0 : await countPending(c);
    const cap = checkPendingCap(P, n, urgent);
    if (!cap.ok) {
      return {
        ok: false, status: 429,
        headers: { "Retry-After": String(cap.retryAfter) },
        body: { ok: false, rule: cap.rule, error: cap.error, retry_after: cap.retryAfter },
      };
    }

    const b = await c.query(
      `INSERT INTO batches (user_id, unit, urgent, created_at)
       VALUES ($1, $2, $3, clock_timestamp())
       RETURNING id, created_at::text AS created_at`,
      [input.userId, input.unit, urgent],
    );
    const batchId = b.rows[0].id as number;
    // ส่งต่อเป็นข้อความเพื่อคงความละเอียดระดับไมโครวินาที (Date ของ JS ละเอียดแค่มิลลิวินาที)
    const createdAt = b.rows[0].created_at as string;

    // VALUES เรียงตาม item_no → id (identity) เรียงตามบรรทัด · ใช้เรียงในกลุ่มเดียวกัน (G4)
    const params: unknown[] = [];
    const tuples: string[] = [];
    for (const it of items) {
      const k = params.length;
      tuples.push(
        `(${Array.from({ length: ITEM_COLS }, (_, j) => `$${k + j + 1}`).join(", ")}::timestamptz)`,
      );
      params.push(
        batchId, it.item_no, it.text_raw, it.text_model, it.length_l,
        input.unit, urgent, "QUEUED", createdAt,
      );
    }
    const ins = await c.query(
      `INSERT INTO items (batch_id, item_no, text_raw, text_model, length_l, unit, urgent, state, created_at)
       VALUES ${tuples.join(", ")}
       RETURNING id, item_no`,
      params,
    );
    const rows = (ins.rows as { id: string | number; item_no: number }[])
      .map((r) => ({ id: Number(r.id), item_no: r.item_no }))
      .sort((a, b2) => a.item_no - b2.item_no);
    return {
      ok: true, status: 201, headers: {},
      body: { ok: true, batch_id: batchId, n, urgent, items: rows },
    };
  });

  if (result.ok) wakeDispatcher();
  return result;
}

// ───────────────────────────── G4 · หยิบรายการถัดไป ─────────────────────────────

export interface ClaimedItem {
  id: number;
  seq: number;
  urgent: boolean;
  text_model: string;
  length_l: number;
  attempts: number;
}

export type ClaimResult =
  | { kind: "item"; item: ClaimedItem }
  | { kind: "paused" }
  | { kind: "idle" };

/**
 * หยิบ 1 รายการตาม G4 (DESIGN §6) · ทุก worker เรียกฟังก์ชันนี้ · การเลือกเกิดใน transaction
 * ที่ล็อกแถว dispatcher_state (FOR UPDATE) จึงเกิดทีละครั้งทั้งระบบ และ seq เรียงตามการหยิบจริง
 *   มีด่วน และ (urgent_streak < 4 หรือไม่มีปกติรอ) → ด่วน · urgent_streak + 1 (เพดาน 4)
 *   ไม่เช่นนั้น ถ้ามีปกติ                          → ปกติ · urgent_streak = 0
 * แถว items ล็อกด้วย FOR UPDATE SKIP LOCKED · seq ให้ครั้งแรกที่หยิบเท่านั้น
 * (รายการที่คืนคิวตอนเริ่ม process ใหม่ คง seq เดิมและไม่กินเลข next_seq)
 */
export async function claimNext(pool: Pool = getPool()): Promise<ClaimResult> {
  return inTransaction(pool, async (c): Promise<ClaimResult> => {
    const st = await c.query(
      "SELECT paused, next_seq, urgent_streak FROM dispatcher_state WHERE id = 1 FOR UPDATE",
    );
    if (st.rowCount === 0) {
      // ตาราง seed แถวไว้แล้ว · กันกรณีถูกลบ
      await c.query("INSERT INTO dispatcher_state (id) VALUES (1) ON CONFLICT (id) DO NOTHING");
      return { kind: "idle" };
    }
    const state = st.rows[0] as { paused: boolean; next_seq: number; urgent_streak: number };
    if (state.paused) return { kind: "paused" };

    const ex = await c.query(
      `SELECT EXISTS (SELECT 1 FROM items WHERE state = 'QUEUED' AND urgent = true)  AS has_urgent,
              EXISTS (SELECT 1 FROM items WHERE state = 'QUEUED' AND urgent = false) AS has_normal`,
    );
    const decision = pickNextGroup({
      hasUrgent: ex.rows[0].has_urgent as boolean,
      hasNormal: ex.rows[0].has_normal as boolean,
      urgentStreak: state.urgent_streak,
    });
    if (decision.group === null) return { kind: "idle" };
    const urgent = decision.group === "urgent";

    const pick = await c.query(
      `SELECT id, seq FROM items
        WHERE state = 'QUEUED' AND urgent = $1
        ORDER BY created_at, id
        LIMIT 1
        FOR UPDATE SKIP LOCKED`,
      [urgent],
    );
    if (pick.rowCount === 0) return { kind: "idle" }; // ไม่ควรเกิด: การหยิบถูกล็อกให้เกิดทีละครั้ง

    const id = Number(pick.rows[0].id);
    const firstPick = pick.rows[0].seq == null;
    const seq = firstPick ? state.next_seq : (pick.rows[0].seq as number);
    const upd = await c.query(
      `UPDATE items SET state = 'PROCESSING', seq = $2
        WHERE id = $1
        RETURNING id, seq, urgent, text_model, length_l, attempts`,
      [id, seq],
    );
    await c.query(
      "UPDATE dispatcher_state SET next_seq = next_seq + $1, urgent_streak = $2 WHERE id = 1",
      [firstPick ? 1 : 0, decision.urgentStreak],
    );
    const r = upd.rows[0];
    return {
      kind: "item",
      item: {
        id: Number(r.id),
        seq: r.seq as number,
        urgent: r.urgent as boolean,
        text_model: r.text_model as string,
        length_l: r.length_l as number,
        attempts: r.attempts as number,
      },
    };
  });
}

// ───────────────────────────── การเรียก NGINX (1 attempt) ─────────────────────────────

export interface AiConfig {
  baseUrl: string;
  apiKey: string;
  model: string;
  systemPrompt: string;
}

/**
 * system prompt ตาม results/train/prompt.md (FR-06) · ลำดับ:
 * SYSTEM_PROMPT → ไฟล์ SYSTEM_PROMPT_FILE → results/train/prompt.md (หลายตำแหน่ง) → DEFAULT_SYSTEM_PROMPT
 */
export async function loadSystemPrompt(): Promise<string> {
  if (G.__vocSystemPrompt) return G.__vocSystemPrompt;
  let prompt = env("SYSTEM_PROMPT")?.trim() || "";
  if (!prompt) {
    const candidates = [
      env("SYSTEM_PROMPT_FILE"),
      "results/train/prompt.md",
      "../results/train/prompt.md",
      "/app/results/train/prompt.md",
    ].filter((p): p is string => Boolean(p));
    for (const p of candidates) {
      try {
        const t = (await readFile(p, "utf8")).trim();
        if (t) {
          prompt = t;
          break;
        }
      } catch {
        /* ลองตำแหน่งถัดไป */
      }
    }
  }
  G.__vocSystemPrompt = prompt || DEFAULT_SYSTEM_PROMPT;
  return G.__vocSystemPrompt;
}

export async function aiConfig(): Promise<AiConfig> {
  return {
    baseUrl: (env("AI_BASE_URL") || "http://nginx:8080").replace(/\/+$/, ""),
    apiKey: env("AI_API_KEY") || "",
    model: env("AI_MODEL") || "voc",
    systemPrompt: await loadSystemPrompt(),
  };
}

/** คำขอตาม DESIGN §5 · ข้อความไปตามที่บันทึกใน text_model (โหมดจำลองคงส่วนนำให้ mock อ่าน) */
export function buildRequestBody(cfg: AiConfig, text: string): Record<string, unknown> {
  return {
    model: cfg.model,
    messages: [
      { role: "system", content: cfg.systemPrompt },
      { role: "user", content: text },
    ],
    temperature: 0,
    max_tokens: 16,
    logprobs: true,
    top_logprobs: 1,
    stream: false,
  };
}

export interface AttemptOutcome {
  ok: boolean;
  /** HTTP status ที่ได้ · 0 = ไม่ได้คำตอบ (เชื่อมต่อไม่ได้ / timeout) */
  httpStatus: number;
  /** header X-Upstream ตามที่ได้รับ (อาจมีหลายค่าคั่นจุลภาค) */
  upstream: string | null;
  requestId: string | null;
  answer: Answer | null;
  raw: Partial<RawAnswer> | null;
  error: string | null;
  elapsedMs: number;
}

function shortError(e: unknown): string {
  const err = e as { name?: string; message?: string; cause?: { code?: string; message?: string } };
  const code = err?.cause?.code || err?.cause?.message || err?.message || String(e);
  return String(code).slice(0, 200);
}

/** 1 attempt: POST /v1/chat/completions · สำเร็จ = HTTP 200 และแปลง answer ได้ (G5) */
export async function callModel(cfg: AiConfig, text: string): Promise<AttemptOutcome> {
  const started = Date.now();
  const ac = new AbortController();
  const timer = setTimeout(() => ac.abort(), ABORT_AFTER_MS);
  let httpStatus = 0;
  let upstream: string | null = null;
  let requestId: string | null = null;
  const fail = (error: string, raw: Partial<RawAnswer> | null = null): AttemptOutcome => ({
    ok: false, httpStatus, upstream, requestId, answer: null, raw, error,
    elapsedMs: Date.now() - started,
  });
  try {
    let res: Response;
    let bodyText: string;
    try {
      res = await fetch(`${cfg.baseUrl}/v1/chat/completions`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${cfg.apiKey}`,
          "Content-Type": "application/json",
          Accept: "application/json",
        },
        body: JSON.stringify(buildRequestBody(cfg, text)),
        signal: ac.signal,
      });
      httpStatus = res.status;
      upstream = res.headers.get("x-upstream");
      requestId = res.headers.get("x-request-id");
      bodyText = await res.text(); // อยู่ใต้ AbortController เดียวกัน
    } catch (e) {
      if (ac.signal.aborted) return fail(`timeout: เกิน ${ATTEMPT_TIMEOUT_MS / 1000} วินาที`);
      return fail(`เชื่อมต่อไม่ได้: ${shortError(e)}`);
    }

    const elapsed = Date.now() - started;
    if (isTimeout(Math.floor(elapsed / 1000) * 1000)) {
      return fail(`timeout: เกิน ${ATTEMPT_TIMEOUT_MS / 1000} วินาที`);
    }
    if (httpStatus !== 200) return fail(`HTTP ${httpStatus}`);

    let body: unknown;
    try {
      body = JSON.parse(bodyText);
    } catch {
      return fail("body ของคำตอบไม่ใช่ JSON");
    }
    const parsed = parseCompletion(body);
    if (!parsed.ok || !isAttemptSuccess(httpStatus, parsed)) {
      // ข้อความคำตอบแปลงเป็น JSON ไม่ได้ / ไม่มี label / ไม่มี logprobs → attempt ล้มเหลว (G5)
      return fail(`แปลงคำตอบไม่ได้: ${parsed.ok ? "" : parsed.error}`, parsed.raw);
    }
    return {
      ok: true, httpStatus, upstream, requestId, answer: parsed.answer, raw: parsed.raw,
      error: null, elapsedMs: elapsed,
    };
  } finally {
    clearTimeout(timer);
  }
}

// ───────────────────────────── upstream_stats ─────────────────────────────

/** "a:8000, b:8000" → ["a:8000", "b:8000"] (NGINX ลองซ้ำ = หลายค่า) */
export function splitUpstreams(header: string | null | undefined): string[] {
  if (!header) return [];
  return header
    .split(/[,\s]+/)
    .map((s) => s.trim())
    // only host:port peers: when no server is up NGINX reports the group name (mock_ai), which is not a server
    .filter((s) => /^[^\s:]+:\d+$/.test(s));
}

/**
 * อัปเดต upstream_stats จาก X-Upstream (DESIGN §6 G5):
 * ทุกค่าก่อนตัวสุดท้าย = NGINX ส่งไปแล้วล้มเหลวจึงย้าย → fail
 * ตัวสุดท้าย = ผู้ตอบคำขอนี้ → ok เมื่อ HTTP 200 · ไม่เช่นนั้น fail
 * ไม่มี header (เชื่อมต่อ NGINX ไม่ได้ / timeout) → ไม่รู้ว่าไป upstream ใด จึงไม่อัปเดต
 */
export async function recordUpstreams(db: Queryable, header: string | null, httpStatus: number): Promise<void> {
  const ups = splitUpstreams(header);
  for (let i = 0; i < ups.length; i++) {
    const ok = i === ups.length - 1 && httpStatus === 200;
    await db.query(
      `INSERT INTO upstream_stats (upstream, count, last_result, last_ok_at, last_fail_at)
       VALUES ($1, 1, $2, CASE WHEN $3 THEN now() END, CASE WHEN $3 THEN NULL ELSE now() END)
       ON CONFLICT (upstream) DO UPDATE SET
         count        = upstream_stats.count + 1,
         last_result  = EXCLUDED.last_result,
         last_ok_at   = COALESCE(EXCLUDED.last_ok_at, upstream_stats.last_ok_at),
         last_fail_at = COALESCE(EXCLUDED.last_fail_at, upstream_stats.last_fail_at)`,
      [ups[i], ok ? "ok" : "fail", ok],
    );
  }
}

export interface UpstreamRow {
  upstream: string;
  count: number;
  state: "up" | "down";
  last_result: "ok" | "fail" | null;
  last_ok_at: Date | null;
  last_fail_at: Date | null;
}

/**
 * แถวของ upstream-row ใน /telemetry (DESIGN §7.4): down เมื่อคำขอล่าสุดไป upstream นั้นล้มเหลว
 * หรือไม่มีคำตอบจาก upstream นั้นใน 30 วินาทีล่าสุดขณะที่ upstream อื่นมี · อ่านเฉพาะตัวนับ
 */
export async function upstreamRows(db: Queryable = getPool()): Promise<UpstreamRow[]> {
  const r = await db.query(
    `SELECT upstream, count, last_result, last_ok_at, last_fail_at,
            (last_ok_at IS NOT NULL AND last_ok_at > now() - interval '30 seconds') AS recent_ok
       FROM upstream_stats ORDER BY upstream`,
  );
  const rows = r.rows as (Omit<UpstreamRow, "state"> & { recent_ok: boolean })[];
  const anyRecent = rows.some((x) => x.recent_ok);
  return rows.map(({ recent_ok, ...x }) => ({
    ...x,
    state: x.last_result === "fail" || (anyRecent && !recent_ok) ? "down" : "up",
  }));
}

// ───────────────────────────── G5 · ประมวลผล 1 รายการ ─────────────────────────────

export interface ProcessOptions {
  pool?: Pool;
  config?: AiConfig;
  /** แทนการเรียก NGINX จริง (unit test) */
  call?: (cfg: AiConfig, text: string) => Promise<AttemptOutcome>;
  retryDelayMs?: number;
}

const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

/**
 * G5 (DESIGN §6): รายการอยู่ PROCESSING ตลอดทุก attempt (ยังนับใน P)
 *   attempts += 1 บันทึกก่อนส่ง → เรียก NGINX (60 วินาที)
 *   สำเร็จ → บันทึก raw · label · conf_pct · สถานะ R1–R4/G7 · DONE
 *   ไม่สำเร็จและ attempts < 3 → รอ 500 ms แล้วส่งใหม่
 *   ไม่สำเร็จและ attempts = 3 → ERROR (answer = null) · ไม่มี attempt ที่ 4
 * คืนสถานะสุดท้ายของรายการ
 */
export async function processItem(item: ClaimedItem, opts: ProcessOptions = {}): Promise<Status> {
  const pool = opts.pool ?? getPool();
  const cfg = opts.config ?? (await aiConfig());
  const call = opts.call ?? callModel;
  const retryDelay = opts.retryDelayMs ?? RETRY_DELAY_MS;

  let attempts = Math.max(0, item.attempts | 0);
  let last: AttemptOutcome | null = null;

  while (attempts < MAX_ATTEMPTS) {
    attempts += 1;
    // บันทึก attempts ก่อนส่ง · state = PROCESSING กันรายการที่ถูก reset ไปแล้ว
    const mark = await pool.query(
      "UPDATE items SET attempts = $2 WHERE id = $1 AND state = 'PROCESSING'",
      [item.id, attempts],
    );
    if (mark.rowCount === 0) return "ERROR"; // รายการถูกลบ (POST /api/test/reset) ระหว่างทำ

    last = await call(cfg, item.text_model);
    try {
      await recordUpstreams(pool, last.upstream, last.httpStatus);
    } catch (e) {
      console.error(`[dispatcher] upstream_stats item=${item.id}:`, shortError(e));
    }

    if (last.ok && last.answer) {
      const status = statusOf(last.answer, item.length_l);
      await pool.query(
        `UPDATE items SET state = 'DONE', status = $2, original_status = COALESCE(original_status, $2),
                raw = $3::jsonb, label = $4, conf_pct = $5, upstream = $6, request_id = $7,
                last_error = NULL, finished_at = now()
          WHERE id = $1 AND state = 'PROCESSING'`,
        [
          item.id, status, JSON.stringify(last.raw), last.answer.label, last.answer.conf_pct,
          last.upstream, last.requestId,
        ],
      );
      return status;
    }

    await pool.query(
      `UPDATE items SET last_error = $2, upstream = COALESCE($3, upstream), request_id = COALESCE($4, request_id)
        WHERE id = $1 AND state = 'PROCESSING'`,
      [item.id, `attempt ${attempts}: ${last.error ?? "ไม่สำเร็จ"}`, last.upstream, last.requestId],
    );
    if (canRetry(attempts)) await sleep(retryDelay);
  }

  // ครบ 3 attempt ยังไม่สำเร็จ → ERROR (statusOf(null) = ERROR) · answer = null
  const status = statusOf(null, item.length_l);
  await pool.query(
    `UPDATE items SET state = 'DONE', status = $2, original_status = COALESCE(original_status, $2),
            raw = $3::jsonb, label = NULL, conf_pct = NULL, finished_at = now()
      WHERE id = $1 AND state = 'PROCESSING'`,
    [item.id, status, last?.raw ? JSON.stringify(last.raw) : null],
  );
  return status;
}

// ───────────────────────────── worker 8 ตัว ─────────────────────────────

export interface DispatcherHandle {
  workers: number;
  /** หยุด worker ทุกตัวหลังรายการที่กำลังทำเสร็จ */
  stop(): Promise<void>;
  wake(): void;
  stats(): { claimed: number; inFlight: number; maxInFlight: number };
}

export interface StartOptions extends ProcessOptions {
  workers?: number;
  /** คืนรายการ PROCESSING ที่ค้างจาก process ก่อน (ไม่มีใครทำต่อแล้ว) กลับเข้าคิว · ค่าตั้งต้น true */
  recoverStale?: boolean;
  idlePollMs?: number;
  pausePollMs?: number;
}

/**
 * เริ่ม worker (ค่าตั้งต้น 8 ตัว) ใน process ของ web · เรียกซ้ำได้ (คืน handle เดิม)
 * เรียกจาก instrumentation.ts register() หรือ route ใดก็ได้ · admitBatch()/setPaused() เรียกให้เองถ้ายังไม่เริ่ม
 * ปิดได้ด้วย DISPATCHER_AUTOSTART=0 (ยังเรียก startDispatcher() ตรง ๆ ได้)
 */
export function startDispatcher(opts: StartOptions = {}): DispatcherHandle {
  if (G.__vocDispatcher) return G.__vocDispatcher;

  const pool = opts.pool ?? getPool();
  const workers = opts.workers ?? (Number(env("DISPATCHER_WORKERS")) || WORKER_COUNT);
  const idlePoll = opts.idlePollMs ?? IDLE_POLL_MS;
  const pausePoll = opts.pausePollMs ?? PAUSE_POLL_MS;
  let stopped = false;
  let claimed = 0;
  let inFlight = 0;
  let maxInFlight = 0;
  let waiters: (() => void)[] = [];

  const wake = () => {
    const w = waiters;
    waiters = [];
    for (const f of w) f();
  };
  const nap = (ms: number) =>
    new Promise<void>((resolve) => {
      const done = () => {
        clearTimeout(t);
        resolve();
      };
      const t = setTimeout(() => {
        waiters = waiters.filter((f) => f !== done);
        resolve();
      }, ms);
      waiters.push(done);
    });

  const ready = (async () => {
    if (opts.recoverStale === false) return;
    try {
      const r = await pool.query("UPDATE items SET state = 'QUEUED' WHERE state = 'PROCESSING'");
      if (r.rowCount) console.warn(`[dispatcher] คืน ${r.rowCount} รายการที่ค้าง PROCESSING กลับเข้าคิว`);
    } catch (e) {
      console.error("[dispatcher] recoverStale:", shortError(e));
    }
  })();

  const loop = async (wid: number) => {
    await ready;
    while (!stopped) {
      try {
        const c = await claimNext(pool);
        if (c.kind === "item") {
          claimed += 1;
          inFlight += 1;
          maxInFlight = Math.max(maxInFlight, inFlight);
          try {
            await processItem(c.item, { ...opts, pool });
          } finally {
            inFlight -= 1;
          }
          continue;
        }
        await nap(c.kind === "paused" ? pausePoll : idlePoll);
      } catch (e) {
        console.error(`[dispatcher] worker ${wid}:`, shortError(e));
        await nap(ERROR_BACKOFF_MS);
      }
    }
  };

  const running = Array.from({ length: workers }, (_, i) => loop(i + 1));
  const handle: DispatcherHandle = {
    workers,
    wake,
    stats: () => ({ claimed, inFlight, maxInFlight }),
    async stop() {
      stopped = true;
      wake();
      await Promise.allSettled(running);
      if (G.__vocDispatcher === handle) G.__vocDispatcher = undefined;
    },
  };
  G.__vocDispatcher = handle;
  return handle;
}

/** handle ของ Dispatcher ที่กำลังทำงานใน process นี้ (ถ้ามี) */
export function currentDispatcher(): DispatcherHandle | undefined {
  return G.__vocDispatcher;
}

function autostartAllowed(): boolean {
  if (env("DISPATCHER_AUTOSTART") === "0") return false;
  // ไม่เริ่มระหว่าง `next build`
  return env("NEXT_PHASE") !== "phase-production-build";
}

/** ปลุก worker ที่รออยู่ (มีงานใหม่ / เปลี่ยน paused) · ยังไม่เริ่ม → เริ่มให้ */
export function wakeDispatcher(): void {
  if (G.__vocDispatcher) {
    G.__vocDispatcher.wake();
    return;
  }
  if (!autostartAllowed()) return;
  try {
    startDispatcher();
  } catch (e) {
    console.error("[dispatcher] start:", shortError(e));
  }
}

/** POST /api/test/dispatcher {"paused": true|false} */
export async function setPaused(paused: boolean, db: Queryable = getPool()): Promise<void> {
  await db.query(
    `INSERT INTO dispatcher_state (id, paused) VALUES (1, $1)
     ON CONFLICT (id) DO UPDATE SET paused = EXCLUDED.paused`,
    [Boolean(paused)],
  );
  wakeDispatcher();
}

export async function dispatcherState(
  db: Queryable = getPool(),
): Promise<{ paused: boolean; next_seq: number; urgent_streak: number }> {
  const r = await db.query("SELECT paused, next_seq, urgent_streak FROM dispatcher_state WHERE id = 1");
  return r.rows[0] ?? { paused: false, next_seq: 1, urgent_streak: 0 };
}
