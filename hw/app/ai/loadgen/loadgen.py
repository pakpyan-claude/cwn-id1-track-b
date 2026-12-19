#!/usr/bin/env python3
"""Streaming capacity benchmark for the VoiceOfCustomer track B service.

Run on the GPU host, where NGINX listens on 127.0.0.1:8080. Each invocation
benchmarks one serving configuration (c1, c2, or c3); reconfigure the service
between invocations. Inputs are the hidden_eval manifest and its id-named files.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import json
import math
import os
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
        items.append((item_id, path.read_text(encoding="utf-8")))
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


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", choices=("c1", "c2", "c3"), default="c3")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--prompt", type=Path, default=DEFAULT_PROMPT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--nonce", default=NONCE)
    parser.add_argument("--run", type=int, default=1)
    parser.add_argument("--levels", type=int, nargs="+", default=list(LEVELS))
    parser.add_argument("--warmup", type=float, default=WARMUP_SECONDS)
    parser.add_argument("--duration", type=float, default=MEASURE_SECONDS)
    args = parser.parse_args()
    if not args.levels or any(n < 1 or n > 512 for n in args.levels):
        parser.error("--levels must contain values between 1 and 512")
    if args.run < 1 or args.warmup < 0 or args.duration <= 0:
        parser.error("run must be >= 1, warmup >= 0, and duration > 0")
    return args


if __name__ == "__main__":
    try:
        asyncio.run(benchmark(parse_args()))
    except KeyboardInterrupt:
        sys.exit(130)
