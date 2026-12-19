/**
 * B07 · /submit — ผู้ส่งงาน (staff) วางข้อความเป็นชุดลงใน submit-text (<textarea> 1 บรรทัด = 1 ข้อความ)
 * data-testid: submit-text · submit-urgent · submit-send · submit-error (DESIGN 7.4)
 * ไม่มีสิทธิ์ (G12: reviewer · admin · ไม่ได้ล็อกอิน) → redirect /login
 */
import SubmitForm from "./SubmitForm";
import { requirePage } from "../_lib/page";

export const dynamic = "force-dynamic";

export default async function SubmitPage() {
  const session = await requirePage("page:/submit");
  return (
    <section className="narrow">
      <h1>ส่งงาน</h1>
      <p className="muted">
        ส่งในนามทีม <b>{session.unit ?? "—"}</b> · ผลจะแสดงที่หน้า <a href="/results">ผล</a>
      </p>
      <SubmitForm unit={session.unit} />
    </section>
  );
}
