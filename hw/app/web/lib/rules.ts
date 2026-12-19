/**
 * VoiceOfCustomer · กติกา R1–R4 · G1–G12 · การแปลงคำตอบ (parseAnswer) · BUG_MODE
 *
 * อ้างอิง: hw/docs/REQUIREMENTS.md (BR-G1…G12 · BR-R1…R4) · hw/docs/DESIGN.md หัวข้อ 5–6
 *
 * ไฟล์นี้เป็นฟังก์ชันบริสุทธิ์ทั้งหมด (ไม่แตะฐานข้อมูล/เครือข่าย) ใช้ได้ทั้ง API route,
 * Dispatcher และ unit test · เขียนเฉพาะไวยากรณ์ TypeScript ที่ "ตัดชนิดทิ้งได้" (ไม่มี enum /
 * namespace) เพื่อให้รันตรงด้วย `node --test` (Node ≥ 22.18) ได้
 *
 * BUG_MODE (FR-17 · BUGS-SECRET.md): อ่าน `process.env.BUG_MODE === "1"` ทุกครั้งที่เรียก
 * และบั๊กแต่ละข้ออยู่จุดเดียว:
 *   BUG-1 · R1 · statusOf()      เส้น conf_pct = 80  (≥ 80 → > 80)
 *   BUG-2 · R3 · statusOf()      เส้น conf_pct = 50  (< 50 → ≤ 50)
 *   BUG-3 · G3 · validateBatch() ชุดด่วน ≤ 5 → ≤ 4
 */

// ───────────────────────────── ชนิดข้อมูลและค่าคงที่ ─────────────────────────────

export type Label = "pos" | "neu" | "neg" | "q";
export type Status = "OK" | "WARN" | "ALERT" | "INVALID" | "ERROR";
export type FinalStatus = Exclude<Status, "ERROR">;
export type Role = "staff" | "reviewer" | "admin";

/** answer = {"label", "conf_pct"} · label เก็บตามจริงแม้อยู่นอก 4 ค่า (เข้า R4) */
export interface Answer {
  label: string;
  conf_pct: number;
}

export interface TokenLogprob {
  token: string;
  logprob: number;
}

export const LABELS: readonly Label[] = ["pos", "neu", "neg", "q"];
export const STATUSES: readonly Status[] = ["OK", "WARN", "ALERT", "INVALID", "ERROR"];
/** สถานะที่ผู้ตรวจทานเลือกได้ / แก้ได้ (ตรงกับ CHECK ของตาราง overrides) */
export const OVERRIDE_STATUSES: readonly FinalStatus[] = ["OK", "WARN", "ALERT", "INVALID"];

export const BATCH_MIN = 1; // G1
export const BATCH_MAX = 30; // G1
export const TEXT_MAX_CHARS = 500; // G2
export const URGENT_BATCH_MAX = 5; // G3
export const URGENT_STREAK_MAX = 4; // G4
export const MAX_ATTEMPTS = 3; // G5
export const ATTEMPT_TIMEOUT_MS = 60_000; // G5 · FR-07
export const RETRY_DELAY_MS = 500; // G5 · DESIGN §6
export const PENDING_CAP = 200; // G6
export const OVERRIDE_REASON_MIN = 10; // G8
export const OK_RATE_RED_BELOW_TENTHS = 600; // G10 · 60.0 เก็บเป็นหน่วย 0.1
export const MIN_L = 3; // R4
export const R1_ALERT_CONF = 80; // R1
export const R3_SURE_CONF = 50; // R3
export const MOCK_DEFAULT_ANSWER: Answer = { label: "neu", conf_pct: 90 };

/** ส่วนนำจำลอง `[[<label>:<conf_pct>]]` + ช่องว่าง 1 ตัว (regex เดียวกับ mock-ai · DESIGN §5) */
export const MOCK_PREFIX_RE = /^\[\[([^:\]]+):(\d{1,3})\]\] /;
/** ช่วงของ "ค่า" label ในข้อความคำตอบ (DESIGN §5 ขั้น 3) */
export const LABEL_VALUE_RE = /"label"\s*:\s*"([^"]*)"/;

