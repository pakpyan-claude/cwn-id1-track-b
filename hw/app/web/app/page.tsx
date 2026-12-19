/** B07 · หน้าแรก: พาไปหน้าหลักของบทบาท หรือ /login */
import { redirect } from "next/navigation";
import { homeFor } from "./api/_lib/session";
import { currentSession } from "./_lib/page";

export const dynamic = "force-dynamic";

export default async function Home() {
  const s = await currentSession();
  redirect(homeFor(s?.role));
}
