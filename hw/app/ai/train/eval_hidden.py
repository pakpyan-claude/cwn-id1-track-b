#!/usr/bin/env python3
"""VoiceOfCustomer (problem 2, track B): run the hidden eval set through NGINX (HOMEWORK step C2).

Phase ``eval``, on the rented machine, after ``eval_val.py``:

  AI_API_KEY=... python3 ai/train/eval_hidden.py --hidden ~/hidden_eval
    * reads hidden_eval/manifest.csv (id, sha256) and checks every file's sha256 first
    * text = UTF-8 file, stripped, first 500 characters (the same rule as training and the web)
    * sends the 200 texts in ORDER (sha256(f"{NONCE}:{id}")), 1 request per text, 4 at a time,
      to http://127.0.0.1:8080/v1/chat/completions (NGINX of config 3), no retry
    * round 1 model Qwen/Qwen3-4B-Instruct-2507 (no adapter) -> results/quality/baseline_predictions.jsonl
      round 2 model voc (base + LoRA)                         -> results/quality/predictions.jsonl
      same prompt.md, temperature 0, max_tokens 16 (eval_val.http_one, the code used for validation)
    * failed requests (HTTP != 200, > 60 s, unparsable answer) keep their line with answer = null and
      error set: counted as wrong, never dropped or resent
    * copies manifest.csv to results/quality/manifest.csv (the only hidden_eval file to commit)

The hidden set has no labels: lines follow the predictions.jsonl schema without ``truth``.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
import eval_val as EV  # noqa: E402

QUALITY = C.HW_DIR / "results" / "quality"


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--hidden", required=True, help="folder with <id>.txt and manifest.csv")
    p.add_argument("--out-dir", default=str(QUALITY))
    p.add_argument("--prompt", default=str(C.DEFAULT_RESULTS_DIR / "prompt.md"))
    p.add_argument("--models", default="baseline,trained")
    p.add_argument("--base-url", default=os.environ.get("EVAL_BASE_URL", "http://127.0.0.1:8080"))
    p.add_argument("--api-key", default=os.environ.get("AI_API_KEY", ""))
    p.add_argument("--max-tokens", type=int, default=C.MAX_TOKENS)
    p.add_argument("--concurrency", type=int, default=4)
    p.add_argument("--timeout", type=float, default=60.0)
    return p.parse_args(argv)


def load_hidden(folder: Path) -> list[C.Example]:
    rows = C.read_csv(folder / "manifest.csv")
    bad = [r["id"] for r in rows if C.sha256_file(folder / f"{r['id']}.txt") != r["sha256"]]
    if bad:
        raise SystemExit(f"sha256 mismatch for {len(bad)} files, e.g. {bad[:3]}")
    ids = [r["id"] for r in rows]
    if len(set(ids)) != len(ids):
        raise SystemExit("duplicate ids in manifest.csv")
    order = sorted(ids, key=lambda i: hashlib.sha256(f"{C.NONCE}:{i}".encode()).hexdigest())
    out = []
    for i in order:
        text = C.normalize_text((folder / f"{i}.txt").read_text(encoding="utf-8"))
        out.append(C.Example(id=i, text=text, label=""))
    return out


def main(argv=None) -> None:
    a = parse_args(argv)
    folder = Path(a.hidden).expanduser()
    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    items = load_hidden(folder)
    shutil.copyfile(folder / "manifest.csv", out_dir / "manifest.csv")
    system_prompt = C.load_prompt(a.prompt)
    if not a.api_key:
        print("warning: AI_API_KEY is empty; NGINX will answer 401", file=sys.stderr)
    files = {"baseline": "baseline_predictions.jsonl", "trained": "predictions.jsonl"}
    names = {"baseline": EV.MODEL_NAMES["baseline"], "trained": EV.MODEL_NAMES["trained"]}
    summary = {}
    for key in [m.strip() for m in a.models.split(",") if m.strip()]:
        path = out_dir / files[key]
        t0 = time.time()
        with open(path, "w", encoding="utf-8") as fh, ThreadPoolExecutor(max_workers=a.concurrency) as pool:
            # map keeps ORDER in the file; lines are flushed as they finish so the dashboard can count
            for row in pool.map(lambda ex: EV.http_one(a, names[key], key, system_prompt, ex), items):
                row.pop("truth", None)
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                fh.flush()
        rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
        summary[key] = {
            "rows": len(rows),
            "errors": sum(1 for r in rows if r["error"]),
            "labels": dict(Counter((r["answer"] or {}).get("label") for r in rows)),
            "upstreams": dict(Counter(r["x_upstream"] for r in rows)),
            "seconds": round(time.time() - t0, 1),
        }
        print(f"[eval_hidden] {key} ({names[key]}): {json.dumps(summary[key], ensure_ascii=False)}", flush=True)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