// ───────────────────────────── สภาพแวดล้อม ─────────────────────────────

function env(name: string): string | undefined {
  // ฝั่ง browser ของ Next.js ไม่มี process จริง → ป้องกันไว้
  return typeof process !== "undefined" && process.env ? process.env[name] : undefined;
}

/** BUG_MODE=1 → เปิดบั๊กที่ค่าขอบ 3 ข้อ · ค่าอื่นทั้งหมด (รวมไม่ตั้ง) = ทำงานถูก */
export function bugMode(): boolean {
  return env("BUG_MODE") === "1";
}

/** AI_MODE ค่าตั้งต้นคือ mock (ตาม .env.example) · gpu = ไม่ตัดส่วนนำจำลอง */
export function isMockMode(): boolean {
  return (env("AI_MODE") ?? "mock") === "mock";
}

// ───────────────────────────── การนับตัวอักษรและส่วนนำ ─────────────────────────────

/** จำนวน Unicode code point (เท่ากับ Python len) · สระและวรรณยุกต์ไทยนับตัวละ 1 */
export function codePointLength(s: string): number {
  return Array.from(s).length;
}

export interface MockPrefix {
  label: string;
  conf_pct: number;
  /** ข้อความหลังส่วนนำ (ยังไม่ตัดช่องว่าง) */
  rest: string;
}

/** อ่านส่วนนำจำลองจากบรรทัด (ตัดช่องว่างหัวท้ายก่อน) · ไม่มีส่วนนำ → null */
export function parseMockPrefix(line: string): MockPrefix | null {
  const t = line.trim();
  const m = MOCK_PREFIX_RE.exec(t);
  if (!m) return null;
  return { label: m[1], conf_pct: Number(m[2]), rest: t.slice(m[0].length) };
}

/**
 * ข้อความลูกค้าที่ใช้นับ L: ตัดช่องว่างหัวท้าย · โหมดจำลองตัดส่วนนำแล้วตัดช่องว่างอีกครั้ง
 * โหมด GPU นับทั้งบรรทัด
 */
export function bodyOf(line: string, mock: boolean = isMockMode()): string {
  const t = line.trim();
  if (!mock) return t;
  const m = MOCK_PREFIX_RE.exec(t);
  return m ? t.slice(m[0].length).trim() : t;
}

/** L = จำนวน code point หลังตัดส่วนนำจำลองและช่องว่างหัวท้าย */
export function lengthL(line: string, mock: boolean = isMockMode()): number {
  return codePointLength(bodyOf(line, mock));
}

/**
 * ข้อความที่ส่งเป็น messages[1].content: ตัดช่องว่างหัวท้าย · โหมดจำลองคงส่วนนำไว้ให้ mock อ่าน
 * (ส่วนนำอยู่ต้นบรรทัด การตัดช่องว่างไม่ทำให้ mock อ่านส่วนนำได้ต่างจาก lengthL)
 */
export function modelTextOf(line: string): string {
  return line.trim();
}

// ───────────────────────────── R1–R4 · G7 ─────────────────────────────

export function normalizeLabel(label: string): string {
  return String(label).trim().toLowerCase();
}

export function isKnownLabel(label: string): label is Label {
  return (LABELS as readonly string[]).includes(label);
}

/**
 * สถานะตาม R1–R4 และ G7 (INVALID > ALERT > WARN > OK) · โค้ดชุดเดียวทั้งโหมดจำลองและ GPU
 *
 *   L < 3 หรือ label ∉ {pos, neu, neg, q}  → INVALID (R4)
 *   neg และ conf_pct ≥ 80                  → ALERT   (R1)
 *   neg                                    → WARN    (R1)
 *   q                                      → WARN    (R2)
 *   conf_pct < 50 (pos/neu)                → WARN    (R3)
 *   อื่น ๆ                                  → OK      (R3)
 *
 * answer = null (แปลงไม่ได้ครบ 3 ครั้ง · G5) → ERROR
 */
