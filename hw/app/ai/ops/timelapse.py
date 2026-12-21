#!/usr/bin/env python3
"""Live Training Dashboard timelapse on the LOCAL machine (evidence step 4) · track B.

  ssh -N -L 8090:127.0.0.1:8090 -p <port> root@<host>        # tunnel to ai/ops/feed.py
  python ai/ops/timelapse.py --state <vast_state.json> --ssh-host <host> --ssh-port <port> \
      --ssh-key <private key>

* serves app/dashboard/index.html on http://127.0.0.1:8091/?vast=/tunnel/vast.jpg and proxies
  /tunnel/* to the tunnel (127.0.0.1:8090); /tunnel/vast.jpg is the local Vast.ai screenshot
* every 60 s: opens https://cloud.vast.ai/instances/ with the saved storage state, blurs
  e-mail addresses, the credit balance and API keys (CSS filter) BEFORE the screenshot
* every 20 s while ~/hw/PHASE (read through the feed) is `train` or `eval`: screenshot of the
  dashboard at 1280 x 720, JPEG quality 70 (lowered if > 150 KB), named train_0001.jpg ... /
  eval_0001.jpg, then `scp` to ~/evidence/evidence/live/timelapse/frames/ on the rented
  machine at once (frames that arrive > 60 s after their time are outside the chain)
* --once: one Vast screenshot + one dashboard frame into --out, no scp (for testing)
"""

from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
DASHBOARD = APP / "dashboard" / "index.html"
REMOTE_FRAMES = "~/evidence/evidence/live/timelapse/frames/"
MAX_BYTES = 150 * 1024

BLUR_JS = r"""
() => {
  const blur = el => { if (el && el.style) { el.style.filter = 'blur(7px)'; } };
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const email = /[^\s@]+@[^\s@]+/;
  const key = /api[ _-]?key|[0-9a-f]{40,}/i;
  let n;
  while ((n = walker.nextNode())) {
    const t = n.textContent || '';
    const p = n.parentElement;
    if (!p) continue;
    if (email.test(t) || key.test(t)) blur(p);
    if (/credit|balance/i.test(t)) { blur(p); blur(p.nextElementSibling); blur(p.parentElement); }
  }
  for (const el of document.querySelectorAll('input[type=password], [class*=avatar], [class*=Avatar]')) blur(el);
}
"""


def utc() -> str:
    return datetime.now(timezone.utc).strftime("%H:%M:%S")


def make_server(port: int, feed: str, vast_jpg: Path) -> ThreadingHTTPServer:
    class H(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path in ("/", "/index.html"):
                return self.send(200, DASHBOARD.read_bytes(), "text/html; charset=utf-8")
            if path == "/tunnel/vast.jpg":
                if vast_jpg.is_file():
                    return self.send(200, vast_jpg.read_bytes(), "image/jpeg")
                return self.send(404, b"", "text/plain")
            if path.startswith("/tunnel/"):
                try:
                    with urllib.request.urlopen(feed + self.path, timeout=8) as r:
                        return self.send(r.status, r.read(), r.headers.get("Content-Type", "text/plain"))
                except urllib.error.HTTPError as e:
                    return self.send(e.code, b"", "text/plain")
                except (urllib.error.URLError, OSError, TimeoutError):
                    return self.send(502, b"feed unreachable", "text/plain")
            self.send(404, b"", "text/plain")

        def send(self, code, body, ctype):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except (ConnectionError, OSError):
                pass  # the browser moved on (page closed or reloaded)

        def log_message(self, *_a):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), H)


def phase_now(feed: str) -> str | None:
    try:
        with urllib.request.urlopen(feed + "/tunnel/status.json", timeout=5) as r:
            return json.loads(r.read()).get("phase")
    except Exception:
        return None


