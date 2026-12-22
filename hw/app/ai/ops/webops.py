#!/usr/bin/env python3
"""Web side of phase C on the LOCAL machine (web in AI_MODE=gpu, NGINX reached via ssh tunnel) · track B.

  python ai/ops/webops.py e2e --hidden-zip <zip> --out hw/results/deploy/E2E.md --gif hw/evidence/gif/gpu-e2e.gif
      C1: one recorded browser scene (<= 20 s): staff1 pastes the first 10 texts of ORDER in /submit, sends them,
      /results until all 10 have a status, then admin1 opens /telemetry (both upstreams up).
      Writes E2E.md (id, request_id, x_upstream, status) for that same batch
  python ai/ops/webops.py trickle --hidden-zip <zip> --seconds 120 [--size 16]
      keeps up to 2 batches of texts in the queue so the 8 dispatcher workers stay busy and the
      /telemetry counters move during `load` / `failover`
  python ai/ops/webops.py gif --path /telemetry --seconds 20 --out evidence/gif/gpu-load.gif
      records the page (admin1) with Playwright, then ffmpeg -> GIF 10 fps 960 px (<= 20 s, <= 3 MB)

The test accounts (staff1 / admin1, Hw-test-pass) come from web/db/schema.sql (seed data).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import http.cookiejar
import io
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

NONCE = "m8nn372aosg5"
PASSWORD = "Hw-test-pass"
SIZE = {"width": 1280, "height": 720}


def ordered_texts(zip_path: Path) -> list[tuple[str, str]]:
    z = zipfile.ZipFile(zip_path)
    ids = [r["id"] for r in csv.DictReader(io.StringIO(z.read("hidden_eval/manifest.csv").decode("utf-8")))]
    ids.sort(key=lambda i: hashlib.sha256(f"{NONCE}:{i}".encode()).hexdigest())
    return [(i, z.read(f"hidden_eval/{i}.txt").decode("utf-8").strip()[:500]) for i in ids]


class Web:
    def __init__(self, base: str, user: str):
        self.base = base.rstrip("/")
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.call("POST", "/api/auth/login", {"username": user, "password": PASSWORD})

    def call(self, method: str, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Accept": "application/json", "Content-Type": "application/json"})
        with self.opener.open(req, timeout=60) as resp:
            return json.loads(resp.read() or b"{}")


def to_gif(video: Path, out: Path, seconds: float, start: float = 0.0) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    for colors in (128, 64, 32):
        vf = (f"fps=10,scale=960:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors={colors}[p];"
              f"[s1][p]paletteuse")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start:.2f}", "-i", str(video),
                        "-t", f"{min(seconds, 20):.2f}", "-vf", vf, str(out)], check=True)
        if out.stat().st_size <= 3 * 1024 * 1024:
            break
    print(f"wrote {out} ({out.stat().st_size // 1024} KB)", flush=True)


def cmd_e2e(a) -> int:
    from playwright.sync_api import sync_playwright

    items = ordered_texts(a.hidden_zip)[:10]
    web = Web(a.base, "staff1")
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, channel="chromium")
        ctx = browser.new_context(viewport=SIZE, record_video_dir=tmp, record_video_size=SIZE)
        t0 = time.time()
        ctx.request.post(a.base + "/api/auth/login", data={"username": "staff1", "password": PASSWORD})
        page = ctx.new_page()
        page.goto(a.base + "/submit", wait_until="networkidle")
        page.get_by_test_id("submit-text").fill("\n".join(t for _, t in items))
        page.wait_for_timeout(1500)
        last = max((it["batch_id"] for it in web.call("GET", "/api/results")["items"]), default=0)
        page.get_by_test_id("submit-send").click()
        page.wait_for_url("**/results*", timeout=15000)  # the form opens /results by itself after a 201
        bid = max(it["batch_id"] for it in web.call("GET", "/api/results")["items"])
        if bid <= last:
            sys.exit("no new batch")
        while True:
            res = web.call("GET", f"/api/results?batch_id={bid}")
            if len(res["items"]) == 10 and res["all_done"]:
                break
            if time.time() - t0 > a.timeout:
                sys.exit("not all DONE in time")
            page.wait_for_timeout(300)
        page.wait_for_timeout(3000)
        ctx.request.post(a.base + "/api/auth/login", data={"username": "admin1", "password": PASSWORD})
        page.goto(a.base + "/telemetry", wait_until="networkidle")
        page.wait_for_timeout(4000)
        length = time.time() - t0
        video = Path(page.video.path())
        ctx.close()
        browser.close()
        to_gif(video, a.gif, 20, max(0.0, length - 20))
    by_no = {it["item_no"]: it for it in res["items"]}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = ["# E2E · C1 (AI_MODE=gpu)", "",
            f"เวลา UTC: {now} · batch {bid} · 10 รายการแรกของ `ORDER` ส่งผ่านหน้า /submit ของเว็บ "
            "http://127.0.0.1:3430 → NGINX บนเครื่องที่เช่า · ฉากเดียวกับ `evidence/gif/gpu-e2e.gif`", "",
            "| # | id | request_id | x_upstream | สถานะ |", "|---|---|---|---|---|"]
    groups = set()
    for n, (i, _) in enumerate(items, 1):
        it = by_no[n]
        up = it.get("upstream") or ""
        groups |= {"GPU 0" if ":8001" in u else "GPU 1" if ":8002" in u else "?" for u in up.split(",") if u}
        rows.append(f"| {n} | `{i}` | `{it.get('request_id')}` | `{up}` | {it.get('status')} |")
    rows += ["", f"กลุ่ม GPU ที่ตอบ: {', '.join(sorted(groups))}", ""]
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text("\n".join(rows), encoding="utf-8", newline="\n")
    print("\n".join(rows))
    return 0 if {"GPU 0", "GPU 1"} <= groups else 1


def cmd_trickle(a) -> int:
    texts = [t for _, t in ordered_texts(a.hidden_zip)]
    web, admin = Web(a.base, "staff1"), Web(a.base, "admin1")
    end, n = time.time() + a.seconds, 0
    while time.time() < end:
        try:
            if admin.call("GET", "/api/telemetry").get("pending", 0) < a.size:
                web.call("POST", "/api/batches", {"lines": [texts[(n * a.size + k) % len(texts)] for k in range(a.size)]})
                n += 1
            else:
                time.sleep(0.2)
        except Exception as exc:  # keep going: failover makes some calls slow
            print(f"call failed: {exc}", flush=True)
            time.sleep(1)
    print(f"{n} batches of {a.size} sent")
    return 0


def cmd_gif(a) -> int:
    from playwright.sync_api import sync_playwright

    with tempfile.TemporaryDirectory() as tmp:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, channel="chromium")
            ctx = browser.new_context(viewport=SIZE, record_video_dir=tmp, record_video_size=SIZE)
            ctx.request.post(a.base + "/api/auth/login", data={"username": "admin1", "password": PASSWORD})
            page = ctx.new_page()
            page.goto(a.base + a.path, wait_until="domcontentloaded")
            print(f"recording {datetime.now(timezone.utc).strftime('%H:%M:%S')}Z", flush=True)
            page.wait_for_timeout(int(a.seconds * 1000))
            video = Path(page.video.path())
            ctx.close()
            browser.close()
        to_gif(video, a.out, a.seconds)
    return 0


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="phase C web helpers")
    p.add_argument("--base", default="http://127.0.0.1:3430")
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("e2e"); e.add_argument("--hidden-zip", type=Path, required=True)
    e.add_argument("--out", type=Path, required=True); e.add_argument("--gif", type=Path, required=True)
    e.add_argument("--timeout", type=float, default=120)
    t = sub.add_parser("trickle"); t.add_argument("--hidden-zip", type=Path, required=True)
    t.add_argument("--seconds", type=float, default=120); t.add_argument("--size", type=int, default=16)
    g = sub.add_parser("gif"); g.add_argument("--path", default="/telemetry")
    g.add_argument("--seconds", type=float, default=20); g.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    return {"e2e": cmd_e2e, "trickle": cmd_trickle, "gif": cmd_gif}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
