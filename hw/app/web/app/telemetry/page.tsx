/** B07 · /telemetry — admin เท่านั้น (G12) · ตัวนับเท่านั้น ไม่มีข้อความลูกค้า */
import { loadTelemetry } from "../api/_lib/data";
import { requirePage } from "../_lib/page";
import TelemetryView from "./TelemetryView";

export const dynamic = "force-dynamic";

export default async function TelemetryPage() {
  await requirePage("page:/telemetry");
  const t = await loadTelemetry();
  return (
    <section>
      <h1>สถานะระบบ</h1>
      <TelemetryView initial={t} />
    </section>
  );
}
