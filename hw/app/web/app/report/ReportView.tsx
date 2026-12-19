"use client";
/**
 * B07 · รายงานรายวัน: report-date (input type=date · เริ่มที่วันนี้ Asia/Bangkok) · report-row 1 แถวต่อทีม
 * report-export-csv = ลิงก์ดาวน์โหลด GET /api/report/csv?date= (G11) · โหลดใหม่ทุก 2 วินาที
 */
import { useCallback, useEffect, useRef, useState } from "react";

export interface Row {
  date: string;
  unit: string;
  total: number;
  ok: number;
  warn: number;
  alert: number;
  invalid: number;
  error: number;
  ok_rate: string;
  alert_color: "red" | "none";
}

const UNIT_TH: Record<string, string> = { U1: "Facebook", U2: "LINE" };

export default function ReportView({ initialDate, initialRows }: { initialDate: string; initialRows: Row[] }) {
  const [date, setDate] = useState(initialDate);
  const [rows, setRows] = useState<Row[]>(initialRows);
  const [error, setError] = useState<string | null>(null);
  const dateRef = useRef(date);
  dateRef.current = date;

  const load = useCallback(async (d: string) => {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(d)) return;
    try {
      const r = await fetch(`/api/report?date=${encodeURIComponent(d)}`, { cache: "no-store" });
      if (r.status === 401 || r.status === 403) {
        window.location.assign("/login");
        return;
      }
      const body = (await r.json().catch(() => ({}))) as { rows?: Row[]; error?: string; date?: string };
      if (d !== dateRef.current) return;
      if (!r.ok) {
        setError(body.error || `โหลดรายงานไม่สำเร็จ (HTTP ${r.status})`);
        return;
      }
      setError(null);
      setRows(body.rows ?? []);
    } catch {
      /* ลองใหม่รอบถัดไป */
    }
  }, []);

  useEffect(() => {
    void load(date);
    const t = setInterval(() => void load(dateRef.current), 2000);
    return () => clearInterval(t);
  }, [date, load]);

  return (
    <>
      <div className="row card">
        <label>
          วันที่ (Asia/Bangkok){" "}
          <input type="date" data-testid="report-date" value={date} onChange={(e) => setDate(e.target.value)} />
        </label>
        <a
          className="button"
          data-testid="report-export-csv"
          href={`/api/report/csv?date=${encodeURIComponent(date)}`}
          download={`voc-report-${date}.csv`}
        >
          ส่งออก CSV
        </a>
      </div>
      {error ? (
        <p className="error" role="alert" data-testid="report-error">
          {error}
        </p>
      ) : null}
      <table className="report">
        <thead>
          <tr>
            <th>ทีม</th>
            <th>ทั้งหมด</th>
            <th>OK</th>
            <th>WARN</th>
            <th>ALERT</th>
            <th>INVALID</th>
            <th>ERROR</th>
            <th>อัตราปกติ (%)</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr
              key={r.unit}
              data-testid="report-row"
              data-date={r.date}
              data-unit={r.unit}
              data-ok-rate={r.ok_rate}
              data-alert={r.alert_color}
              data-total={r.total}
              data-n-ok={r.ok}
              data-n-warn={r.warn}
              data-n-alert={r.alert}
              data-n-invalid={r.invalid}
              data-n-error={r.error}
              className={r.alert_color === "red" ? "alert-red" : ""}
            >
              <td>
                {r.unit}
                {UNIT_TH[r.unit] ? ` · ${UNIT_TH[r.unit]}` : ""}
              </td>
              <td>{r.total}</td>
              <td>{r.ok}</td>
              <td>{r.warn}</td>
              <td>{r.alert}</td>
              <td>{r.invalid}</td>
              <td>{r.error}</td>
              <td className={r.alert_color === "red" ? "rate-red" : ""}>{r.ok_rate}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted">อัตราปกติ = OK ÷ (OK + WARN + ALERT) · ต่ำกว่า 60.0 แสดงสีแดง · ไม่มีตัวหาร = NA</p>
    </>
  );
}