export function statusOf(answer: Answer | null | undefined, L: number): Status {
  if (answer == null) return "ERROR";
  const label = normalizeLabel(answer.label);
  const conf = Number(answer.conf_pct);

  // R4 (สำคัญที่สุดตาม G7) · conf_pct ที่ไม่ใช่ตัวเลขถือว่าคำตอบใช้ไม่ได้
  if (!(L >= MIN_L) || !isKnownLabel(label) || !Number.isFinite(conf)) return "INVALID";

  if (label === "neg") {
    // BUG-1: BUG_MODE=1 ใช้ > 80 → [[neg:80]] ได้ WARN แทน ALERT
    const alert = bugMode() ? conf > R1_ALERT_CONF : conf >= R1_ALERT_CONF;
    return alert ? "ALERT" : "WARN"; // R1
  }
  if (label === "q") return "WARN"; // R2

  // R3 · pos / neu
  // BUG-2: BUG_MODE=1 ใช้ ≤ 50 → [[pos:50]] / [[neu:50]] ได้ WARN แทน OK
  const unsure = bugMode() ? conf <= R3_SURE_CONF : conf < R3_SURE_CONF;
  return unsure ? "WARN" : "OK";
}

/** G7 · ลำดับความสำคัญ (ตัวเลขมาก = สำคัญกว่า) */
export const STATUS_PRIORITY: Readonly<Record<FinalStatus, number>> = {
  OK: 0,
  WARN: 1,
  ALERT: 2,
  INVALID: 3,
};

/** G7 · เลือกสถานะที่สำคัญที่สุดจากหลายเงื่อนไข · ไม่มีเงื่อนไขใด → OK */
export function mostSevere(statuses: readonly FinalStatus[]): FinalStatus {
  let best: FinalStatus = "OK";
  for (const s of statuses) if (STATUS_PRIORITY[s] > STATUS_PRIORITY[best]) best = s;
  return best;
}

// ───────────────────────────── การแปลงคำตอบ (parseAnswer) ─────────────────────────────

export type ParseResult =
  | { ok: true; answer: Answer; logprobs: TokenLogprob[] }
  | { ok: false; error: string };

/**
 * แปลงข้อความคำตอบของโมเดล + logprobs เป็น answer (DESIGN §5 ขั้น 2–6)
 *
 * 1. JSON.parse(text) · ไม่ได้ หรือไม่มีช่อง label ที่เป็น string → ok:false (attempt ล้มเหลว · G5)
 * 2. หาช่วงตัวอักษรของค่า label ด้วย LABEL_VALUE_RE
 * 3. ต่อ token ตามลำดับเพื่อรู้ช่วงของแต่ละ token · เลือก token ที่ซ้อนกับช่วงของค่า
 * 4. conf_pct = ⌊exp(Σ logprob) × 100⌋ ตัดที่ 0–100
 * 5. label = ตัวพิมพ์เล็ก ตัดช่องว่าง · นอก 4 ค่าเก็บตามจริง
 */
