/**
 * B06 · การเชื่อมต่อ PostgreSQL ของ API (ใช้ร่วมกับหน้าเว็บฝั่งเซิร์ฟเวอร์ได้)
 *
 * - pool เดียวต่อ process เก็บใน globalThis.__vocPool (กัน hot-reload สร้างซ้ำ · Dispatcher ใช้ร่วมได้)
 * - ensureReady(): รอ db → ถ้ายังไม่มีตาราง users ให้รัน web/db/schema.sql (migration + seed บัญชี)
 *   เรียกซ้ำได้ราคาถูก (memoize เมื่อสำเร็จ · ล้มเหลวแล้วลองใหม่ในครั้งถัดไป)
 * - ไม่มีการต่อสตริง SQL จากข้อมูลผู้ใช้ · ใช้ parameter ($1 …) ทุกที่
 */
import { readFile } from "node:fs/promises";
import path from "node:path";
import { Pool, type PoolClient, type QueryResultRow } from "pg";

type G = typeof globalThis & {
  __vocPool?: Pool;
  __vocReady?: Promise<void> | null;
};
const g = globalThis as G;

export function getPool(): Pool {
  if (!g.__vocPool) {
    g.__vocPool = new Pool({
      connectionString:
        process.env.DATABASE_URL ?? "postgresql://voc:voc-local-password@db:5432/voc",
      max: Number(process.env.PG_POOL_MAX ?? 20),
      connectionTimeoutMillis: 5_000,
      idleTimeoutMillis: 30_000,
    });
    // ข้อผิดพลาดของ client ที่ว่างอยู่ (เช่น db รีสตาร์ต) ต้องไม่ทำให้ process ล่ม
    g.__vocPool.on("error", (err) => console.error("[db] idle client error:", err.message));
  }
  return g.__vocPool;
}

export async function query<R extends QueryResultRow = QueryResultRow>(
  text: string,
  params: unknown[] = [],
): Promise<R[]> {
  const res = await getPool().query<R>(text, params);
  return res.rows;
}

/** รันฟังก์ชันใน transaction เดียว · throw → ROLLBACK */
export async function withTx<T>(fn: (c: PoolClient) => Promise<T>): Promise<T> {
  const client = await getPool().connect();
  try {
    await client.query("BEGIN");
    const out = await fn(client);
    await client.query("COMMIT");
    return out;
  } catch (err) {
    await client.query("ROLLBACK").catch(() => {});
    throw err;
  } finally {
    client.release();
  }
}

/** ใช้ ROLLBACK แบบตั้งใจ (เช่น G6 ปฏิเสธ) โดยคืนค่าออกมาได้ */
export class Rollback<T> extends Error {
  constructor(public readonly value: T) {
    super("rollback");
  }
}

export async function withTxOrRollback<T>(fn: (c: PoolClient) => Promise<T>): Promise<T> {
  try {
    return await withTx(fn);
  } catch (err) {
    if (err instanceof Rollback) return err.value as T;
    throw err;
  }
}

async function findSchemaFile(): Promise<string | null> {
  const candidates = [
    process.env.SCHEMA_FILE,
    path.join(process.cwd(), "db", "schema.sql"),
    path.join(process.cwd(), "web", "db", "schema.sql"),
  ].filter((p): p is string => Boolean(p));
  for (const p of candidates) {
    try {
      return await readFile(p, "utf8");
    } catch {
      /* ลองไฟล์ถัดไป */
    }
  }
  return null;
}

async function migrate(): Promise<void> {
  const pool = getPool();
  await pool.query("SELECT 1");
  const [{ users }] = (await pool.query<{ users: string | null }>(
    "SELECT to_regclass('public.users')::text AS users",
  )).rows;
  if (!users) {
    const sql = await findSchemaFile();
    if (!sql) throw new Error("ไม่พบ db/schema.sql สำหรับ migration");
    // schema.sql เป็น idempotent (IF NOT EXISTS · ON CONFLICT DO NOTHING)
    await pool.query(sql);
  }
  await pool.query("INSERT INTO dispatcher_state (id) VALUES (1) ON CONFLICT (id) DO NOTHING");
}

/** รอให้ db พร้อมและ schema ครบ · /api/health ตอบ ok หลังจากนี้เท่านั้น */
export function ensureReady(): Promise<void> {
  if (!g.__vocReady) {
    g.__vocReady = migrate().catch((err) => {
      g.__vocReady = null; // ให้คำขอถัดไปลองใหม่
      throw err;
    });
  }
  return g.__vocReady;
}
