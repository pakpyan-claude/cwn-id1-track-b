/**
 * B07 · ตัวช่วยของหน้าเว็บฝั่งเซิร์ฟเวอร์: อ่าน session จาก cookie แล้วตรวจสิทธิ์ G12
 * ไม่ได้ล็อกอิน หรือบทบาทไม่มีสิทธิ์เข้าหน้านี้ → redirect ไป /login (DESIGN 7.4)
 */
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { can, type Action } from "../../lib/rules";
import { ensureReady } from "../api/_lib/db";
import { getSessionFromStore, type Session } from "../api/_lib/session";

export async function currentSession(): Promise<Session | null> {
  return getSessionFromStore(await cookies());
}

export async function requirePage(action: Action): Promise<Session> {
  const s = await currentSession();
  if (!s || !can(s.role, action)) redirect("/login");
  await ensureReady();
  return s;
}

export const ROLE_TH: Record<string, string> = {
  staff: "ผู้ส่งงาน",
  reviewer: "ผู้ตรวจทาน",
  admin: "ผู้ดูแลระบบ",
};
