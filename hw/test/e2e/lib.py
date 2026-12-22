"""Helpers for the VoiceOfCustomer Playwright suite (mock mode).

Every test case gets its own browser context with video recording; the runner turns the
video into evidence/gif/TC-<id>.gif (10 fps, 960 px wide, <= 20 s, <= 3 MB).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

BASE = os.environ.get("HW_BASE", "http://127.0.0.1:3430")
NGINX = os.environ.get("HW_NGINX", "http://127.0.0.1:8080")
TEST_KEY = os.environ.get("HW_TEST_KEY", "hw-test-key")
PASSWORD = os.environ.get("HW_PASSWORD", "Hw-test-pass")
APP_DIR = Path(__file__).resolve().parents[2] / "app"
# a second mock stack (suite.py) has its own compose arguments and NGINX log folder
COMPOSE = json.loads(os.environ.get("HW_COMPOSE", "[]"))
LOG_DIR = Path(os.environ.get("HW_LOG_DIR", str(APP_DIR / "logs")))
FINAL = {"OK", "WARN", "ALERT", "INVALID", "ERROR"}


class Fail(AssertionError):
    pass


@dataclass
class Ctx:
    """What a test case gets: one page (recorded), API helpers and a log of what it saw."""
    browser: object
    video_dir: Path
    page: object = None
    context: object = None
    user: str | None = None
    notes: list[str] = field(default_factory=list)

    # ---------- session ----------
    def open(self) -> None:
        self.context = self.browser.new_context(viewport={"width": 1280, "height": 720}, record_video_dir=str(self.video_dir),
                                                record_video_size={"width": 1280, "height": 720}, accept_downloads=True)
        self.page = self.context.new_page()
        self.page.set_default_timeout(30000)

    def login(self, user: str, via_ui: bool = False) -> None:
        if self.user:
            self.context.clear_cookies()
        if via_ui:
            self.page.goto(f"{BASE}/login")
            self.page.fill("[data-testid=login-username]", user)
            self.page.fill("[data-testid=login-password]", PASSWORD)
            self.page.click("[data-testid=login-submit]")
            self.page.wait_for_url(lambda u: "/login" not in u, timeout=15000)
        else:
            r = self.context.request.post(f"{BASE}/api/auth/login", data={"username": user, "password": PASSWORD})
            if r.status != 200:
                raise Fail(f"login {user} -> HTTP {r.status}")
        self.user = user

    def note(self, s: str) -> None:
        self.notes.append(s)

    # ---------- test API ----------
    def reset(self) -> None:
        r = self.context.request.post(f"{BASE}/api/test/reset", headers={"X-Test-Key": TEST_KEY})
        if r.status != 200:
            raise Fail(f"reset -> HTTP {r.status}")

    def pause(self, paused: bool) -> None:
        r = self.context.request.post(f"{BASE}/api/test/dispatcher", headers={"X-Test-Key": TEST_KEY},
                                      data={"paused": paused})
        if r.status != 200:
            raise Fail(f"dispatcher paused={paused} -> HTTP {r.status}")

    # ---------- submit ----------
    def submit_ui(self, lines: list[str] | str, urgent: bool = False) -> tuple[str, str]:
        """Paste text at /submit and send. Success navigates to /results. Returns ("success"|"error", message)."""
        p = self.page
        p.goto(f"{BASE}/submit")
        p.wait_for_selector("[data-testid=submit-send]")
        p.fill("[data-testid=submit-text]", lines if isinstance(lines, str) else "\n".join(lines))
        if urgent:
            p.check("[data-testid=submit-urgent]")
        p.wait_for_timeout(300)
        p.click("[data-testid=submit-send]")
        end = time.time() + 30
        while time.time() < end:
            if "/results" in p.url:
                return "success", ""
            if p.locator("[data-testid=submit-error]").count():
                msg = p.inner_text("[data-testid=submit-error]").strip()
                p.wait_for_timeout(700)
                return "error", msg
            p.wait_for_timeout(100)
        raise Fail("no result 30 s after submit-send")

    def submit_api(self, lines: list[str] | str, urgent: bool = False) -> dict:
        """POST /api/batches with the logged-in cookie."""
        r = self.context.request.post(f"{BASE}/api/batches", data={
            "text": lines if isinstance(lines, str) else "\n".join(lines), "urgent": urgent})
        try:
            body = r.json()
        except Exception:
            body = None
        return {"status": r.status, "retryAfter": r.headers.get("retry-after"), "body": body}

    def api(self, method: str, path: str, data=None, headers=None) -> tuple[int, dict | str, dict]:
        r = self.context.request.fetch(f"{BASE}{path}" if path.startswith("/") else path, method=method,
                                       data=data, headers=headers or {})
        try:
            body = r.json()
        except Exception:
            body = r.text()[:300]
        return r.status, body, r.headers

    # ---------- results ----------
    def rows(self) -> list[dict]:
        return self.page.eval_on_selector_all("[data-testid=result-row]", """els => els.map(e => ({
            id: e.dataset.id, item: e.dataset.item, unit: e.dataset.unit, urgent: e.dataset.urgent,
            status: e.dataset.status, original: e.dataset.originalStatus, seq: e.dataset.seq,
            attempts: e.dataset.attempts, state: e.dataset.state, upstream: e.dataset.upstream,
            requestId: e.dataset.requestId, batch: e.dataset.batch, label: e.dataset.label, conf: e.dataset.confPct,
            text: e.querySelector("[data-testid=result-text]").textContent}))""")

    def wait_results(self, n: int, timeout: float = 60, final: bool = True) -> list[dict]:
        """Open /results and wait until n rows exist (and all are final)."""
        p = self.page
        p.goto(f"{BASE}/results")
        end = time.time() + timeout
        rows: list[dict] = []
        while time.time() < end:
            rows = self.rows()
            if len(rows) >= n and (not final or all(r["status"] in FINAL for r in rows)):
                return rows
            p.wait_for_timeout(300)  # the page polls every second
        raise Fail(f"/results: {len(rows)} rows, final {sum(r['status'] in FINAL for r in rows)} (want {n}) within {timeout}s")

    def highlight(self, selector: str) -> None:
        try:
            self.page.eval_on_selector_all(selector, "els => els.forEach(e => { e.style.outline = '3px solid #e53'; "
                                                     "e.scrollIntoView({block: 'center'}); })")
            self.page.wait_for_timeout(1200)
        except Exception:
            pass

    def show_check(self, tc: str, title: str, lines: list[tuple[str, str, bool]]) -> None:
        """For API-level checks: render request / expected / observed on a page so the GIF shows it."""
        rows = "".join(f"<tr class='{'ok' if ok else 'bad'}'><td>{a}</td><td>{b}</td><td>{'PASS' if ok else 'FAIL'}</td></tr>"
                       for a, b, ok in lines)
        html = f"""<html><head><meta charset=utf-8><style>
          body{{font:16px/1.5 system-ui,sans-serif;margin:32px;background:#f7f8fa;color:#111}}
          h1{{font-size:22px}} table{{border-collapse:collapse;width:100%;background:#fff}}
          td{{border:1px solid #ccd;padding:8px 10px;vertical-align:top;font-family:Consolas,monospace;font-size:14px}}
          tr.ok td:last-child{{color:#0a7d32;font-weight:700}} tr.bad td:last-child{{color:#c11;font-weight:700}}
          .stamp{{position:fixed;bottom:0;left:0;right:0;background:#1d2733;color:#fff;font:13px Consolas;padding:4px 10px}}
        </style></head><body><h1>{tc} · {title}</h1><p>ตรวจผ่าน HTTP จากชุดทดสอบ (หน้าแสดงผลของชุดทดสอบ ไม่ใช่หน้าเว็บของระบบ)</p>
        <table><tr><td><b>คำขอ / สิ่งที่ตรวจ</b></td><td><b>ผลที่ได้</b></td><td><b>ผล</b></td></tr>{rows}</table>
        <div class=stamp>{BASE} · {time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime())} UTC</div></body></html>"""
        self.page.set_content(html)
        self.page.wait_for_timeout(2500)

    def close(self) -> Path | None:
        video = None
        try:
            video = Path(self.page.video.path()) if self.page and self.page.video else None
        except Exception:
            video = None
        if self.context:
            self.context.close()
        return video


def expect(cond: bool, msg: str) -> None:
    if not cond:
        raise Fail(msg)


def video_to_gif(video: Path, out: Path, max_s: float = 20.0, limit: int = 2_500_000) -> dict:
    """10 fps, 960 px. Longer videos are sped up to fit max_s (noted in the report)."""
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                               capture_output=True, text=True).stdout.strip() or 0)
    speed = max(1.0, dur / max_s) if dur else 1.0
    out.parent.mkdir(parents=True, exist_ok=True)
    pal = out.with_suffix(".pal.png")
    for colors, width in ((64, 960), (48, 960), (32, 960), (32, 800)):
        vf = f"setpts=PTS/{speed:.4f},fps=10,scale={width}:-1:flags=lanczos"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-vf", f"{vf},palettegen=max_colors={colors}",
                        str(pal)], check=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-i", str(pal), "-lavfi",
                        f"{vf}[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=4", "-t", str(max_s), str(out)], check=True)
        if out.stat().st_size <= limit:
            break
    pal.unlink(missing_ok=True)
    return {"video_s": round(dur, 1), "speed": round(speed, 2), "bytes": out.stat().st_size}


def compose(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", "compose", *COMPOSE, *args], cwd=APP_DIR, capture_output=True, text=True)


def rmtree(p: Path) -> None:
    shutil.rmtree(p, ignore_errors=True)


def dumps(o) -> str:
    return json.dumps(o, ensure_ascii=False)