export function parseAnswer(
  text: string | null | undefined,
  tokens: readonly TokenLogprob[] | null | undefined,
): ParseResult {
  if (typeof text !== "string") return { ok: false, error: "ไม่มีข้อความคำตอบ" };

  let obj: unknown;
  try {
    obj = JSON.parse(text);
  } catch {
    return { ok: false, error: "คำตอบไม่ใช่ JSON" };
  }
  if (obj === null || typeof obj !== "object" || Array.isArray(obj)) {
    return { ok: false, error: "คำตอบไม่ใช่ JSON object" };
  }
  const value = (obj as Record<string, unknown>).label;
  if (typeof value !== "string") return { ok: false, error: "ไม่มีช่อง label ที่เป็น string" };

  const m = LABEL_VALUE_RE.exec(text);
  if (!m) return { ok: false, error: "หาช่วงค่าของ label ในคำตอบไม่พบ" };
  // กลุ่มที่ 1 อยู่ติดเครื่องหมายคำพูดปิดท้ายของ match เสมอ
  const vEnd = m.index + m[0].length - 1;
  const vStart = vEnd - m[1].length;

  if (!Array.isArray(tokens) || tokens.length === 0) {
    return { ok: false, error: "ไม่มี logprobs ในคำตอบ" };
  }

  const picked: TokenLogprob[] = [];
  let pos = 0;
  let sum = 0;
  for (const t of tokens) {
    const tok = typeof t?.token === "string" ? t.token : "";
    const tStart = pos;
    const tEnd = pos + tok.length;
    pos = tEnd;
    if (tStart < vEnd && tEnd > vStart) {
      const lp = Number(t.logprob);
      if (Number.isNaN(lp)) return { ok: false, error: "logprob ไม่ใช่ตัวเลข" };
      picked.push({ token: tok, logprob: lp });
      sum += lp;
    }
  }

  return {
    ok: true,
    answer: { label: normalizeLabel(value), conf_pct: confPctOf(sum) },
    logprobs: picked,
  };
}

/** ⌊exp(Σ logprob) × 100⌋ ตัดที่ 0–100 */
export function confPctOf(sumLogprob: number): number {
  const v = Math.floor(Math.exp(sumLogprob) * 100);
  if (!Number.isFinite(v)) return sumLogprob > 0 ? 100 : 0;
  return Math.min(100, Math.max(0, v));
}

export interface RawAnswer {
  text: string;
  completion_tokens: number | null;
  logprobs: TokenLogprob[];
}

export type CompletionResult =
  | { ok: true; answer: Answer; raw: RawAnswer }
  | { ok: false; error: string; raw: Partial<RawAnswer> | null };

/**
 * แปลง body ของ OpenAI Chat Completions (stream: false) ทั้งก้อน → raw + answer
 * raw.text = choices[0].message.content · raw.completion_tokens = usage.completion_tokens
 * raw.logprobs = token ที่ประกอบเป็นค่าของ label
 */
export function parseCompletion(body: unknown): CompletionResult {
  const b = body as {
    choices?: Array<{
      message?: { content?: unknown };
      logprobs?: { content?: unknown } | null;
    }>;
    usage?: { completion_tokens?: unknown };
  } | null;
  const choice = b && Array.isArray(b.choices) ? b.choices[0] : undefined;
  const text = choice?.message?.content;
  const ct = b?.usage?.completion_tokens;
  const completion_tokens = typeof ct === "number" ? ct : null;
  if (typeof text !== "string") {
    return { ok: false, error: "ไม่มี choices[0].message.content", raw: null };
  }
  const content = choice?.logprobs?.content;
  const tokens = Array.isArray(content) ? (content as TokenLogprob[]) : null;
  const r = parseAnswer(text, tokens);
  if (!r.ok) return { ok: false, error: r.error, raw: { text, completion_tokens } };
  return { ok: true, answer: r.answer, raw: { text, completion_tokens, logprobs: r.logprobs } };
}

// ───────────────────────────── G1 · G2 · G3 (การรับชุด) ─────────────────────────────

/**
 * แยกบรรทัด (FR-03 · DESIGN §6 ขั้น 1): แทน \r\n ด้วย \n แล้วตัด \r ที่เหลือ · แยกด้วย \n
 * ถ้าบรรทัดสุดท้ายว่างเพราะขึ้นบรรทัดใหม่ท้ายสุด ตัดออก 1 บรรทัด · ข้อความว่าง → []
 */
export function splitLines(text: string | null | undefined): string[] {
  const s = String(text ?? "").replace(/\r\n/g, "\n").replace(/\r/g, "");
  const lines = s.split("\n");
  if (lines.length > 0 && lines[lines.length - 1] === "") lines.pop();
  return lines;
}

