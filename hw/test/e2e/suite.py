"""Run the whole suite faster: up to three separate mock stacks (own database, ports and NGINX log), one group of cases each.

    python test/e2e/suite.py up 2 [--bug]      # start stack 2 (web 3432, NGINX 8082); --bug sets BUG_MODE=1
    python test/e2e/suite.py run 2 <run.py arguments>
    python test/e2e/suite.py down 2            # remove stack 2 and its database

Stack 1 is the normal `docker compose up` on 3430. Cases reset the database, so two groups must never share a stack.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parents[1] / "app"


def setup(k: int) -> tuple[list[str], Path]:
    root = Path(tempfile.gettempdir()) / f"voc-b-stack{k}"
    (root / "logs").mkdir(parents=True, exist_ok=True)
    f = root / "override.yml"
    f.write_text(f"""services:
  web:
    ports: !override ["{3430 + k}:3000"]
  nginx:
    ports: !override ["{8080 + k}:8080"]
    volumes: !override
      - {(APP / 'nginx' / 'nginx.conf').as_posix()}:/etc/nginx/templates/default.conf.template:ro
      - {(root / 'logs').as_posix()}:/var/log/nginx
""", encoding="utf-8")
    return ["-p", f"voc-b{k}", "-f", (APP / "docker-compose.yml").as_posix(), "-f", f.as_posix()], root / "logs"


def main() -> int:
    cmd, k, rest = sys.argv[1], int(sys.argv[2]), sys.argv[3:]
    args, logs = setup(k) if k > 1 else ([], APP / "logs")
    if cmd == "up":
        env = dict(os.environ, BUG_MODE="1" if "--bug" in rest else "0")
        return subprocess.run(["docker", "compose", *args, "up", "-d", "--build"], cwd=APP, env=env).returncode
    if cmd == "down":
        if k <= 1:
            raise SystemExit("stack 1 is not managed here")
        return subprocess.run(["docker", "compose", *args, "down", "-v"], cwd=APP).returncode
    env = dict(os.environ, HW_COMPOSE=json.dumps(args), HW_LOG_DIR=str(logs), PYTHONUTF8="1")
    if k > 1:
        env.update(HW_BASE=f"http://127.0.0.1:{3430 + k}", HW_NGINX=f"http://127.0.0.1:{8080 + k}")
    return subprocess.run([sys.executable, str(HERE / "run.py"), *rest], env=env).returncode


if __name__ == "__main__":
    sys.exit(main())
