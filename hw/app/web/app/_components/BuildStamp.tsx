"use client";
/**
 * B07 · build-stamp ท้ายทุกหน้า: STUDENT_TAG · AI_MODE · commit สั้น · เวลา UTC ของเซิร์ฟเวอร์ · (โหมด GPU) instance id
 * ค่าเริ่มมาจากเซิร์ฟเวอร์ตอน render · นาฬิกาเดินต่อทุก 1 วินาทีด้วย offset จากเวลาเซิร์ฟเวอร์
 * และซิงก์ใหม่จาก GET /api/build ทุก 30 วินาที
 */
import { useEffect, useState } from "react";

export interface Stamp {
  student_tag: string;
  ai_mode: string;
  commit: string;
  utc: string;
  instance_id: string | null;
}

function fmt(ms: number): string {
  return new Date(ms).toISOString().replace(/\.\d{3}Z$/, "Z");
}

export default function BuildStamp({ initial }: { initial: Stamp }) {
  const [stamp, setStamp] = useState<Stamp>(initial);
  const [utc, setUtc] = useState<string>(initial.utc);

  useEffect(() => {
    let offset = Date.parse(initial.utc) - Date.now();
    const tick = setInterval(() => setUtc(fmt(Date.now() + offset)), 1000);
    const sync = async () => {
      try {
        const r = await fetch("/api/build", { cache: "no-store" });
        if (!r.ok) return;
        const s = (await r.json()) as Stamp;
        offset = Date.parse(s.utc) - Date.now();
        setStamp(s);
      } catch {
        /* คงค่าเดิม */
      }
    };
    const syncTimer = setInterval(sync, 30_000);
    return () => {
      clearInterval(tick);
      clearInterval(syncTimer);
    };
  }, [initial.utc]);

  return (
    <footer
      className="build-stamp"
      data-testid="build-stamp"
      data-student-tag={stamp.student_tag}
      data-ai-mode={stamp.ai_mode}
      data-commit={stamp.commit}
      data-instance-id={stamp.instance_id ?? ""}
    >
      <span>{stamp.student_tag}</span>
      <span> · AI_MODE={stamp.ai_mode}</span>
      <span> · commit {stamp.commit}</span>
      <span> · {utc}</span>
      {stamp.instance_id ? <span> · instance {stamp.instance_id}</span> : null}
    </footer>
  );
}