export interface BatchItem {
  /** ลำดับในชุด เริ่มที่ 1 (data-item) */
  item_no: number;
  /** บรรทัดตามที่วาง (ตัด \r แล้ว) */
  text_raw: string;
  /** ข้อความที่ส่งให้โมเดล (messages[1].content) */
  text_model: string;
  /** ข้อความลูกค้าหลังตัดส่วนนำจำลองและช่องว่าง */
  body: string;
  /** L */
  length_l: number;
}

export type BatchRule = "G1" | "G2" | "G3";

export type BatchValidation =
  | { ok: true; items: BatchItem[]; urgent: boolean }
  | {
      ok: false;
      http: 400;
      rule: BatchRule;
      code: "EMPTY_BATCH" | "BATCH_TOO_LARGE" | "EMPTY_LINE" | "LINE_TOO_LONG" | "URGENT_TOO_LARGE";
      error: string;
      /** เลขบรรทัดที่ผิด (เริ่มที่ 1) สำหรับ G2 */
      lines?: number[];
    };

export interface ValidateOptions {
  /** ตัดส่วนนำจำลองก่อนนับ L หรือไม่ · ค่าตั้งต้นจาก AI_MODE */
  mock?: boolean;
}

/**
 * ตรวจ G1 → G2 → G3 ก่อนบันทึก · ผิดข้อใดปฏิเสธทั้งชุด (HTTP 400) ไม่บันทึกข้อความใด
 * รับได้ทั้งข้อความดิบจาก submit-text (string) หรือบรรทัดที่แยกแล้ว (string[])
 * G6 (เพดาน 429) ตรวจแยกด้วย checkPendingCap() ภายใน transaction ที่ล็อกแล้ว
 */
export function validateBatch(
  input: string | readonly string[],
  urgent: boolean,
  opts: ValidateOptions = {},
): BatchValidation {
  const mock = opts.mock ?? isMockMode();
  const lines = typeof input === "string" ? splitLines(input) : input.map((l) => l.replace(/\r/g, ""));
  const n = lines.length;

  // G1 · 1–30 ข้อความ
  if (n < BATCH_MIN) {
    return {
      ok: false, http: 400, rule: "G1", code: "EMPTY_BATCH",
      error: "กรุณาวางข้อความอย่างน้อย 1 บรรทัด",
    };
  }
  if (n > BATCH_MAX) {
    return {
      ok: false, http: 400, rule: "G1", code: "BATCH_TOO_LARGE",
      error: `ชุดละไม่เกิน ${BATCH_MAX} ข้อความ กรุณาแบ่งส่ง (ได้รับ ${n} ข้อความ)`,
    };
  }

  // G2 · ข้อความ 1–500 ตัวอักษร (ไม่นับส่วนนำจำลอง) · บรรทัดว่างไม่รับ
  const items: BatchItem[] = [];
  const empty: number[] = [];
  const tooLong: number[] = [];
  lines.forEach((line, i) => {
    const body = bodyOf(line, mock);
    const L = codePointLength(body);
    if (L === 0) empty.push(i + 1);
    else if (L > TEXT_MAX_CHARS) tooLong.push(i + 1);
    items.push({ item_no: i + 1, text_raw: line, text_model: modelTextOf(line), body, length_l: L });
  });
  if (empty.length > 0) {
    return {
      ok: false, http: 400, rule: "G2", code: "EMPTY_LINE", lines: empty,
      error: `บรรทัดที่ ${empty.join(", ")} ว่าง (ไม่รับบรรทัดว่าง) ชุดนี้ยังไม่ถูกบันทึก`,
    };
  }
  if (tooLong.length > 0) {
    return {
      ok: false, http: 400, rule: "G2", code: "LINE_TOO_LONG", lines: tooLong,
      error: `บรรทัดที่ ${tooLong.join(", ")} ยาวเกิน ${TEXT_MAX_CHARS} ตัวอักษร ชุดนี้ยังไม่ถูกบันทึก`,
    };
  }

  // G3 · ชุดด่วนไม่เกิน 5 ข้อความ
  // BUG-3: BUG_MODE=1 รับชุดด่วนได้แค่ ≤ 4 → ชุดด่วน 5 ข้อความถูกปฏิเสธ
  const urgentMax = bugMode() ? URGENT_BATCH_MAX - 1 : URGENT_BATCH_MAX;
  if (urgent && n > urgentMax) {
    return {
      ok: false, http: 400, rule: "G3", code: "URGENT_TOO_LARGE",
      error: `ชุดด่วนมีได้ไม่เกิน ${URGENT_BATCH_MAX} ข้อความ (ได้รับ ${n} ข้อความ)`,
    };
  }

  return { ok: true, items, urgent: Boolean(urgent) };
}

