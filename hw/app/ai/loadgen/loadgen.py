#!/usr/bin/env python3
"""Streaming capacity benchmark for the VoiceOfCustomer track B service.

Run on the GPU host, where NGINX listens on 127.0.0.1:8080. Each invocation
benchmarks one serving configuration (c1, c2, or c3); reconfigure the service
between invocations. Inputs are the hidden_eval manifest and its id-named files.

Failover (C4, after c3; appends to the same loadgen_raw.jsonl / summary.json):
  python ai/loadgen/loadgen.py --config failover \
    --stop-cmd 'kill "$(cat results/serving/vllm_gpu1.pid)"' \
    --restart-cmd 'GPUS=1 bash app/ai/serve/start_c3.sh'
  N_f = max(1, floor(c3 capacity x 0.5)) from summary.json (or --n-users) · 90 s
  without warm-up · --stop-cmd at second 30 · --restart-cmd after second 90 ·
  writes failover_timeline.json and summary["failover"] (errors + stream_broken
  for [0,30) [30,40) [40,90)).
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import json
import math
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import aiohttp
except ImportError as exc:  # pragma: no cover - environment diagnostic
    raise SystemExit("loadgen requires aiohttp (python -m pip install aiohttp)") from exc


TAG = os.environ.get("STUDENT_TAG", "hw-1b-m8nn37")
NONCE = os.environ.get("NONCE", "m8nn372aosg5")
BASE_URL = os.environ.get("AI_BASE_URL", "http://127.0.0.1:8080").rstrip("/")
API_KEY = os.environ.get("AI_API_KEY", "")
DEFAULT_MANIFEST = Path("results/quality/hidden_eval/manifest.csv")
DEFAULT_INPUT_DIR = Path("results/quality/hidden_eval")
DEFAULT_PROMPT = Path("results/train/prompt.md")
DEFAULT_OUTPUT_DIR = Path("results/serving")
LEVELS = (1, 2, 4, 8, 16, 32, 64, 128, 256, 512)
WARMUP_SECONDS = 10.0
MEASURE_SECONDS = 60.0
REQUEST_TIMEOUT_SECONDS = 60.0
SLO_TTFT_MS = 2000.0
SLO_SPEED_TPS = 15.0


def utc_iso(epoch: float | None = None) -> str | None:
    if epoch is None:
        return None
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def load_order(manifest: Path, input_dir: Path, nonce: str) -> list[tuple[str, str]]:
    with manifest.open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    if not rows or "id" not in rows[0]:
        raise ValueError(f"manifest must contain an id column and at least one row: {manifest}")
    ids = [str(row["id"]) for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("manifest contains duplicate ids")
    ids.sort(key=lambda item_id: hashlib.sha256(f"{nonce}:{item_id}".encode()).hexdigest())
    items: list[tuple[str, str]] = []
    for item_id in ids:
        path = input_dir / item_id
        if not path.is_file():
            # Some kits retain a conventional extension; resolve only an exact id stem.
            candidates = [p for p in input_dir.glob(f"{item_id}.*") if p.is_file()]
            if len(candidates) != 1:
                raise FileNotFoundError(f"cannot find a unique input file for id {item_id!r} in {input_dir}")
            path = candidates[0]
        # same rule as training, eval_val.py and eval_hidden.py: strip, keep the first 500 characters
        items.append((item_id, path.read_text(encoding="utf-8").strip()[:500]))
    return items


def percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q * len(ordered)) - 1)]


def is_error(row: dict[str, Any]) -> bool:
    return row["status"] != 200 or row.get("error") is not None or row.get("stream_broken") is True or (row.get("completion_tokens") or 0) < 2


async def stream_request(
    session: aiohttp.ClientSession,
    semaphore: asyncio.Semaphore,
    lock: asyncio.Lock,
    output,
    *,
    config: str,
    n: int,
    run: int,
    user: int,
    item_id: str,
    text: str,
    system_prompt: str,
    level_start: float,
) -> dict[str, Any]:
    async with semaphore:
        t0 = time.time()
        t_first: float | None = None
        status = 0
        req_id: str | None = None
        upstream: str | None = None
        content_parts: list[str] = []
        completion_tokens: int | None = None
        done = False
        saw_stream = False
        error: str | None = None
        headers = {"Content-Type": "application/json"}
        if API_KEY:
            headers["Authorization"] = f"Bearer {API_KEY}"
        body = {
            "model": "voc",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": text},
            ],
            "temperature": 0,
            "max_tokens": 16,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        try:
            timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS)
            async with session.post(
                f"{BASE_URL}/v1/chat/completions", json=body, headers=headers,
                timeout=timeout, allow_redirects=False,
            ) as response:
                status = response.status
                req_id = response.headers.get("X-Request-Id")
                upstream = response.headers.get("X-Upstream")
                if status != 200:
                    detail = (await response.text())[:500]
                    error = f"HTTP {status}" + (f": {detail}" if detail else "")
                else:
                    async for raw_line in response.content:
                        line = raw_line.decode("utf-8", errors="replace").strip()
                        if not line.startswith("data:"):
                            continue
                        payload = line[5:].strip()
                        if payload == "[DONE]":
                            done = True
                            break
                        if not payload:
                            continue
                        try:
                            chunk = json.loads(payload)
                        except json.JSONDecodeError:
                            continue
                        usage = chunk.get("usage")
                        if isinstance(usage, dict) and isinstance(usage.get("completion_tokens"), int):
                            completion_tokens = usage["completion_tokens"]
                        choices = chunk.get("choices") or []
                        if choices:
                            delta = choices[0].get("delta") or {}
                            piece = delta.get("content")
                            if isinstance(piece, str) and piece:
                                if t_first is None:
                                    t_first = time.time()
                                saw_stream = True
                                content_parts.append(piece)
                    if not done:
                        error = "stream ended before [DONE]"
        except asyncio.TimeoutError:
            error = "timeout"
        except (aiohttp.ClientError, OSError) as exc:
            error = f"connection error: {type(exc).__name__}: {exc}"
        except Exception as exc:  # keep a bad response as a measured request
            error = f"request error: {type(exc).__name__}: {exc}"
        ended = time.time()
        elapsed = max(ended - (t_first if t_first is not None else t0), 0.001)
        broken = bool(saw_stream and not done)
        if status == 200 and done and (completion_tokens is None or completion_tokens < 2):
            error = error or "completion_tokens < 2"
        row: dict[str, Any] = {
            "tag": TAG,
            "request_id": req_id,
            "x_upstream": upstream,
            "status": status,
            "error": error,
            "config": config,
            "n": n,
            "run": run,
            "user": user,
            "item_id": item_id,
            "level_start": utc_iso(level_start),
            "t_start": utc_iso(t0),
            "t_first": utc_iso(t_first),
            "t_end": utc_iso(ended),
            "completion_tokens": completion_tokens,
            "stream_broken": broken,
        }
        if t_first is not None:
            row["ttft_ms"] = (t_first - t0) * 1000
        if completion_tokens is not None and t_first is not None and done:
            row["speed_tps"] = (completion_tokens - 1) / elapsed
        # Include response text for diagnosis, while retaining the required schema fields.
        row["response_text"] = "".join(content_parts)
        async with lock:
            output.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
            output.flush()
        return row


async def run_level(
    *, config: str, n: int, run: int, items: list[tuple[str, str]], prompt: str,
    output, warmup: float, duration: float,
) -> tuple[float, list[dict[str, Any]]]:
    loop = asyncio.get_running_loop()
    level_mono = loop.time()
    level_wall = time.time()
    measured_start = level_mono + warmup
    end_at = measured_start + duration
    semaphore = asyncio.Semaphore(n)
    lock = asyncio.Lock()
    connector = aiohttp.TCPConnector(limit=max(n, 1), limit_per_host=max(n, 1))
    timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS)
    rows: list[dict[str, Any]] = []

    async def user_loop(user: int) -> None:
        j = 0
        while loop.time() < end_at:
            item_id, text = items[(user + j) % len(items)]
            request_task = asyncio.create_task(stream_request(
                session, semaphore, lock, output, config=config, n=n, run=run,
                user=user, item_id=item_id, text=text, system_prompt=prompt,
                level_start=level_wall,
            ))
            row = await request_task
            rows.append(row)
            j += 1

    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
        workers = [asyncio.create_task(user_loop(user)) for user in range(n)]
        await asyncio.gather(*workers)
    return level_wall, rows


def summarize_level(n: int, run: int, level_start: float, rows: list[dict[str, Any]], warmup: float, duration: float) -> dict[str, Any]:
    start = level_start + warmup
    finish = start + duration
    included = [row for row in rows if row.get("t_start") and start <= datetime.fromisoformat(row["t_start"].replace("Z", "+00:00")).timestamp() < finish]
    succeeded = [row for row in included if not is_error(row)]
    errors = len(included) - len(succeeded)
    err_pct = errors / len(included) * 100 if included else 100.0
    ttfts = [row["ttft_ms"] for row in succeeded if isinstance(row.get("ttft_ms"), (int, float))]
    speeds = [row["speed_tps"] for row in succeeded if isinstance(row.get("speed_tps"), (int, float))]
    p95 = percentile(ttfts, 0.95)
    p5 = percentile(speeds, 0.05)
    passed = p95 is not None and p5 is not None and p95 <= SLO_TTFT_MS and p5 >= SLO_SPEED_TPS and err_pct < 1.0
    return {
        "n": n, "run": run, "requests": len(included), "errors": errors,
        "error_rate_pct": err_pct,
        "throughput_rps": len(succeeded) / duration,
        "ttft_p95_ms": p95, "speed_p5_tps": p5,
        "tokens_per_s": sum(row["completion_tokens"] for row in succeeded if row.get("completion_tokens") is not None) / duration,
        "pass": passed,
    }


async def benchmark(args: argparse.Namespace) -> None:
    items = load_order(args.manifest, args.input_dir, args.nonce)
    prompt = args.prompt.read_text(encoding="utf-8").strip()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    raw_path = args.output_dir / "loadgen_raw.jsonl"
    summary_path = args.output_dir / "summary.json"
    config_levels: list[dict[str, Any]] = []
    failed_in_a_row = 0
    capacity = 0
    with raw_path.open("a", encoding="utf-8") as output:
        for n in args.levels:
            print(f"[{args.config}] N={n}: warm-up {args.warmup:g}s + measurement {args.duration:g}s", flush=True)
            level_start, rows = await run_level(
                config=args.config, n=n, run=args.run, items=items, prompt=prompt,
                output=output, warmup=args.warmup, duration=args.duration,
            )
            stats = summarize_level(n, args.run, level_start, rows, args.warmup, args.duration)
            config_levels.append(stats)
            print(json.dumps(stats, ensure_ascii=False), flush=True)
            if stats["pass"]:
                capacity = n
                failed_in_a_row = 0
            else:
                failed_in_a_row += 1
            if failed_in_a_row >= 2:
                break
    summary: dict[str, Any] = {
        "tag": TAG,
        "slo": {"ttft_p95_ms_max": SLO_TTFT_MS, "speed_p5_tps_min": SLO_SPEED_TPS, "error_rate_pct_max_exclusive": 1.0},
        args.config: {"capacity": capacity, "levels": config_levels},
    }
    if summary_path.exists():
        try:
            prior = json.loads(summary_path.read_text(encoding="utf-8"))
            if isinstance(prior, dict):
                old_config = prior.get(args.config, {})
                old_levels = old_config.get("levels", []) if isinstance(old_config, dict) else []
                rerun_keys = {(item["n"], item["run"]) for item in config_levels}
                combined_levels = [
                    item for item in old_levels
                    if isinstance(item, dict) and (item.get("n"), item.get("run")) not in rerun_keys
                ] + config_levels
                prior.update({"tag": TAG, "slo": summary["slo"]})
                prior[args.config] = {
                    "capacity": max((item["n"] for item in combined_levels if item.get("pass")), default=0),
                    "levels": sorted(combined_levels, key=lambda item: (item["n"], item["run"])),
                }
                summary = prior
        except json.JSONDecodeError:
            pass
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {raw_path} and {summary_path}; {args.config} capacity={capacity}", flush=True)


def run_shell(command: str) -> None:
    completed = subprocess.run(command, shell=True, check=False)
    print(f"[failover] $ {command} -> exit {completed.returncode}", flush=True)


def to_epoch(value: str) -> float:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


async def failover(args: argparse.Namespace) -> None:
    items = load_order(args.manifest, args.input_dir, args.nonce)
    prompt = args.prompt.read_text(encoding="utf-8").strip()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    raw_path = args.output_dir / "loadgen_raw.jsonl"
    summary_path = args.output_dir / "summary.json"
    prior: dict[str, Any] = {}
    if summary_path.exists():
        try:
            prior = json.loads(summary_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            prior = {}
    n = args.n_users or max(1, int((prior.get("c3") or {}).get("capacity", 0) * 0.5))
    stop: dict[str, float] = {}

    async def stopper(t0: float) -> None:
        await asyncio.sleep(max(0.0, t0 + args.stop_at - time.time()))
        stop["epoch"] = time.time()
        print(f"[failover] t={stop['epoch'] - t0:.2f}s stop GPU 1 replica", flush=True)
        await asyncio.to_thread(run_shell, args.stop_cmd)

    print(f"[failover] N_f={n} for {args.failover_duration:g}s, stop at {args.stop_at:g}s", flush=True)
    with raw_path.open("a", encoding="utf-8") as output:
        t0 = time.time()
        level, rows = await asyncio.gather(
            run_level(config="failover", n=n, run=args.run, items=items, prompt=prompt,
                      output=output, warmup=0.0, duration=args.failover_duration),
            stopper(t0),
        )
        t0 = level[0]
        rows = level[1]
    restart_epoch = None
    if args.restart_cmd:
        restart_epoch = time.time()
        await asyncio.to_thread(run_shell, args.restart_cmd)

    stop_rel = stop["epoch"] - t0
    counts = {key: [0, 0] for key in ("0_30", "30_40", "40_90")}  # [errors, stream_broken]
    for row in rows:
        start_rel = to_epoch(row["t_start"]) - t0
        end_rel = to_epoch(row["t_end"]) - t0 if row.get("t_end") else None
        if start_rel < 30 and not (end_rel is not None and end_rel <= stop_rel):
            key = "30_40"  # started before the stop, still streaming when it happened
        elif start_rel < 30:
            key = "0_30"
        elif start_rel < 40:
            key = "30_40"
        else:
            key = "40_90"
        if is_error(row):
            counts[key][0] += 1
        if row.get("stream_broken"):
            counts[key][1] += 1
    result = {"n_users": n, "requests": len(rows)}
    for key, (errors, broken) in counts.items():
        result[f"errors_{key}"] = errors
    for key, (errors, broken) in counts.items():
        result[f"stream_broken_{key}"] = broken
    result["pass"] = counts["40_90"][0] == 0
    timeline = {
        "tag": TAG,
        "t0_utc": utc_iso(t0),
        "stop_utc": utc_iso(stop["epoch"]),
        "restart_utc": utc_iso(restart_epoch),
        "stopped_upstreams": [value.strip() for value in args.stopped_upstreams.split(",") if value.strip()],
        "n_users": n,
    }
    (args.output_dir / "failover_timeline.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    prior.update({"tag": TAG, "failover": result})
    prior.setdefault("slo", {"ttft_p95_ms_max": SLO_TTFT_MS, "speed_p5_tps_min": SLO_SPEED_TPS, "error_rate_pct_max_exclusive": 1.0})
    summary_path.write_text(json.dumps(prior, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[failover] {json.dumps(result)}", flush=True)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", choices=("c1", "c2", "c3", "failover"), default="c3")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--prompt", type=Path, default=DEFAULT_PROMPT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--nonce", default=NONCE)
    parser.add_argument("--run", type=int, default=1)
    parser.add_argument("--levels", type=int, nargs="+", default=list(LEVELS))
    parser.add_argument("--warmup", type=float, default=WARMUP_SECONDS)
    parser.add_argument("--duration", type=float, default=MEASURE_SECONDS)
    parser.add_argument("--n-users", type=int, default=0, help="failover: N_f (default from summary c3 capacity)")
    parser.add_argument("--stop-cmd", default='kill "$(cat results/serving/vllm_gpu1.pid)"',
                        help="failover: shell command that stops the GPU 1 replica (port 8002)")
    parser.add_argument("--restart-cmd", default="", help="failover: shell command run after the window")
    parser.add_argument("--stopped-upstreams", default="127.0.0.1:8002")
    parser.add_argument("--stop-at", type=float, default=30.0)
    parser.add_argument("--failover-duration", type=float, default=90.0)
    args = parser.parse_args()
    if not args.levels or any(n < 1 or n > 512 for n in args.levels):
        parser.error("--levels must contain values between 1 and 512")
    if args.run < 1 or args.warmup < 0 or args.duration <= 0:
        parser.error("run must be >= 1, warmup >= 0, and duration > 0")
    return args


if __name__ == "__main__":
    try:
        _args = parse_args()
        asyncio.run(failover(_args) if _args.config == "failover" else benchmark(_args))
    except KeyboardInterrupt:
        sys.exit(130)
