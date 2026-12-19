/** B06 · GET /api/auth/me → 200 {user, home} · ไม่ได้ล็อกอิน → 401 */
import { fail, json } from "../../_lib/http";
import { getSession, homeFor } from "../../_lib/session";

export const dynamic = "force-dynamic";

export async function GET(req: Request): Promise<Response> {
  const s = await getSession(req);
  if (!s) return fail(401, "กรุณาเข้าสู่ระบบ");
  return json({ user: { id: s.uid, username: s.username, role: s.role, unit: s.unit }, home: homeFor(s.role) });
}