// ───────────────────────────── G4 · ลำดับด่วน 4 : ปกติ 1 ─────────────────────────────

export interface PickInput {
  hasUrgent: boolean;
  hasNormal: boolean;
  urgentStreak: number;
}
export interface PickDecision {
  group: "urgent" | "normal" | null;
  /** ค่า urgent_streak ใหม่ที่ต้องเขียนกลับ dispatcher_state (0–4 ตาม CHECK ของตาราง) */
  urgentStreak: number;
}

/**
 * G4 · เลือกกลุ่มของรายการถัดไป (DESIGN §6):
 *   มีด่วน และ (streak < 4 หรือไม่มีปกติรอ) → ด่วน · streak + 1 (เพดาน 4)
 *   ไม่เช่นนั้น ถ้ามีปกติ                     → ปกติ · streak = 0
 *   ไม่มีอะไรรอ                              → null (streak คงเดิม)
 * streak ถูกจำกัดที่ 4 เพราะ ≥ 4 ให้ผลเหมือนกัน และตาราง dispatcher_state CHECK 0–4
 */
export function pickNextGroup({ hasUrgent, hasNormal, urgentStreak }: PickInput): PickDecision {
  const streak = Math.max(0, Math.min(URGENT_STREAK_MAX, urgentStreak | 0));
  if (hasUrgent && (streak < URGENT_STREAK_MAX || !hasNormal)) {
    return { group: "urgent", urgentStreak: Math.min(URGENT_STREAK_MAX, streak + 1) };
  }
  if (hasNormal) return { group: "normal", urgentStreak: 0 };
  return { group: null, urgentStreak: streak };
}

// ───────────────────────────── G5 · ลองซ้ำ 3 ครั้ง ─────────────────────────────

/** attempt สำเร็จเมื่อ HTTP 200 และแปลง answer ได้ */
export function isAttemptSuccess(httpStatus: number, parsed: { ok: boolean } | null): boolean {
  return httpStatus === 200 && parsed != null && parsed.ok;
}

/** หลัง attempt ที่ `attempts` (นับรวมครั้งนี้แล้ว) ล้มเหลว ยังส่งใหม่ได้หรือไม่ · ไม่มีครั้งที่ 4 */
export function canRetry(attempts: number): boolean {
  return attempts < MAX_ATTEMPTS;
}

/** ตอบภายใน 60 วินาที (รวม 60.0 พอดี) → ไม่ timeout · เกิน 60 → timeout */
export function isTimeout(elapsedMs: number): boolean {
  return elapsedMs > ATTEMPT_TIMEOUT_MS;
}

// ───────────────────────────── G6 · เพดาน 429 ─────────────────────────────

/** Retry-After = max(60, ⌈(P + n − 200) ÷ 8⌉ × 60) วินาที */
export function retryAfterSeconds(P: number, n: number): number {
  return Math.max(60, Math.ceil((P + n - PENDING_CAP) / 8) * 60);
}

export type CapCheck =
  | { ok: true }
  | { ok: false; http: 429; rule: "G6"; retryAfter: number; error: string };

/**
 * G6 · P = จำนวนรายการปกติที่ QUEUED + PROCESSING ทั้งระบบ · ชุดปกติรับเมื่อ P + n ≤ 200
 * ชุดด่วนไม่ถูกนับและไม่ถูกปฏิเสธด้วยกติกานี้
 */
