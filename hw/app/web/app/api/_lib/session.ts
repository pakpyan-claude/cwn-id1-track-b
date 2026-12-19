/**
 * B06 · session แบบ cookie ที่เซ็นด้วย HMAC-SHA256 (Web Crypto → ใช้ได้ทั้ง route handler,
 * server component และ proxy/middleware) · ไม่เก็บ session ใน db
 *
 * cookie `voc_session` = base64url(JSON payload) + "." + base64url(HMAC)
 * payload = { uid, username, role, unit, exp } · HttpOnly · SameSite=Lax · Path=/
 * secret = SESSION_SECRET หรือค่าที่ derive จาก DATABASE_URL + STUDENT_TAG (ไม่อยู่ในฝั่ง browser)
 */
import type { Role } from "../../../lib/rules";

export const SESSION_COOKIE = "voc_session";
export const SESSION_TTL_SEC = 12 * 3600;

export interface Session {
  uid: number;
  username: string;
  role: Role;
  /** U1 | U2 สำหรับผู้ส่งงาน · null สำหรับ reviewer/admin */
  unit: string | null;
  /** epoch วินาที */
  exp: number;
}

const enc = new TextEncoder();
const dec = new TextDecoder();

function secret(): string {
  return (
    process.env.SESSION_SECRET ||
    `voc-session:${process.env.STUDENT_TAG ?? ""}:${process.env.DATABASE_URL ?? ""}:${process.env.TEST_KEY ?? ""}`
  );
}

function b64url(bytes: Uint8Array): string {
  let s = "";
  for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function unb64url(s: string) {
  const pad = s.length % 4 === 0 ? "" : "=".repeat(4 - (s.length % 4));
  const bin = atob(s.replace(/-/g, "+").replace(/_/g, "/") + pad);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

let keyPromise: Promise<CryptoKey> | null = null;
let keySecret = "";
function hmacKey(): Promise<CryptoKey> {
  const s = secret();
  if (!keyPromise || keySecret !== s) {
    keySecret = s;
    keyPromise = crypto.subtle.importKey("raw", enc.encode(s), { name: "HMAC", hash: "SHA-256" }, false, [
      "sign",
      "verify",
    ]);
  }
  return keyPromise;
}

export function homeFor(role: Role | string | null | undefined): string {
  if (role === "staff") return "/submit";
  if (role === "reviewer") return "/results";
  if (role === "admin") return "/telemetry";
  return "/login";
}

export async function createSessionToken(
  s: Omit<Session, "exp">,
  ttlSec: number = SESSION_TTL_SEC,
): Promise<string> {
  const payload: Session = { ...s, exp: Math.floor(Date.now() / 1000) + ttlSec };
  const body = b64url(enc.encode(JSON.stringify(payload)));
  const sig = new Uint8Array(await crypto.subtle.sign("HMAC", await hmacKey(), enc.encode(body)));
  return `${body}.${b64url(sig)}`;
}

/** ตรวจลายเซ็นและวันหมดอายุ · ไม่ถูกต้อง → null */
export async function verifySessionToken(token: string | null | undefined): Promise<Session | null> {
  if (!token || typeof token !== "string") return null;
  const dot = token.indexOf(".");
  if (dot <= 0 || dot !== token.lastIndexOf(".")) return null;
  const body = token.slice(0, dot);
  try {
    const ok = await crypto.subtle.verify("HMAC", await hmacKey(), unb64url(token.slice(dot + 1)), enc.encode(body));
    if (!ok) return null;
    const p = JSON.parse(dec.decode(unb64url(body))) as Partial<Session>;
    if (
      typeof p.uid !== "number" ||
      typeof p.username !== "string" ||
      (p.role !== "staff" && p.role !== "reviewer" && p.role !== "admin") ||
      typeof p.exp !== "number" ||
      p.exp < Math.floor(Date.now() / 1000)
    ) {
      return null;
    }
    return { uid: p.uid, username: p.username, role: p.role, unit: p.unit ?? null, exp: p.exp };
  } catch {
    return null;
  }
}

/** อ่าน cookie จาก header ของ Request (route handler / proxy) */
export function readCookie(header: string | null | undefined, name: string = SESSION_COOKIE): string | null {
  if (!header) return null;
  for (const part of header.split(";")) {
    const i = part.indexOf("=");
    if (i < 0) continue;
    if (part.slice(0, i).trim() === name) {
      try {
        return decodeURIComponent(part.slice(i + 1).trim());
      } catch {
        return null;
      }
    }
  }
  return null;
}

export function getSession(req: Request): Promise<Session | null> {
  return verifySessionToken(readCookie(req.headers.get("cookie")));
}

/** สำหรับ server component: `getSessionFromStore(await cookies())` */
export function getSessionFromStore(store: {
  get(name: string): { value: string } | undefined;
}): Promise<Session | null> {
  return verifySessionToken(store.get(SESSION_COOKIE)?.value);
}

export const sessionCookieOptions = {
  httpOnly: true,
  sameSite: "lax" as const,
  path: "/",
  secure: process.env.COOKIE_SECURE === "1",
};
