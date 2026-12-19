/**
 * B06 · POST /api/auth/login {username, password}
 * สำเร็จ → 200 {user, home} + Set-Cookie voc_session · ผิด → 401 {"error"} ไม่สร้าง session (FR-01)
 * ส่งแบบ HTML form (urlencoded) → 303 ไป home ของบทบาท หรือ /login?error=1
 * รหัสผ่านตรวจใน PostgreSQL ด้วย pgcrypto crypt() (hash bcrypt ที่ seed ไว้ใน schema.sql)
 */
import { NextResponse } from "next/server";
import { query } from "../../_lib/db";
import { fail, handler, json, readBody } from "../../_lib/http";
import { SESSION_COOKIE, SESSION_TTL_SEC, createSessionToken, homeFor, sessionCookieOptions } from "../../_lib/session";
import type { Role } from "../../../../lib/rules";

export const dynamic = "force-dynamic";

export const POST = handler(async (req: Request) => {
  const isForm = (req.headers.get("content-type") ?? "").includes("application/x-www-form-urlencoded");
  const body = await readBody(req);
  const username = typeof body.username === "string" ? body.username.trim() : "";
  const password = typeof body.password === "string" ? body.password : "";

  const rows = username && password
    ? await query<{ id: number; username: string; role: Role; unit: string | null }>(
        `SELECT id, username, role, unit FROM users
          WHERE username = $1 AND password_hash = crypt($2, password_hash)`,
        [username, password],
      )
    : [];

  if (rows.length !== 1) {
    if (isForm) return NextResponse.redirect(new URL("/login?error=1", req.url), 303);
    return fail(401, "ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง");
  }
  const u = rows[0];
  const token = await createSessionToken({ uid: u.id, username: u.username, role: u.role, unit: u.unit });
  const home = homeFor(u.role);
  const res = isForm
    ? NextResponse.redirect(new URL(home, req.url), 303)
    : json({ user: { id: u.id, username: u.username, role: u.role, unit: u.unit }, home });
  res.cookies.set(SESSION_COOKIE, token, { ...sessionCookieOptions, maxAge: SESSION_TTL_SEC });
  return res;
});