def jpeg(png: bytes, out: Path) -> int:
    from PIL import Image

    img = Image.open(io.BytesIO(png)).convert("RGB")
    if img.width != 1280:
        img = img.resize((1280, round(img.height * 1280 / img.width)))
    for q in (70, 60, 50, 40):
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=q, optimize=True)
        if buf.tell() <= MAX_BYTES or q == 40:
            out.write_bytes(buf.getvalue())
            return q
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="Live Training Dashboard timelapse")
    p.add_argument("--state", type=Path, required=True, help="Playwright storage state of Vast.ai (outside the repo)")
    p.add_argument("--out", type=Path, default=Path.home() / "cwn-timelapse" / "hw-1b-m8nn37")
    p.add_argument("--feed", default="http://127.0.0.1:8090", help="tunnel to ai/ops/feed.py")
    p.add_argument("--port", type=int, default=8091)
    p.add_argument("--ssh-host")
    p.add_argument("--ssh-port", default="22")
    p.add_argument("--ssh-key")
    p.add_argument("--interval", type=float, default=20.0)
    p.add_argument("--vast-every", type=float, default=60.0)
    p.add_argument("--once", action="store_true")
    args = p.parse_args()

    from playwright.sync_api import sync_playwright

    frames = args.out / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    vast_jpg = args.out / "vast-latest.jpg"
    srv = make_server(args.port, args.feed.rstrip("/"), vast_jpg)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    counters = {"train": len(list(frames.glob("train_*.jpg"))), "eval": len(list(frames.glob("eval_*.jpg")))}

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, channel="chromium")
        vctx = browser.new_context(storage_state=str(args.state), viewport={"width": 1440, "height": 900})
        vpage = vctx.new_page()
        dctx = browser.new_context(viewport={"width": 1280, "height": 720})
        dpage = dctx.new_page()
        dpage.goto(f"http://127.0.0.1:{args.port}/?vast=/tunnel/vast.jpg", wait_until="domcontentloaded")
        last_vast = 0.0
        next_tick = time.time()
        while True:
            now = time.time()
            if now - last_vast >= args.vast_every or args.once:
                try:
                    if vpage.url.startswith("https://cloud.vast.ai/instances"):
                        vpage.reload(wait_until="domcontentloaded", timeout=45000)
                    else:
                        vpage.goto("https://cloud.vast.ai/instances/", wait_until="domcontentloaded", timeout=45000)
                    vpage.wait_for_timeout(4000)
                    if "login" in vpage.url.lower():
                        print(f"{utc()} WARNING Vast.ai session expired: run save_vast_state.py again", flush=True)
                    vpage.evaluate(BLUR_JS)
                    vpage.wait_for_timeout(300)
                    jpeg(vpage.screenshot(), vast_jpg)
                    last_vast = now
                except Exception as exc:
                    print(f"{utc()} vast screenshot failed: {exc}", flush=True)
            phase = "train" if args.once else phase_now(args.feed.rstrip("/"))
            if phase in ("train", "eval"):
                dpage.wait_for_timeout(1500)  # let the 5 s poll draw fresh numbers
                counters[phase] += 1
                name = f"{phase}_{counters[phase]:04d}.jpg"
                path = frames / name
                q = jpeg(dpage.screenshot(), path)
                msg = f"{utc()} {name} q{q} {path.stat().st_size // 1024} KB"
                if args.ssh_host and not args.once:
                    cmd = ["scp", "-q", "-P", str(args.ssh_port), "-o", "StrictHostKeyChecking=accept-new",
                           "-o", "ConnectTimeout=15"]
                    if args.ssh_key:
                        cmd += ["-i", args.ssh_key]
                    cmd += [str(path), f"root@{args.ssh_host}:{REMOTE_FRAMES}"]
                    t0 = time.time()
                    r = subprocess.run(cmd, capture_output=True, text=True)
                    msg += f" scp {'ok' if r.returncode == 0 else 'FAILED ' + r.stderr.strip()[:120]} {time.time() - t0:.1f}s"
                print(msg, flush=True)
            elif phase is None:
                print(f"{utc()} feed unreachable (is the ssh -L 8090 tunnel up?)", flush=True)
            if args.once:
                print(f"saved {vast_jpg} and {frames}", flush=True)
                break
            next_tick += args.interval
            time.sleep(max(0.0, next_tick - time.time()))
        browser.close()
    srv.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
