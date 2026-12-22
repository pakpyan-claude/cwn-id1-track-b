/**
 * B06 · ตัวช่วยของ route handler: ตอบ JSON · ตรวจสิทธิ์ G12 · ตรวจ X-Test-Key · อ่าน body
 *
 * รหัสตอบ: ไม่ได้ล็อกอิน → 401 · ล็อกอินแล้วแต่ไม่มีสิทธิ์ (G12) → 403 · ทุกคำตอบมี no-store
 */
import { createHash, timingSafeEqual } from "node:crypto";
import { NextResponse } from "next/server";
import { can, reportCsv, type Action, type ReportRow } from "../../../lib/rules";
import { ensureReady } from "./db";
import { getSession, type Session } from "./session";

const NO_STORE = { "Cache-Control": "no-store" };

export function json(body: unknown, status: number = 200, headers: Record<string, string> = {}): NextResponse {
  return NextResponse.json(body, { status, headers: { ...NO_STORE, ...headers } });
}

export function fail(status: number, error: string, extra: Record<string, unknown> = {}, headers: Record<string, string> = {}) {
  return json({ error, ...extra }, status, headers);
}

/** 303 ด้วย path สัมพัทธ์: ใน container req.url เป็น http://0.0.0.0:3000 ซึ่งเบราว์เซอร์เปิดไม่ได้ */
export function seeOther(path: string): NextResponse {
  return new NextResponse(null, { status: 303, headers: { ...NO_STORE, Location: path } });
}

export type Authorized = { ok: true; session: Session } | { ok: false; response: NextResponse };

/** G12 · ตรวจ session และสิทธิ์ของ action · ใช้ทุก API ที่ต้องล็อกอิน */
export async function authorize(req: Request, action: Action): Promise<Authorized> {
  const session = await getSession(req);
  if (!session) return { ok: false, response: fail(401, "กรุณาเข้าสู่ระบบ") };
  if (!can(session.role, action)) return { ok: false, response: fail(403, "ไม่มีสิทธิ์ใช้งานส่วนนี้") };
  return { ok: true, session };
}

function sameSecret(a: string, b: string): boolean {
  const ha = createHash("sha256").update(a).digest();
  const hb = createHash("sha256").update(b).digest();
  return timingSafeEqual(ha, hb);
}

/**
 * API ทดสอบ (DESIGN 7.3): ปิดอยู่ (ENABLE_TEST_API ≠ 1) → 404 · X-Test-Key ไม่ตรงหรือไม่มี → 403
 * คืน null เมื่อผ่าน
 */
export function guardTestApi(req: Request): NextResponse | null {
  if (process.env.ENABLE_TEST_API !== "1") return fail(404, "test API ปิดอยู่");
  const expected = process.env.TEST_KEY ?? "";
  const got = req.headers.get("x-test-key");
  if (!expected || got == null || !sameSecret(got, expected)) return fail(403, "X-Test-Key ไม่ถูกต้อง");
  return null;
}

const NUL_MESSAGE = "มีอักขระ NUL (U+0000) ที่ระบบรับไม่ได้";

/** อ่าน body เป็น object: JSON · form-urlencoded · multipart (ฟิลด์ข้อความ) · ว่าง → {} */
export async function readBody(req: Request): Promise<Record<string, unknown>> {
  const type = (req.headers.get("content-type") ?? "").toLowerCase();
  try {
    if (type.includes("application/x-www-form-urlencoded") || type.includes("multipart/form-data")) {
      const form = await req.formData();
      const out: Record<string, unknown> = {};
      for (const [k, v] of form.entries()) if (typeof v === "string") out[k] = v;
      if (Object.values(out).some((v) => (v as string).includes("\u0000"))) throw new BadRequest(NUL_MESSAGE);
      return out;
    }
    const text = await req.text();
    if (!text.trim()) return {};
    const parsed: unknown = JSON.parse(text);
    // PostgreSQL text cannot store U+0000; reject it here instead of failing with 500
    if (/\\u0000/.test(text) && JSON.stringify(parsed).includes("\\u0000")) throw new BadRequest(NUL_MESSAGE);
    return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? (parsed as Record<string, unknown>) : {};
  } catch (err) {
    if (err instanceof BadRequest) throw err;
    throw new BadRequest("รูปแบบข้อมูลที่ส่งมาไม่ถูกต้อง");
  }
}

export class BadRequest extends Error {}

/** ค่า boolean จาก JSON หรือ form: true · "true" · "1" · "on" · "yes" */
export function truthy(v: unknown): boolean {
  if (typeof v === "boolean") return v;
  if (typeof v === "number") return v === 1;
  if (typeof v === "string") return ["true", "1", "on", "yes"].includes(v.trim().toLowerCase());
  return false;
}

/**
 * ครอบ handler: รอ db พร้อม · แปลง BadRequest → 400 · ข้อผิดพลาดอื่น → 500/503 (ไม่ส่งรายละเอียดภายใน)
 */
export function handler<A extends unknown[]>(fn: (req: Request, ...rest: A) => Promise<Response>) {
  return async (req: Request, ...rest: A): Promise<Response> => {
    try {
      await ensureReady();
    } catch (err) {
      console.error("[api] db not ready:", (err as Error).message);
      return fail(503, "ฐานข้อมูลยังไม่พร้อม");
    }
    try {
      return await fn(req, ...rest);
    } catch (err) {
      if (err instanceof BadRequest) return fail(400, err.message);
      console.error(`[api] ${req.method} ${new URL(req.url).pathname}:`, err);
      return fail(500, "เกิดข้อผิดพลาดภายในระบบ");
    }
  };
}

/** id ของรายการจาก path segment · ไม่ใช่ตัวเลข → null */
export function parseId(raw: string | undefined): string | null {
  return raw && /^[1-9]\d{0,17}$/.test(raw) ? raw : null;
}

/** G11 · ไฟล์ CSV ของรายงานรายวัน (ไม่ใส่ BOM · บรรทัดแรกเป็นหัวคอลัมน์) */
export function csvResponse(date: string, rows: readonly ReportRow[]): Response {
  return new Response(reportCsv(rows), {
    status: 200,
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": `attachment; filename="voc-report-${date}.csv"`,
      "Cache-Control": "no-store",
    },
  });
}
