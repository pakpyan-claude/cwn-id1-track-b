#!/usr/bin/env python3
"""GPU scenes that need a load and a recording at the same time (run on the LOCAL machine) · track B.

  python ai/ops/scene.py load     ... --gif hw/evidence/gif/gpu-load.gif
      c3 at one extra level as a further `--run` (the checker uses run 1, which has no web traffic mixed in)
  python ai/ops/scene.py failover ... --gif hw/evidence/gif/gpu-failover.gif
      the official failover run; the GIF covers seconds 25-45, GPU 1 stops at second 30

Starts loadgen on the rented machine over ssh, keeps texts flowing through the web (webops.py trickle) and
records /telemetry (webops.py gif) at the right second. The API key goes to loadgen on stdin.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import threading
import time
from pathlib import Path

WEBOPS = Path(__file__).with_name("webops.py")
LOADGEN = ("ulimit -n 65535; read -r AI_API_KEY; export AI_API_KEY; "
           "CODE=$(curl -s -o /dev/null -w '%{http_code}' -H \"Authorization: Bearer $AI_API_KEY\" http://127.0.0.1:8080/v1/models); "
           "[ \"$CODE\" = 200 ] || { echo \"key check failed: $CODE\"; exit 1; }; cd ~/hw && python3 -u app/ai/loadgen/loadgen.py "
           "--manifest ~/hidden_eval/manifest.csv --input-dir ~/hidden_eval ")

# All processes of the GPU 1 group at once. A plain SIGTERM frees the GPU, but the vLLM API server then waits
# for its open streams, so those clients hang until the 60 s timeout.
STOP_GPU1 = "P=$(cat results/serving/vllm_gpu1.pid); kill -KILL $P $(pgrep -P $P)"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="load + recording at the same time")
    p.add_argument("scene", choices=("load", "failover"))
    p.add_argument("--ssh-host", required=True)
    p.add_argument("--ssh-port", required=True)
    p.add_argument("--ssh-key", required=True)
    p.add_argument("--key-file", type=Path, required=True, help="file with AI_API_KEY=...")
    p.add_argument("--hidden-zip", required=True)
    p.add_argument("--gif", required=True)
    p.add_argument("--level", type=int, default=32)
    p.add_argument("--run", type=int, required=True)
    p.add_argument("--size", type=int, default=24)
    a = p.parse_args()

    if a.scene == "load":
        remote = LOADGEN + f"--config c3 --run {a.run} --levels {a.level} 2>&1 | tee ~/load_c3_run{a.run}.log"
        marker, wait, trickle_s = "warm-up", 20.0, 60
    else:
        remote = LOADGEN + (f"--config failover --run {a.run} --stop-cmd '{STOP_GPU1}' --restart-cmd 'GPUS=1 bash ~/hw/app/ai/serve/start_c3.sh' 2>&1 "
                            f"| tee ~/failover_run{a.run}.log")
        marker, wait, trickle_s = "[failover] N_f=", 24.0, 75
    key = next(line.split("=", 1)[1].strip() for line in a.key_file.read_text(encoding="utf-8").splitlines()
               if line.startswith("AI_API_KEY="))
    proc = subprocess.Popen(["ssh", "-i", a.ssh_key, "-p", a.ssh_port, f"root@{a.ssh_host}", remote],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    proc.stdin.write(key.encode() + b"\n")  # bytes: text mode on Windows would send \r\n and break the key
    proc.stdin.close()
    started = threading.Event()

    def pump() -> None:
        for raw in proc.stdout:
            line = raw.decode("utf-8", "replace")
            print(line, end="", flush=True)
            if marker in line:
                started.set()

    threading.Thread(target=pump, daemon=True).start()
    if not started.wait(60):
        print("loadgen did not start")
        proc.kill()
        return 1
    t0 = time.time()
    trickle = subprocess.Popen([sys.executable, "-u", str(WEBOPS), "trickle", "--hidden-zip", a.hidden_zip,
                                "--seconds", str(trickle_s), "--size", str(a.size)])
    time.sleep(max(0.0, t0 + wait - time.time()))
    print(f"[scene] recording starts at t={time.time() - t0:.1f}s", flush=True)
    gif = subprocess.run([sys.executable, "-u", str(WEBOPS), "gif", "--path", "/telemetry", "--seconds", "20",
                          "--out", a.gif])
    trickle.wait()
    code = proc.wait()
    print(f"[scene] done: loadgen exit {code}, gif exit {gif.returncode}", flush=True)
    return code or gif.returncode


if __name__ == "__main__":
    sys.exit(main())
