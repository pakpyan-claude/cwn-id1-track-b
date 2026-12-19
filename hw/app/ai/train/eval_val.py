#!/usr/bin/env python3
"""Validation predictions of Baseline and the trained model -> val_predictions.jsonl (M3).

Both models use the same system prompt (results/train/prompt.md), ``temperature 0``
and ``max_tokens 16``; raw -> answer is the DESIGN.md section 5 conversion in
common.parse_completion (the same rule as the web and the hidden-set eval).

Backends
  http  (default, phase ``eval`` on the rented node) — 1 request per row through
        NGINX ``POST <base-url>/v1/chat/completions``, 4 in flight, no retries;
        model ``Qwen/Qwen3-4B-Instruct-2507`` = Baseline, ``voc`` = base + LoRA.
        X-Request-Id / X-Upstream are recorded exactly as received.
  local transformers greedy decoding (smoke test / no vLLM). Baseline = the same
        PeftModel with the adapter disabled. request_id is a locally generated
        32-hex id and x_upstream is ``local:transformers``.

    python app/ai/train/eval_val.py                       # http, AI_API_KEY from env
    python app/ai/train/eval_val.py --backend local       # transformers on this box
    python app/ai/train/eval_val.py --score-only          # recompute metrics from the file
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

MODEL_NAMES = {"baseline": C.BASE_MODEL, "trained": "voc"}


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--backend", choices=["http", "local"], default="http")
    p.add_argument("--models", default="baseline,trained", help="comma list of baseline,trained")
    p.add_argument("--results-dir", default=str(C.DEFAULT_RESULTS_DIR))
    p.add_argument("--split", default=None, help="default <results-dir>/split.json")
    p.add_argument("--prompt", default=None, help="default <results-dir>/prompt.md")
    p.add_argument("--dataset", default=C.DATASET_ID, help="HF id or local dir with validation.jsonl")
    p.add_argument("--out", default=None, help="default <results-dir>/val_predictions.jsonl")
    p.add_argument("--max-tokens", type=int, default=C.MAX_TOKENS)
    # http
    p.add_argument("--base-url", default=os.environ.get("EVAL_BASE_URL", "http://127.0.0.1:8080"))
    p.add_argument("--api-key", default=os.environ.get("AI_API_KEY", ""))
    p.add_argument("--baseline-model-name", default=MODEL_NAMES["baseline"])
    p.add_argument("--trained-model-name", default=MODEL_NAMES["trained"])
    p.add_argument("--concurrency", type=int, default=4)
    p.add_argument("--timeout", type=float, default=60.0)
    # local
    p.add_argument("--model", default=C.BASE_MODEL, help="local backend: base model id or dir")
    p.add_argument("--adapter", default=None, help="local backend: default <results-dir>/adapter")
    p.add_argument("--batch-size", type=int, default=16)
    # scoring
    p.add_argument("--score-only", action="store_true", help="only recompute metrics from --out")
    p.add_argument("--metrics-out", default=None, help="optional JSON file for the metric summary")
    a = p.parse_args(argv)
    rd = Path(a.results_dir)
    a.split = a.split or str(rd / "split.json")
    a.prompt = a.prompt or str(rd / "prompt.md")
    a.out = a.out or str(rd / "val_predictions.jsonl")
    a.adapter = a.adapter or str(rd / "adapter")
    a.models = [m.strip() for m in a.models.split(",") if m.strip()]
    for m in a.models:
        if m not in MODEL_NAMES:
            raise SystemExit(f"unknown model {m!r}; use baseline,trained")
    return a


def make_row(model_key: str, ex: C.Example, *, request_id, x_upstream, t_send, t_recv, status,
             raw, answer, error) -> dict[str, Any]:
    return {
        "tag": C.TAG,
        "id": ex.id,
        "model": model_key,
        "request_id": request_id,
        "x_upstream": x_upstream,
        "t_send": t_send,
        "t_recv": t_recv,
        "status": status,
        "raw": raw,
        "answer": answer,
        "truth": {"label": ex.label, "conf_pct": 100},
        "error": error,
    }


# --------------------------------------------------------------------------- #
# HTTP backend (NGINX -> vLLM)
# --------------------------------------------------------------------------- #
def http_one(args, model_name: str, model_key: str, system_prompt: str, ex: C.Example) -> dict[str, Any]:
    body = json.dumps({
        "model": model_name,
        "messages": C.build_messages(system_prompt, ex.text),
        "temperature": 0,
        "max_tokens": args.max_tokens,
        "logprobs": True,
        "top_logprobs": 1,
        "stream": False,
    }, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(args.base_url.rstrip("/") + "/v1/chat/completions", data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "Authorization": f"Bearer {args.api_key}"})
    empty_raw = {"text": None, "logprobs": [], "completion_tokens": None}
    t_send = C.utc_now_iso()
    status, headers, payload, error = 0, {}, None, None
    try:
        with urllib.request.urlopen(req, timeout=args.timeout) as resp:
            status, headers = resp.status, resp.headers
            payload = resp.read()
    except urllib.error.HTTPError as e:
        status, headers = e.code, e.headers
        try:
            payload = e.read()
        except Exception:  # noqa: BLE001
            payload = None
        error = f"http_{e.code}"
    except TimeoutError:
        error = "timeout"
    except urllib.error.URLError as e:
        error = "timeout" if "timed out" in str(e.reason) else f"connect_error: {e.reason}"
    except OSError as e:  # connection reset, etc.
        error = f"connect_error: {e}"
    t_recv = C.utc_now_iso()
    request_id = headers.get("X-Request-Id") if headers else None
    x_upstream = headers.get("X-Upstream") if headers else None
    raw, answer = empty_raw, None
    if error is None and status == 200:
        try:
            data = json.loads(payload)
            choice = data["choices"][0]
            text = choice["message"]["content"]
            tokens = ((choice.get("logprobs") or {}).get("content")) or []
            n_completion = (data.get("usage") or {}).get("completion_tokens")
            raw, answer, error = C.parse_completion(text, tokens, n_completion)
        except (ValueError, KeyError, IndexError, TypeError) as e:
            error = f"bad_response: {type(e).__name__}"
    elif error is None:
        error = f"http_{status}"
    return make_row(model_key, ex, request_id=request_id, x_upstream=x_upstream, t_send=t_send,
                    t_recv=t_recv, status=status, raw=raw, answer=answer, error=error)


def run_http(args, system_prompt: str, val: list[C.Example]) -> list[dict[str, Any]]:
    if not args.api_key:
        print("warning: AI_API_KEY is empty; NGINX will answer 401", file=sys.stderr)
    rows: list[dict[str, Any]] = []
    for key in args.models:
        name = args.baseline_model_name if key == "baseline" else args.trained_model_name
        t0 = time.time()
        with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
            part = list(pool.map(lambda ex: http_one(args, name, key, system_prompt, ex), val))
        n_err = sum(1 for r in part if r["error"])
        print(f"[eval_val] {key} ({name}): {len(part)} rows, {n_err} errors, {time.time() - t0:.1f}s",
              flush=True)
        rows += part
    return rows


# --------------------------------------------------------------------------- #
# Local backend (transformers)
# --------------------------------------------------------------------------- #
def run_local(args, system_prompt: str, val: list[C.Example]) -> list[dict[str, Any]]:
    import contextlib

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    C.set_all_seeds(C.SEED)
    cuda = torch.cuda.is_available()
    device = torch.device("cuda", 0) if cuda else torch.device("cpu")
    dtype = torch.bfloat16 if cuda and torch.cuda.is_bf16_supported() else torch.float32
    tokenizer = AutoTokenizer.from_pretrained(args.model)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    model = AutoModelForCausalLM.from_pretrained(args.model, dtype=dtype,
                                                 device_map={"": device} if cuda else None)
    if "trained" in args.models:
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, args.adapter)
    model.to(device).eval()
    prompts = [C.encode_prompt(tokenizer, system_prompt, ex.text) for ex in val]
    rows: list[dict[str, Any]] = []
    for key in args.models:
        ctx = model.disable_adapter() if (key == "baseline" and "trained" in args.models) else contextlib.nullcontext()
        t0 = time.time()
        with ctx:
            for s in range(0, len(val), args.batch_size):
                chunk = list(range(s, min(len(val), s + args.batch_size)))
                t_send = C.utc_now_iso()
                gens = C.generate_greedy(model, tokenizer, [prompts[i] for i in chunk],
                                         max_new_tokens=args.max_tokens, batch_size=len(chunk), device=device)
                t_recv = C.utc_now_iso()
                for i, g in zip(chunk, gens):
                    raw, answer, error = C.parse_completion(g["text"], g["tokens"], g["completion_tokens"])
                    rows.append(make_row(key, val[i], request_id=uuid.uuid4().hex,
                                         x_upstream="local:transformers", t_send=t_send, t_recv=t_recv,
                                         status=200, raw=raw, answer=answer, error=error))
        print(f"[eval_val] {key} (local): {len(val)} rows, {time.time() - t0:.1f}s", flush=True)
    return rows


# --------------------------------------------------------------------------- #
# Scoring
# --------------------------------------------------------------------------- #
def score(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in ("baseline", "trained"):
        part = [r for r in rows if r["model"] == key]
        if not part:
            continue
        ids = [r["id"] for r in part]
        if len(set(ids)) != len(ids):
            raise ValueError(f"{key}: duplicate ids in predictions")
        truth = [r["truth"]["label"] for r in part]
        pred = [(r["answer"] or {}).get("label") if r["answer"] else None for r in part]
        m = C.compute_metrics(truth, pred)
        m.pop("per_class")
        m.pop("macro_f1_raw")
        m["errors"] = sum(1 for r in part if r["error"])
        out[key] = m
    if "baseline" in out and "trained" in out:
        out["delta_macro_f1"] = C.round_half_up(out["trained"]["macro_f1"] - out["baseline"]["macro_f1"], 3)
    return out


def main(argv=None) -> None:
    args = parse_args(argv)
    out_path = Path(args.out)
    if args.score_only:
        rows = [json.loads(line) for line in out_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    else:
        system_prompt = C.load_prompt(args.prompt)
        val = C.load_examples(args.split, args.dataset)["val"]
        rows = run_http(args, system_prompt, val) if args.backend == "http" else run_local(args, system_prompt, val)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = Path(str(out_path) + ".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        tmp.replace(out_path)
        print(f"[eval_val] wrote {len(rows)} rows -> {out_path}", flush=True)
    summary = score(rows)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.metrics_out:
        C.write_json(args.metrics_out, summary)


if __name__ == "__main__":
    main()
