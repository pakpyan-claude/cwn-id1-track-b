/** B06 · POST /api/auth/logout → ล้าง cookie voc_session (form → 303 ไป /login) */
import { json, seeOther } from "../../_lib/http";
import { SESSION_COOKIE, sessionCookieOptions } from "../../_lib/session";

export const dynamic = "force-dynamic";

export async function POST(req: Request): Promise<Response> {
  const isForm = (req.headers.get("content-type") ?? "").includes("application/x-www-form-urlencoded");
  const res = isForm ? seeOther("/login") : json({ ok: true });
  res.cookies.set(SESSION_COOKIE, "", { ...sessionCookieOptions, maxAge: 0 });
  return res;
}
