"use client";
/**
 * B07 · สถานะระบบ (admin): telemetry-pending = รายการปกติ QUEUED + PROCESSING · upstream-row ต่อ upstream
 * โหลด GET /api/telemetry ทุก 1 วินาที · ไม่มีข้อความลูกค้าในหน้านี้
 */
import { useEffect, useState } from "react";

export interface Upstream {
  upstream: string;
  state: "up" | "down";
  count: number;
  last_result: "ok" | "fail" | null;
  last_ok_at: string | null;
  last_fail_at: string | null;
}

export interface Telemetry {
  pending: number;
  queue: { normal_queued: number; normal_processing: number; urgent_queued: number; urgent_processing: number; done: number };
  dispatcher: { paused: boolean; next_seq: number; urgent_streak: number };
  upstreams: Upstream[];
  server_time: string;
}

function hhmmss(iso: string | null): string {
  return iso ? iso.slice(11, 19) + "Z" : "—";
}

export default function TelemetryView({ initial }: { initial: Telemetry }) {
  const [t, setT] = useState<Telemetry>(initial);

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    const loop = async () => {
      try {
        const r = await fetch("/api/telemetry", { cache: "no-store" });
        if (r.status === 401 || r.status === 403) {
          window.location.assign("/login");
          return;
        }
        if (r.ok && alive) setT((await r.json()) as Telemetry);
      } catch {
        /* ลองใหม่รอบถัดไป */
      }
      if (alive) timer = setTimeout(loop, 1000);
    };
    timer = setTimeout(loop, 1000);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, []);

  return (
    <>
      <div className="tiles">
        <div className="tile">
          <div className="muted">รายการปกติที่รอ (QUEUED + PROCESSING)</div>
          <div className="big" data-testid="telemetry-pending" data-value={t.pending}>
            {t.pending}
          </div>
        </div>
        <div className="tile">
          <div className="muted">ด่วนที่รอ</div>
          <div className="big" data-testid="telemetry-urgent">
            {t.queue.urgent_queued + t.queue.urgent_processing}
          </div>
        </div>
        <div className="tile">
          <div className="muted">เสร็จแล้ว</div>
          <div className="big" data-testid="telemetry-done">
            {t.queue.done}
          </div>
        </div>
        <div className="tile">
          <div className="muted">Dispatcher</div>
          <div className="big" data-testid="telemetry-dispatcher" data-paused={String(t.dispatcher.paused)}>
            {t.dispatcher.paused ? "หยุด" : "ทำงาน"}
          </div>
          <div className="muted">
            seq ถัดไป {t.dispatcher.next_seq} · ด่วนติดกัน {t.dispatcher.urgent_streak}
          </div>
        </div>
      </div>
      <table className="upstreams">
        <thead>
          <tr>
            <th>upstream</th>
            <th>สถานะ</th>
            <th>จำนวนคำตอบ</th>
            <th>ผลล่าสุด</th>
            <th>สำเร็จล่าสุด</th>
            <th>ล้มเหลวล่าสุด</th>
          </tr>
        </thead>
        <tbody>
          {t.upstreams.map((u) => (
            <tr key={u.upstream} data-testid="upstream-row" data-upstream={u.upstream} data-state={u.state} data-count={u.count}>
              <td className="mono">{u.upstream}</td>
              <td>
                <span className={`badge ${u.state === "up" ? "st-ok" : "st-alert"}`}>{u.state}</span>
              </td>
              <td>{u.count}</td>
              <td>{u.last_result ?? "—"}</td>
              <td>{hhmmss(u.last_ok_at)}</td>
              <td>{hhmmss(u.last_fail_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {t.upstreams.length === 0 ? <p className="muted">ยังไม่มีคำตอบจาก upstream ใดตั้งแต่ reset</p> : null}
      <p className="muted">เวลาเซิร์ฟเวอร์ {t.server_time}</p>
    </>
  );
}