export function checkPendingCap(P: number, n: number, urgent: boolean): CapCheck {
  if (urgent || P + n <= PENDING_CAP) return { ok: true };
  const retryAfter = retryAfterSeconds(P, n);
  return {
    ok: false, http: 429, rule: "G6", retryAfter,
    error: `ระบบเต็ม ส่งใหม่ในอีก ${retryAfter / 60} นาที`,
  };
}

// ───────────────────────────── G8 · การแก้ผล ─────────────────────────────

export interface OverrideInput {
  role: Role | string | null | undefined;
  oldStatus: Status | string | null | undefined;
  newStatus: Status | string | null | undefined;
  reason: string | null | undefined;
}
export type OverrideCheck =
  | { ok: true; newStatus: FinalStatus; reason: string }
  | { ok: false; http: 400 | 403; error: string };

/**
 * G8 · ผู้ตรวจทานเท่านั้น (อื่น → 403) · เหตุผล ≥ 10 code point หลังตัดช่องว่าง
 * สถานะใหม่ต้องเป็น OK/WARN/ALERT/INVALID · รายการ ERROR หรือยังไม่เสร็จแก้ไม่ได้
 */
export function validateOverride({ role, oldStatus, newStatus, reason }: OverrideInput): OverrideCheck {
  if (role !== "reviewer") return { ok: false, http: 403, error: "แก้ผลได้เฉพาะผู้ตรวจทาน" };
  if (!(OVERRIDE_STATUSES as readonly string[]).includes(String(oldStatus))) {
    return { ok: false, http: 400, error: "รายการนี้ยังไม่มีผลที่แก้ได้" };
  }
  if (!(OVERRIDE_STATUSES as readonly string[]).includes(String(newStatus))) {
    return { ok: false, http: 400, error: "สถานะใหม่ต้องเป็น OK · WARN · ALERT · INVALID" };
  }
  const r = String(reason ?? "").trim();
  if (codePointLength(r) < OVERRIDE_REASON_MIN) {
    return { ok: false, http: 400, error: `เหตุผลต้องยาวอย่างน้อย ${OVERRIDE_REASON_MIN} ตัวอักษร` };
  }
  return { ok: true, newStatus: newStatus as FinalStatus, reason: r };
}

// ───────────────────────────── G9 · G10 · G11 · รายงาน ─────────────────────────────

const BANGKOK_OFFSET_MS = 7 * 3600 * 1000; // Asia/Bangkok = UTC+7 ตลอดปี (ไม่มี DST)

/** วันของรายการ (YYYY-MM-DD) ตามเวลา Asia/Bangkok */
export function dayOf(createdAt: Date | string | number): string {
  const t = createdAt instanceof Date ? createdAt.getTime() : new Date(createdAt).getTime();
  if (!Number.isFinite(t)) throw new RangeError(`created_at ไม่ถูกต้อง: ${String(createdAt)}`);
  return new Date(t + BANGKOK_OFFSET_MS).toISOString().slice(0, 10);
}

/** วันนี้ตามเวลา Asia/Bangkok */
export function todayBangkok(now: Date = new Date()): string {
  return dayOf(now);
}

/**
 * G9 · อัตราปกติเป็นหน่วย 0.1 (จำนวนเต็ม) ปัดครึ่งขึ้น · ตัวหาร 0 → null (NA)
 * = ⌊(2000 × ok + den) ÷ (2 × den)⌋ · den = ok + warn + alert
 */
export function okRateTenths(ok: number, warn: number, alert: number): number | null {
  const den = ok + warn + alert;
  if (den <= 0) return null;
  return Math.floor((2000 * ok + den) / (2 * den));
}

/** อัตราปกติเป็นข้อความ เช่น "60.0" · "6.3" · "NA" */
export function formatOkRate(tenths: number | null): string {
  if (tenths == null) return "NA";
  return `${Math.floor(tenths / 10)}.${tenths % 10}`;
}

