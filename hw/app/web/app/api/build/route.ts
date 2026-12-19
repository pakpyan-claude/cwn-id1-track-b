/** B06 · GET /api/build → build-stamp (STUDENT_TAG · AI_MODE · commit สั้น · เวลา UTC · instance id โหมด GPU) */
import { buildStamp } from "../_lib/data";
import { json } from "../_lib/http";

export const dynamic = "force-dynamic";

export async function GET(): Promise<Response> {
  return json(buildStamp());
}
