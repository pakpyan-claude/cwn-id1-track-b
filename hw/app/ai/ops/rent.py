#!/usr/bin/env python3
"""Vast.ai helper for the rented 2-GPU machine (LOCAL machine, REST API, stdlib only).

The API key is read from VAST_API_KEY or from the .env given by --env (never printed).

  python ai/ops/rent.py search [--max-dph 0.7]          cheapest verified 2x >=24 GB offers
  python ai/ops/rent.py create <offer_id> --label hw-1b-m8nn37 [--disk 80]
                                                         RENTS (costs money from now on)
  python ai/ops/rent.py wait <instance_id>               until running; prints ssh host/port
  python ai/ops/rent.py show <instance_id> --out vast_instance_start.json
                                                         `show instance --raw` minus secret keys
  python ai/ops/rent.py list                             all instances of the account (id, label, state)
  python ai/ops/rent.py destroy <instance_id>            DELETES the machine (stops billing)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

API = "https://console.vast.ai/api/v0"
IMAGE = "pytorch/pytorch:2.7.1-cuda12.8-cudnn9-runtime"  # not vastai/pytorch (CUDA 804 on GeForce)
SECRET_KEYS = {"extra_env", "jupyter_token", "onstart", "ssh_key"}  # README evidence step 2


def api_key(env_file: Path | None) -> str:
    key = os.environ.get("VAST_API_KEY", "")
    if not key and env_file and env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("VAST_API_KEY="):
                key = line.split("=", 1)[1].strip()
    if not key:
        sys.exit("VAST_API_KEY not set (environment or --env file)")
    return key


def call(method: str, path: str, key: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    url = path if path.startswith("https://") else API + path
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {key}", "Accept": "application/json", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        sys.exit(f"{method} {path}: HTTP {e.code} {e.read()[:300].decode(errors='replace')}")


def instance(key: str, iid: str) -> dict:
    d = call("GET", f"/instances/{iid}/", key)
    return d.get("instances") or d


def ssh_endpoint(inst: dict) -> tuple[str | None, int | None]:
    ports = (inst.get("ports") or {}).get("22/tcp") or []
    if inst.get("public_ipaddr") and ports:
        return inst["public_ipaddr"].strip(), int(ports[0]["HostPort"])
    if inst.get("ssh_host") and inst.get("ssh_port"):
        return inst["ssh_host"], int(inst["ssh_port"])
    return None, None


def main() -> int:
    p = argparse.ArgumentParser(description="Vast.ai helper")
    p.add_argument("--env", type=Path, default=Path(r"D:\AI Coding\Teaching_CWN2026\03_week03\01_VastAi_Skill\.env"))
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search"); s.add_argument("--max-dph", type=float, default=0.8); s.add_argument("--limit", type=int, default=10)
    c = sub.add_parser("create"); c.add_argument("offer"); c.add_argument("--label", required=True)
    c.add_argument("--disk", type=int, default=80); c.add_argument("--image", default=IMAGE)
    w = sub.add_parser("wait"); w.add_argument("iid"); w.add_argument("--timeout", type=int, default=900)
    sh = sub.add_parser("show"); sh.add_argument("iid"); sh.add_argument("--out", type=Path)
    sub.add_parser("list")
    d = sub.add_parser("destroy"); d.add_argument("iid")
    a = p.parse_args()
    key = api_key(a.env)

    if a.cmd == "search":
        q = {"num_gpus": {"eq": 2}, "gpu_ram": {"gte": 23000}, "rentable": {"eq": True}, "verified": {"eq": True},
             "reliability2": {"gte": 0.98}, "inet_down": {"gte": 300}, "disk_space": {"gte": 80},
             "cuda_max_good": {"gte": 13.0}, "dph_total": {"lte": a.max_dph}, "type": "on-demand",
             "order": [["dph_total", "asc"]], "limit": a.limit}
        for o in call("POST", "/bundles/", key, q).get("offers", []):
            print(f"{o['id']:>10}  {o['gpu_name']:<12} 2x{o['gpu_ram'] / 1024:.0f}GB  ${o['dph_total']:.3f}/h  "
                  f"disk ${o.get('storage_cost', 0):.2f}/GB/mo  rel {o['reliability2']:.3f}  "
                  f"down {o['inet_down']:.0f}  {o.get('geolocation')}")
    elif a.cmd == "create":
        body = {"client_id": "me", "image": a.image, "disk": a.disk, "label": a.label,
                "runtype": "ssh_direc ssh_proxy", "onstart": "touch ~/.no_auto_tmux"}
        r = call("PUT", f"/asks/{a.offer}/", key, body)
        print(json.dumps({k: r.get(k) for k in ("success", "new_contract")}))
    elif a.cmd == "wait":
        t0 = time.time()
        while True:
            inst = instance(key, a.iid)
            host, port = ssh_endpoint(inst)
            state = inst.get("actual_status")
            print(f"{time.strftime('%H:%M:%S')} {state} {(inst.get('status_msg') or '')[:80]}", flush=True)
            if state == "running" and host:
                print(json.dumps({"ssh_host": host, "ssh_port": port, "label": inst.get("label"),
                                  "gpu": inst.get("gpu_name"), "num_gpus": inst.get("num_gpus"),
                                  "dph_total": inst.get("dph_total")}))
                return 0
            if time.time() - t0 > a.timeout:
                sys.exit("not running in time: destroy it and pick another offer")
            time.sleep(15)
    elif a.cmd == "show":
        inst = instance(key, a.iid)
        clean = {k: v for k, v in inst.items() if k not in SECRET_KEYS}
        text = json.dumps(clean, indent=2, ensure_ascii=False)
        if a.out:
            a.out.write_text(text + "\n", encoding="utf-8")
            print(f"wrote {a.out} ({len(clean)} keys, removed {sorted(SECRET_KEYS & set(inst))})")
        else:
            print(text)
    elif a.cmd == "list":
        insts = call("GET", "https://console.vast.ai/api/v1/instances/", key).get("instances", [])
        print(f"instances: {len(insts)}")
        for inst in insts:
            print(inst.get("id"), inst.get("label"), inst.get("actual_status"), inst.get("gpu_name"), inst.get("num_gpus"))
    elif a.cmd == "destroy":
        print(json.dumps(call("DELETE", f"/instances/{a.iid}/", key)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
