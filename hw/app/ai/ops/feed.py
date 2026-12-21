#!/usr/bin/env python3
"""Dashboard feed on the rented machine (Live Training Dashboard, evidence step 4) · track B.

  setsid nohup python3 ~/hw/app/ai/ops/feed.py > ~/feed.log 2>&1 &

Listens on 127.0.0.1:8090 only; the local machine reaches it through
`ssh -L 8090:127.0.0.1:8090` and ai/ops/timelapse.py proxies /tunnel/* to it. Read-only,
stdlib only. Paths match app/dashboard/index.html (base = '' -> /tunnel/...):

  /tunnel/nvidia-smi.json            {"gpus": [{index, name, utilization_gpu, memory_used_mb, memory_total_mb}]}
  /tunnel/status.json                phase (~/hw/PHASE) · nonce · short commit of ~/evidence ·
                                     eval_total (rows of ~/hidden_eval/manifest.csv)
  /tunnel/train-log.csv              ~/hw/results/train/train-log.csv
  /tunnel/val-log.csv                ~/hw/results/train/val-log.csv
  /tunnel/baseline_predictions.jsonl ~/hw/results/quality/
  /tunnel/predictions.jsonl          ~/hw/results/quality/
Missing files answer 404 (the dashboard shows "waiting").
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOME = Path.home()
RESULTS = HOME / "hw" / "results"
NONCE = "m8nn372aosg5"
FILES = {
    "/tunnel/train-log.csv": RESULTS / "train" / "train-log.csv",
    "/tunnel/val-log.csv": RESULTS / "train" / "val-log.csv",
    "/tunnel/baseline_predictions.jsonl": RESULTS / "quality" / "baseline_predictions.jsonl",
    "/tunnel/predictions.jsonl": RESULTS / "quality" / "predictions.jsonl",
}


def run_text(cmd: list[str]) -> str:
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=10).stdout


def gpus() -> dict:
    out = run_text(["nvidia-smi", "--query-gpu=index,name,utilization.gpu,memory.used,memory.total",
                    "--format=csv,noheader,nounits"])
    rows = []
    for line in out.strip().splitlines():
        i, name, util, used, total = [v.strip() for v in line.split(",")]
        rows.append({"index": int(i), "name": name, "utilization_gpu": int(util),
                     "memory_used_mb": int(used), "memory_total_mb": int(total)})
    return {"gpus": rows, "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


def status() -> dict:
    phase_file = HOME / "hw" / "PHASE"
    phase = phase_file.read_text().strip() if phase_file.is_file() else "setup"
    commit = run_text(["git", "-C", str(HOME / "evidence"), "rev-parse", "--short", "HEAD"]).strip() or None
    manifest = HOME / "hidden_eval" / "manifest.csv"
    total = max(0, len(manifest.read_text(encoding="utf-8").splitlines()) - 1) if manifest.is_file() else 200
    return {"phase": phase, "nonce": NONCE, "commit": commit, "eval_total": total}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        try:
            if path == "/tunnel/nvidia-smi.json":
                self.send(200, json.dumps(gpus()).encode(), "application/json")
            elif path == "/tunnel/status.json":
                self.send(200, json.dumps(status()).encode(), "application/json")
            elif path in FILES and FILES[path].is_file():
                self.send(200, FILES[path].read_bytes(), "text/plain; charset=utf-8")
            else:
                self.send(404, b"not found", "text/plain")
        except Exception as exc:  # keep serving; the dashboard shows the error line
            self.send(500, str(exc).encode(), "text/plain")

    def send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args) -> None:
        pass


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8090)
    a = p.parse_args()
    ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