/** G10 · ต่ำกว่า 60.0 → red · 60.0 ขึ้นไปหรือ NA → none */
export function alertOf(tenths: number | null): "red" | "none" {
  return tenths != null && tenths < OK_RATE_RED_BELOW_TENTHS ? "red" : "none";
}

export interface StatusCounts {
  ok: number;
  warn: number;
  alert: number;
  invalid: number;
  error: number;
}

export interface ReportRow extends StatusCounts {
  date: string;
  unit: string;
  total: number;
  /** "60.0" หรือ "NA" */
  ok_rate: string;
  alert_color: "red" | "none";
}

/** นับสถานะ (หลังแก้ผล) เป็นตัวนับรายงาน · สถานะ null (ยังไม่เสร็จ) ไม่นับ */
export function countStatuses(statuses: Iterable<Status | null | undefined>): StatusCounts {
  const c: StatusCounts = { ok: 0, warn: 0, alert: 0, invalid: 0, error: 0 };
  for (const s of statuses) {
    if (s === "OK") c.ok++;
    else if (s === "WARN") c.warn++;
    else if (s === "ALERT") c.alert++;
    else if (s === "INVALID") c.invalid++;
    else if (s === "ERROR") c.error++;
  }
  return c;
}

/** G9 · G10 · แถวรายงาน 1 ทีม · total = OK + WARN + ALERT + INVALID + ERROR */
export function reportRow(date: string, unit: string, c: StatusCounts): ReportRow {
  const tenths = okRateTenths(c.ok, c.warn, c.alert);
  return {
    date, unit,
    total: c.ok + c.warn + c.alert + c.invalid + c.error,
    ok: c.ok, warn: c.warn, alert: c.alert, invalid: c.invalid, error: c.error,
    ok_rate: formatOkRate(tenths),
    alert_color: alertOf(tenths),
  };
}

/** G11 · หัวคอลัมน์ CSV ตามลำดับ */
export const CSV_HEADER = "date,unit,total,ok,warn,alert,invalid,error,ok_rate";

function csvCell(v: string | number): string {
  const s = String(v);
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

/** G11 · ไฟล์ CSV ทั้งไฟล์ (ขึ้นบรรทัดด้วย \n และปิดท้ายด้วย \n) */
export function reportCsv(rows: readonly ReportRow[]): string {
  const body = rows.map((r) =>
    [r.date, r.unit, r.total, r.ok, r.warn, r.alert, r.invalid, r.error, r.ok_rate].map(csvCell).join(","),
  );
  return [CSV_HEADER, ...body].join("\n") + "\n";
}

// ───────────────────────────── G12 · สิทธิ์ ─────────────────────────────

export type Action =
  | "page:/submit"
  | "page:/results"
  | "page:/report"
  | "page:/telemetry"
  | "api:submit"
  | "api:results"
  | "api:override"
  | "api:report"
  | "api:telemetry";

/**
 * G12 · ผู้ส่งงาน: ส่งและดูผลของทีมตัวเอง · ผู้ตรวจทาน: ดูทุกทีม แก้ผล ดูรายงาน
 * ผู้ดูแลระบบ: ดู /telemetry อย่างเดียว (ไม่เห็นข้อความลูกค้า)
 */
export const PERMISSIONS: Readonly<Record<Role, readonly Action[]>> = {
  staff: ["page:/submit", "page:/results", "api:submit", "api:results"],
  reviewer: ["page:/results", "page:/report", "api:results", "api:override", "api:report"],
  admin: ["page:/telemetry", "api:telemetry"],
};

export function can(role: Role | string | null | undefined, action: Action): boolean {
  if (role !== "staff" && role !== "reviewer" && role !== "admin") return false;
  return PERMISSIONS[role].includes(action);
}

/** ทีมที่ผู้ใช้เห็นผลได้ · null = ทุกทีม · [] = ไม่เห็นเลย */
export function visibleUnits(role: Role | string | null | undefined, unit: string | null | undefined): string[] | null {
  if (role === "reviewer") return null;
  if (role === "staff" && unit) return [unit];
  return [];
}
