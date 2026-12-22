"use client";
/**
 * B07 · ตารางผล /results — ไม่แบ่งหน้า · ใหม่อยู่บน · โหลด GET /api/results ใหม่ทุก 1 วินาที
 * (เร่งทุก 1 วินาทีจนทุกแถวได้สถานะสุดท้าย แล้วยังเช็กต่อทุก 1 วินาทีเพื่อเห็นชุดใหม่)
 * ข้อความลูกค้าแสดงเป็น text node ของ React เท่านั้น (textContent · ไม่ใช้ innerHTML)
 * reviewer เห็นปุ่ม override-open → กล่องแก้ผล override-status · override-reason · override-submit · override-error
 */
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";

export interface Row {
  id: string;
  batch_id: number;
  item_no: number;
  unit: string;
  urgent: boolean;
  state: "QUEUED" | "PROCESSING" | "DONE";
  status: string | null;
  original_status: string | null;
  seq: number | null;
  attempts: number;
  upstream: string | null;
  request_id: string | null;
  label: string | null;
  conf_pct: number | null;
  text: string;
  length_l: number;
  last_error: string | null;
  override_count: number;
  created_at: string;
  finished_at: string | null;
}

const OVERRIDE_STATUSES = ["OK", "WARN", "ALERT", "INVALID"] as const;
const POLL_MS = 1000;

const STATE_TH: Record<string, string> = { QUEUED: "รอคิว", PROCESSING: "กำลังประมวลผล" };

function shownStatus(r: Row): string {
  return r.state === "DONE" && r.status ? r.status : r.state;
}

