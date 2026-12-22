"use client";
/**
 * B07 · ฟอร์มส่งชุด: submit-text (1 บรรทัด = 1 ข้อความ) · submit-urgent · submit-send · submit-error
 * POST /api/batches {text, urgent} · ปฏิเสธ (400 G1/G2/G3 · 429 G6) → แสดงข้อความใน submit-error
 * สำเร็จ → ไป /results
 */
import { useRef, useState, type FormEvent } from "react";

interface Reject {
  error?: string;
  rule?: string;
  lines?: number[];
  retry_after?: number;
}

export default function SubmitForm({ unit }: { unit: string | null }) {
  const [text, setText] = useState("");
  const [urgent, setUrgent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // `busy` disables the button only after React re-renders; the ref blocks a second click in the same frame
  const inFlight = useRef(false);

  const count = text.split(/\r\n|\r|\n/).filter((l) => l.trim() !== "").length;

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setError(null);
    try {
      const r = await fetch("/api/batches", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, urgent }),
      });
      if (r.status === 401) {
        window.location.assign("/login");
        return;
      }
      const body = (await r.json().catch(() => ({}))) as Reject;
      if (!r.ok) {
        let msg = body.error || `ส่งไม่สำเร็จ (HTTP ${r.status})`;
        if (body.lines && body.lines.length) msg += ` · บรรทัดที่ ${body.lines.join(", ")}`;
        if (r.status === 429) {
          const ra = body.retry_after ?? Number(r.headers.get("Retry-After") || 0);
          if (ra && !msg.includes("นาที")) msg += ` · ส่งใหม่ในอีก ${Math.ceil(ra / 60)} นาที`;
        }
        setError(msg);
        inFlight.current = false;
        setBusy(false);
        return;
      }
      window.location.assign("/results");
    } catch {
      setError("ติดต่อเซิร์ฟเวอร์ไม่ได้ ลองใหม่อีกครั้ง");
      inFlight.current = false;
      setBusy(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="card form">
      <label>
        ข้อความลูกค้า (1 บรรทัด = 1 ข้อความ · ชุดละ 1–30 บรรทัด · บรรทัดละไม่เกิน 500 ตัวอักษร)
        <textarea
          name="text"
          data-testid="submit-text"
          rows={14}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={"สินค้าส่งไวมาก ขอบคุณค่ะ\nมีสีดำไหมคะ"}
        />
      </label>
      <div className="row">
        <label className="check">
          <input
            type="checkbox"
            name="urgent"
            data-testid="submit-urgent"
            checked={urgent}
            onChange={(e) => setUrgent(e.target.checked)}
          />
          ด่วน (ชุดด่วนไม่เกิน 5 บรรทัด)
        </label>
        <span className="muted" data-testid="submit-count">
          {count} บรรทัด{unit ? ` · ทีม ${unit}` : ""}
        </span>
      </div>
      <button type="submit" data-testid="submit-send" disabled={busy}>
        {busy ? "กำลังส่ง…" : "ส่งชุด"}
      </button>
      {error ? (
        <p className="error" role="alert" data-testid="submit-error">
          {error}
        </p>
      ) : null}
    </form>
  );
}
