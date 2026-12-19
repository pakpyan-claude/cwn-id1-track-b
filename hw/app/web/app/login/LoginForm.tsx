"use client";
/** B07 · ฟอร์มเข้าสู่ระบบ: POST /api/auth/login (JSON) · ผิด → login-error · ถูก → ไปหน้าหลักของบทบาท */
import { useState, type FormEvent } from "react";

export default function LoginForm({ initialError }: { initialError: string | null }) {
  const [error, setError] = useState<string | null>(initialError);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      const r = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username: fd.get("username"), password: fd.get("password") }),
      });
      const body = (await r.json().catch(() => ({}))) as { home?: string; error?: string };
      if (!r.ok) {
        setError(body.error || "ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง");
        setBusy(false);
        return;
      }
      window.location.assign(body.home || "/");
    } catch {
      setError("ติดต่อเซิร์ฟเวอร์ไม่ได้ ลองใหม่อีกครั้ง");
      setBusy(false);
    }
  }

  return (
    <form method="post" action="/api/auth/login" onSubmit={onSubmit} className="card form">
      <label>
        ชื่อผู้ใช้
        <input name="username" data-testid="login-username" autoComplete="username" required />
      </label>
      <label>
        รหัสผ่าน
        <input name="password" type="password" data-testid="login-password" autoComplete="current-password" required />
      </label>
      <button type="submit" data-testid="login-submit" disabled={busy}>
        เข้าสู่ระบบ
      </button>
      {error ? (
        <p className="error" role="alert" data-testid="login-error">
          {error}
        </p>
      ) : null}
    </form>
  );
}
