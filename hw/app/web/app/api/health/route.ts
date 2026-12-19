/** B06 · GET /api/health → 200 {"status":"ok"} เมื่อ db พร้อมและ migration เสร็จ · ไม่เช่นนั้น 503 */
import { NextResponse } from "next/server";
import { ensureReady } from "../_lib/db";

export const dynamic = "force-dynamic";

export async function GET(): Promise<Response> {
  try {
    await ensureReady();
    return NextResponse.json({ status: "ok" }, { headers: { "Cache-Control": "no-store" } });
  } catch {
    return NextResponse.json({ status: "starting" }, { status: 503, headers: { "Cache-Control": "no-store" } });
  }
}