export default function ResultsTable({ initial, canOverride }: { initial: Row[]; canOverride: boolean }) {
  const [rows, setRows] = useState<Row[]>(initial);
  const [allDone, setAllDone] = useState<boolean>(initial.every((r) => r.state === "DONE"));
  const [editing, setEditing] = useState<Row | null>(null);
  const [newStatus, setNewStatus] = useState<string>("OK");
  const [reason, setReason] = useState("");
  const [ovError, setOvError] = useState<string | null>(null);
  const [ovBusy, setOvBusy] = useState(false);
  const alive = useRef(true);

  const load = useCallback(async () => {
    try {
      const r = await fetch("/api/results", { cache: "no-store" });
      if (r.status === 401 || r.status === 403) {
        window.location.assign("/login");
        return;
      }
      if (!r.ok) return;
      const body = (await r.json()) as { items: Row[]; all_done: boolean };
      if (!alive.current) return;
      setRows(body.items);
      setAllDone(body.all_done);
    } catch {
      /* ลองใหม่รอบถัดไป */
    }
  }, []);

  useEffect(() => {
    alive.current = true;
    let timer: ReturnType<typeof setTimeout>;
    const loop = async () => {
      await load();
      if (alive.current) timer = setTimeout(loop, POLL_MS);
    };
    timer = setTimeout(loop, POLL_MS);
    return () => {
      alive.current = false;
      clearTimeout(timer);
    };
  }, [load]);

  function open(r: Row) {
    setEditing(r);
    setNewStatus(r.status && (OVERRIDE_STATUSES as readonly string[]).includes(r.status) ? r.status : "OK");
    setReason("");
    setOvError(null);
  }

  function close() {
    setEditing(null);
    setOvError(null);
  }

  async function submitOverride(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!editing || ovBusy) return;
    setOvBusy(true);
    setOvError(null);
    try {
      const r = await fetch(`/api/results/${encodeURIComponent(editing.id)}/override`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: newStatus, reason }),
      });
      const body = (await r.json().catch(() => ({}))) as { error?: string; item?: Row };
      if (!r.ok) {
        setOvError(body.error || `แก้ผลไม่สำเร็จ (HTTP ${r.status})`);
        return;
      }
      if (body.item) {
        const item = body.item;
        setRows((prev) => prev.map((x) => (x.id === item.id ? { ...x, ...item } : x)));
      }
      close();
      void load();
    } catch {
      setOvError("ติดต่อเซิร์ฟเวอร์ไม่ได้ ลองใหม่อีกครั้ง");
    } finally {
      setOvBusy(false);
    }
  }

  return (
    <>
      <p className="muted" data-testid="results-summary" data-count={rows.length} data-all-done={String(allDone)}>
        {rows.length} รายการ · {allDone ? "ได้สถานะสุดท้ายครบแล้ว" : "กำลังประมวลผล…"} · โหลดใหม่ทุก 1 วินาที
      </p>
      <div className="table-wrap">
        <table className="results">
          <thead>
            <tr>
              <th>ชุด</th>
              <th>ลำดับ</th>
              <th>ทีม</th>
              <th>ด่วน</th>
              <th>ข้อความ</th>
              <th>label</th>
              <th>conf_pct</th>
              <th>สถานะ</th>
              <th>สถานะเดิม</th>
              <th>seq</th>
              <th>ครั้ง</th>
              <th>upstream</th>
              <th>request_id</th>
              {canOverride ? <th></th> : null}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const st = shownStatus(r);
              return (
                <tr
                  key={r.id}
                  data-testid="result-row"
                  data-id={r.id}
                  data-batch={r.batch_id}
                  data-item={r.item_no}
                  data-unit={r.unit}
                  data-urgent={r.urgent ? "true" : "false"}
                  data-state={r.state}
                  data-status={st}
                  data-original-status={r.original_status ?? ""}
                  data-seq={r.seq ?? ""}
                  data-attempts={r.attempts}
                  data-upstream={r.upstream ?? ""}
                  data-request-id={r.request_id ?? ""}
                  data-label={r.label ?? ""}
                  data-conf-pct={r.conf_pct ?? ""}
                  className={`st-${st.toLowerCase()}`}
                >
                  <td>{r.batch_id}</td>
                  <td>{r.item_no}</td>
                  <td>{r.unit}</td>
                  <td>{r.urgent ? "ด่วน" : ""}</td>
                  <td className="text" data-testid="result-text">
                    {r.text}
                  </td>
                  <td data-testid="result-label">{r.label ?? ""}</td>
                  <td data-testid="result-conf">{r.conf_pct ?? ""}</td>
                  <td data-testid="result-status">
                    <span className={`badge st-${st.toLowerCase()}`}>{STATE_TH[st] ?? st}</span>
                    {r.override_count > 0 ? <span className="muted"> (แก้แล้ว)</span> : null}
                  </td>
                  <td>{r.original_status ?? ""}</td>
                  <td>{r.seq ?? ""}</td>
                  <td>{r.attempts}</td>
                  <td>{r.upstream ?? ""}</td>
                  <td className="mono">{r.request_id ?? ""}</td>
                  {canOverride ? (
                    <td>
                      <button type="button" data-testid="override-open" onClick={() => open(r)}>
                        แก้ผล
                      </button>
                    </td>
                  ) : null}
                </tr>
              );
            })}
          </tbody>
        </table>
        {rows.length === 0 ? <p className="muted">ยังไม่มีรายการ</p> : null}
      </div>

      {editing ? (
        <div className="modal-backdrop" onClick={close}>
          <div
            className="modal card"
            role="dialog"
            aria-modal="true"
            aria-labelledby="override-title"
            data-testid="override-dialog"
            data-id={editing.id}
            onClick={(e) => e.stopPropagation()}
          >
            <h2 id="override-title">แก้ผล</h2>
            <p className="text quote">{editing.text}</p>
            <dl className="orig" data-testid="override-original">
              <dt>สถานะเดิมของระบบ</dt>
              <dd data-testid="override-original-status">{editing.original_status ?? editing.status ?? editing.state}</dd>
              <dt>สถานะปัจจุบัน</dt>
              <dd>{shownStatus(editing)}</dd>
              <dt>label</dt>
              <dd data-testid="override-original-label">{editing.label ?? "—"}</dd>
              <dt>conf_pct</dt>
              <dd data-testid="override-original-conf">{editing.conf_pct ?? "—"}</dd>
            </dl>
            <form onSubmit={submitOverride} className="form">
              <label>
                สถานะใหม่
                <select data-testid="override-status" value={newStatus} onChange={(e) => setNewStatus(e.target.value)}>
                  {OVERRIDE_STATUSES.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                เหตุผล (อย่างน้อย 10 ตัวอักษร)
                <textarea data-testid="override-reason" rows={3} value={reason} onChange={(e) => setReason(e.target.value)} />
              </label>
              <div className="row">
                <button type="submit" data-testid="override-submit" disabled={ovBusy}>
                  บันทึก
                </button>
                <button type="button" className="secondary" data-testid="override-cancel" onClick={close}>
                  ยกเลิก
                </button>
              </div>
              {ovError ? (
                <p className="error" role="alert" data-testid="override-error">
                  {ovError}
                </p>
              ) : null}
            </form>
          </div>
        </div>
      ) : null}
    </>
  );
}
