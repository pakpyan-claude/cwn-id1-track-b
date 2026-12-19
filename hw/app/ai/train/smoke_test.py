#!/usr/bin/env python3
"""CPU smoke test for train.py + eval_val.py (B10) — no download, no GPU.

1. builds, in --work-dir (default /tmp/voc-b10-smoke):
   * a tiny Qwen3ForCausalLM (2 layers, hidden 64) from a local config, with a
     byte-level BPE tokenizer trained on the synthetic corpus and a ChatML template
   * synthetic Thai texts in the wisesight layout (texts, category) + split.json
     (same id/sha256 rule as prepare_data.py) + prompt.md (PROMPT parsed from
     prepare_data.py, so the prompt is the real one)
2. runs train.py (1 process, 2 epochs) and, with --ddp, torchrun 2 processes (gloo)
3. runs eval_val.py --backend local, --backend http against a stub vLLM/NGINX
   server, and --score-only
4. checks every output file against the HOMEWORK formats

    python app/ai/train/smoke_test.py [--ddp] [--work-dir DIR]
"""

from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tarfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common as C  # noqa: E402

TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")
HEX32 = re.compile(r"^[0-9a-f]{32}$")
PRED_KEYS = {"tag", "id", "model", "request_id", "x_upstream", "t_send", "t_recv", "status",
             "raw", "answer", "truth", "error"}

CHATML = ("{%- for message in messages %}{{- '<|im_start|>' + message['role'] + '\\n' + message['content']"
          " + '<|im_end|>' + '\\n' }}{%- endfor %}{%- if add_generation_prompt %}"
          "{{- '<|im_start|>assistant\\n' }}{%- endif %}")

PHRASES = {
    0: ["ชอบมากเลยค่ะ", "ดีมาก ประทับใจ", "สินค้าคุณภาพดี ส่งไว", "บริการดีเยี่ยม", "คุ้มค่ามาก ๆ"],
    1: ["วันนี้ไปห้างมา", "โปรโมชั่นเริ่มวันที่ 5", "ร้านเปิด 10 โมง", "ข่าวประชาสัมพันธ์", "รุ่นใหม่ออกเดือนหน้า"],
    2: ["แย่มาก", "ส่งช้ามาก ไม่พอใจ", "เสียตั้งแต่วันแรก", "บริการแย่ โทรไม่ติด", "ผิดหวังสุด ๆ"],
    3: ["มีสีดำไหมคะ", "ราคาเท่าไหร่ครับ", "ส่งต่างจังหวัดได้มั้ย", "ใช้ยังไงคะ?", "รับประกันกี่ปีครับ"],
}
FILLER = ["นะ", "ครับ", "ค่ะ", "เลย", "จริง ๆ", "555", "แอร์", "ตู้เย็น", "พัดลม", "ทีวี", "!!", "^^"]


def prompt_from_prepare_data() -> str:
    tree = ast.parse((HERE / "prepare_data.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "PROMPT" for t in node.targets):
            return ast.literal_eval(node.value)
    raise RuntimeError("PROMPT not found in prepare_data.py")


def synth_rows(rng: random.Random, n: int) -> list[dict]:
    rows = []
    weights = [0.2, 0.45, 0.25, 0.10]
    for i in range(n):
        cat = rng.choices(range(4), weights=weights)[0]
        parts = [rng.choice(PHRASES[cat])] + rng.sample(FILLER, rng.randint(0, 3))
        text = " ".join(parts)
        if i % 17 == 0:
            text = "  " + text + " \n"                      # whitespace to strip
        if i == 5:
            text = text + " " + "ยาวมาก" * 120               # > 500 chars, must be cut
        rows.append({"texts": text, "category": cat})
    return rows


def build_fixtures(work: Path) -> None:
    """Runs in a child process (keeps the parent free of torch)."""
    import torch
    from tokenizers import Tokenizer, decoders, models, pre_tokenizers, trainers
    from transformers import GenerationConfig, PreTrainedTokenizerFast, Qwen3Config, Qwen3ForCausalLM

    rng = random.Random(C.SEED)
    data = work / "data"
    res = work / "results"
    model_dir = work / "tiny-qwen3"
    for p in (data, res, model_dir):
        p.mkdir(parents=True, exist_ok=True)
    src = {"train": synth_rows(rng, 120), "validation": synth_rows(rng, 60)}
    for split, rows in src.items():
        with open(data / f"{split}.jsonl", "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    split = {"dataset": "synthetic-smoke", "seed": C.SEED}
    for key, ds, count in (("train", "train", 64), ("validation", "validation", 32)):
        idx = sorted(random.Random(C.SEED).sample(range(len(src[ds])), count))
        split[key] = [{"id": i, "sha256": hashlib.sha256(C.normalize_text(src[ds][i]["texts"]).encode()).hexdigest()}
                      for i in idx]
    (res / "split.json").write_text(json.dumps(split, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    prompt = prompt_from_prepare_data()
    (res / "prompt.md").write_text(prompt + "\n", encoding="utf-8")

    corpus = [prompt] * 20 + [r["texts"] for rows in src.values() for r in rows]
    corpus += [C.answer_text(lab) for lab in C.LABELS] * 50 + ["system user assistant"] * 20
    tok = Tokenizer(models.BPE())
    tok.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
    tok.decoder = decoders.ByteLevel()
    tok.train_from_iterator(corpus, trainers.BpeTrainer(
        vocab_size=1500, special_tokens=["<|endoftext|>", "<|im_start|>", "<|im_end|>"],
        initial_alphabet=pre_tokenizers.ByteLevel.alphabet(), show_progress=False))
    fast = PreTrainedTokenizerFast(tokenizer_object=tok, eos_token="<|im_end|>", pad_token="<|endoftext|>")
    fast.chat_template = CHATML
    fast.save_pretrained(model_dir)

    torch.manual_seed(C.SEED)
    cfg = Qwen3Config(vocab_size=len(fast), hidden_size=64, intermediate_size=128, num_hidden_layers=2,
                      num_attention_heads=4, num_key_value_heads=2, head_dim=16,
                      max_position_embeddings=2048, tie_word_embeddings=True,
                      eos_token_id=fast.eos_token_id, pad_token_id=fast.pad_token_id,
                      bos_token_id=None)
    model = Qwen3ForCausalLM(cfg)
    # Short "instruct" pre-training of the base: always answer {"label": "neu"} in the
    # exact format. Baseline then emits valid JSON with logprobs (like the real model)
    # and the LoRA run has a real signal to learn (the label from the text).
    items = []
    for r in src["train"]:
        p_ids = C.encode_prompt(fast, prompt, C.normalize_text(r["texts"]))
        items.append((p_ids, C.encode_answer(fast, "neu")))
    opt = torch.optim.AdamW(model.parameters(), lr=1e-2)
    prng = random.Random(C.SEED)
    model.train()
    for _ in range(60):
        batch = prng.sample(items, 16)
        width = max(len(p) + len(a) for p, a in batch)
        ids = torch.full((16, width), fast.pad_token_id)
        lab = torch.full((16, width), -100)
        att = torch.zeros((16, width), dtype=torch.long)
        for i, (p, a) in enumerate(batch):
            ids[i, : len(p) + len(a)] = torch.tensor(p + a)
            att[i, : len(p) + len(a)] = 1
            lab[i, len(p): len(p) + len(a)] = torch.tensor(a)
        model(input_ids=ids, attention_mask=att, labels=lab).loss.backward()
        opt.step()
        opt.zero_grad()
    model.eval()
    model.generation_config = GenerationConfig(eos_token_id=fast.eos_token_id, pad_token_id=fast.pad_token_id)
    model.save_pretrained(model_dir)

    # Unit check: train.AnswerOnlyLM (lm_head only at answer positions) must give the
    # same loss as transformers' own shifted causal-LM loss with labels=-100 on the prompt.
    import train as T
    from peft import LoraConfig, get_peft_model

    peft_model = get_peft_model(Qwen3ForCausalLM.from_pretrained(model_dir), LoraConfig(
        r=4, lora_alpha=8, target_modules=["q_proj", "v_proj"], task_type="CAUSAL_LM"))
    batch = T.collate(items[:5], fast.pad_token_id, torch.device("cpu"))
    with torch.no_grad():
        ours = float(T.AnswerOnlyLM(peft_model)(**batch))
        ref = float(peft_model(**batch).loss)
    (work / "unit.json").write_text(json.dumps({"answer_only_loss": ours, "hf_loss": ref}))
    print(f"[smoke] fixtures in {work} · vocab {len(fast)} · params {sum(p.numel() for p in model.parameters()):,}")


# --------------------------------------------------------------------------- #
# Stub NGINX + vLLM (OpenAI chat completions) for the http backend
# --------------------------------------------------------------------------- #
class StubHandler(BaseHTTPRequestHandler):
    counter = 0
    lock = threading.Lock()

    def log_message(self, *a):  # silence
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(n))
        with StubHandler.lock:
            StubHandler.counter += 1
            k = StubHandler.counter
        rid = hashlib.md5(f"rid{k}".encode()).hexdigest()
        if self.headers.get("Authorization") != "Bearer smoke-key":
            return self._send(401, {"error": "unauthorized"}, rid)
        assert body["temperature"] == 0 and body["max_tokens"] == 16 and body["logprobs"] is True
        text = body["messages"][1]["content"]
        if k % 13 == 0:
            return self._send(500, {"error": "boom"}, rid)
        label = "q" if ("ไหม" in text or "มั้ย" in text or "?" in text) else ("neg" if "แย่" in text else "neu")
        if k % 11 == 0:
            content, toks = "label: neg", [{"token": "label: neg", "logprob": -0.1}]
        else:
            value_toks = [{"token": "ne", "logprob": -0.05}, {"token": "u", "logprob": -0.01}] \
                if label == "neu" else [{"token": label, "logprob": -0.0712}]
            toks = [{"token": '{"', "logprob": -0.0001}, {"token": "label", "logprob": 0.0},
                    {"token": '":', "logprob": 0.0}, {"token": ' "', "logprob": -0.0002}] + value_toks + \
                   [{"token": '"}', "logprob": 0.0}]
            content = "".join(t["token"] for t in toks)
        model = body["model"]
        self._send(200, {"model": model, "choices": [{"message": {"role": "assistant", "content": content},
                                                      "logprobs": {"content": toks}, "finish_reason": "stop"}],
                         "usage": {"completion_tokens": len(toks) + 1}}, rid)

    def _send(self, code, obj, rid):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Request-Id", rid)
        self.send_header("X-Upstream", "127.0.0.1:8001" if StubHandler.counter % 2 else "127.0.0.1:8002")
        self.end_headers()
        self.wfile.write(data)


# --------------------------------------------------------------------------- #
# Checks
# --------------------------------------------------------------------------- #
class Checker:
    def __init__(self) -> None:
        self.failures: list[str] = []
        self.passed = 0

    def ok(self, cond: bool, msg: str) -> None:
        if cond:
            self.passed += 1
        else:
            self.failures.append(msg)
            print(f"[smoke] FAIL {msg}", flush=True)


def check_train_outputs(ch: Checker, res: Path, ckpt: Path, epochs: int, label: str) -> None:
    for name in ("train-log.csv", "val-log.csv", "train-config.json", "model-card.json", "curves.png",
                 "adapter.tar.gz", "adapter/adapter_config.json", "adapter/adapter_model.safetensors"):
        ch.ok((res / name).is_file() and (res / name).stat().st_size > 0, f"{label}: {name} exists")
    cfg = json.loads((res / "train-config.json").read_text())
    with open(res / "train-log.csv", newline="") as fh:
        rows = list(csv.reader(fh))
    ch.ok(rows[0] == C.TRAIN_LOG_HEADER, f"{label}: train-log header {rows[0]}")
    body = rows[1:]
    ch.ok(len(body) == cfg["total_steps"] == cfg["completed_steps"],
          f"{label}: train-log has 1 row per optimizer step ({len(body)} vs {cfg['total_steps']})")
    ch.ok([int(r[2]) for r in body] == list(range(1, len(body) + 1)), f"{label}: steps consecutive")
    ch.ok(all(r[0] == C.TAG and TS_RE.match(r[1]) for r in body), f"{label}: train-log tag/ts_utc")
    ch.ok(all(math.isfinite(float(r[4])) and float(r[5]) >= 0 and float(r[6]) >= 0 for r in body),
          f"{label}: train-log numeric fields")
    ch.ok(abs(float(body[-1][3]) - epochs) < 1e-6, f"{label}: last epoch value = {epochs}")
    losses = [float(r[4]) for r in body]
    ch.ok(sum(losses[-4:]) / 4 < sum(losses[:4]) / 4,
          f"{label}: train_loss decreases ({losses[0]:.4f} -> {losses[-1]:.4f})")
    with open(res / "val-log.csv", newline="") as fh:
        vrows = list(csv.reader(fh))
    ch.ok(vrows[0] == C.VAL_LOG_HEADER, f"{label}: val-log header")
    ch.ok([int(r[2]) for r in vrows[1:]] == list(range(1, epochs + 1)), f"{label}: val-log 1 row per epoch")
    ch.ok(all(r[0] == C.TAG and TS_RE.match(r[1]) and 0 <= float(r[5]) <= 1 and re.match(r"^\d\.\d{3}$", r[5])
              for r in vrows[1:]), f"{label}: val-log tag/ts/val_metric(3dp)")
    for k in ("tag", "base_model", "method", "seed", "epochs", "batch_size", "learning_rate", "lora_rank",
              "gpus", "selected_checkpoint"):
        ch.ok(k in cfg and cfg[k] is not None, f"{label}: train-config has {k}")
    ch.ok(cfg["seed"] == C.SEED and cfg["tag"] == C.TAG and cfg["method"] == "lora", f"{label}: seed/tag/method")
    ch.ok((ckpt / cfg["selected_checkpoint"]).is_dir(), f"{label}: selected checkpoint dir exists")
    best = max(cfg["checkpoints"], key=lambda c: (c["val_metric_raw"], -c["val_loss"], -c["step"]))
    ch.ok(best["name"] == cfg["selected_checkpoint"], f"{label}: selection = best val macro_f1")
    val_by_step = {int(r[3]): r for r in vrows[1:]}
    ch.ok(all(f"{c['val_metric']:.3f}" == val_by_step[c["step"]][5] for c in cfg["checkpoints"]),
          f"{label}: config checkpoints match val-log")
    card = json.loads((res / "model-card.json").read_text())
    for k in ("tag", "base_model", "train_seconds", "best_epoch", "files"):
        ch.ok(k in card, f"{label}: model-card has {k}")
    f0 = card["files"][0]
    tar_path = res / "adapter.tar.gz"
    ch.ok(f0["name"] == "adapter.tar.gz" and f0["sha256"] == C.sha256_file(tar_path)
          and f0["bytes"] == tar_path.stat().st_size, f"{label}: model-card sha256/bytes of adapter.tar.gz")
    ch.ok(card["best_epoch"] == cfg["selected_epoch"], f"{label}: best_epoch consistent")
    with tarfile.open(tar_path) as tar:
        names = tar.getnames()
    ch.ok({"adapter/adapter_config.json", "adapter/adapter_model.safetensors"} <= set(names),
          f"{label}: tar members {names}")
    again = res / "adapter.again.tar.gz"
    C.make_deterministic_targz(res / "adapter", again)
    ch.ok(C.sha256_file(again) == f0["sha256"], f"{label}: adapter.tar.gz is reproducible")
    again.unlink()
    ch.ok((ckpt / cfg["selected_checkpoint"] / "adapter_model.safetensors").read_bytes()
          == (res / "adapter" / "adapter_model.safetensors").read_bytes(), f"{label}: adapter = selected ckpt")
    ch.ok((res / "curves.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n", f"{label}: curves.png is PNG")


def check_predictions(ch: Checker, path: Path, split_path: Path, label: str, models=("baseline", "trained"),
                      local: bool = True) -> None:
    split = C.load_split(split_path)
    val_ids = [str(e["id"]) for e in split["val"]]
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    ch.ok(len(rows) == len(models) * len(val_ids), f"{label}: {len(rows)} rows")
    for m in models:
        ids = [r["id"] for r in rows if r["model"] == m]
        ch.ok(sorted(ids) == sorted(val_ids) and len(set(ids)) == len(ids), f"{label}: {m} has every val id once")
    bad = []
    for r in rows:
        problems = []
        if set(r) != PRED_KEYS:
            problems.append(f"keys {sorted(set(r) ^ PRED_KEYS)}")
        if r["tag"] != C.TAG or not isinstance(r["id"], str) or r["model"] not in models:
            problems.append("tag/id/model")
        if not (TS_RE.match(r["t_send"]) and TS_RE.match(r["t_recv"])) or not isinstance(r["status"], int):
            problems.append("time/status")
        if r["request_id"] is not None and not HEX32.match(r["request_id"]):
            problems.append("request_id")
        if local and (r["request_id"] is None or r["x_upstream"] != "local:transformers"):
            problems.append("local request_id/x_upstream")
        if not (isinstance(r["truth"], dict) and r["truth"].get("label") in C.LABELS):
            problems.append("truth")
        raw = r["raw"]
        if not (isinstance(raw, dict) and {"text", "logprobs", "completion_tokens"} <= set(raw)):
            problems.append("raw keys")
        if r["answer"] is None:
            if not r["error"]:
                problems.append("null answer without error")
        else:
            if r["error"] is not None:
                problems.append("answer with error")
            lab = json.loads(raw["text"])["label"].strip().lower()
            if r["answer"] != {"label": lab, "conf_pct": C.conf_pct_from_logprobs(raw["logprobs"])}:
                problems.append("answer not recomputable from raw")
            if not raw["logprobs"]:
                problems.append("missing logprobs")
            m = C.LABEL_VALUE_RE.search(raw["text"])
            if m and "".join(t["token"] for t in raw["logprobs"]).find(m.group(1)) < 0:
                problems.append("logprob tokens do not cover label value")
        if problems:
            bad.append((r["model"], r["id"], problems))
    ch.ok(not bad, f"{label}: per-row schema ok (bad: {bad[:3]})")


def run(cmd: list[str], env: dict, log_path: Path) -> None:
    print(f"[smoke] $ {' '.join(str(c) for c in cmd)}", flush=True)
    with open(log_path, "w") as fh:
        proc = subprocess.run([str(c) for c in cmd], env=env, stdout=fh, stderr=subprocess.STDOUT)
    tail = log_path.read_text(errors="replace").splitlines()[-25:]
    print("\n".join("    " + line for line in tail), flush=True)
    if proc.returncode != 0:
        raise SystemExit(f"[smoke] command failed ({proc.returncode}); full log: {log_path}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work-dir", default="/tmp/voc-b10-smoke")
    ap.add_argument("--ddp", action="store_true", help="also run torchrun --nproc_per_node 2 (gloo, CPU)")
    ap.add_argument("--build-only", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()
    work = Path(args.work_dir)
    if args.build_only:
        build_fixtures(work)
        return
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", OMP_NUM_THREADS="2",
               TOKENIZERS_PARALLELISM="false", CUDA_VISIBLE_DEVICES="")
    py = sys.executable
    run([py, __file__, "--build-only", "--work-dir", work], env, work / "build.log")

    model, data, res = work / "tiny-qwen3", work / "data", work / "results"
    unit = json.loads((work / "unit.json").read_text())
    unit_ok = abs(unit["answer_only_loss"] - unit["hf_loss"]) < 1e-5
    common_train = ["--model", model, "--dataset", data, "--batch-size", "4", "--per-device-batch-size", "2",
                    "--learning-rate", "2e-2", "--warmup-steps", "2", "--lora-rank", "8", "--lora-alpha", "16",
                    "--val-batch-size", "8", "--log-every", "8"]
    ch = Checker()
    ch.ok(unit_ok, f"answer-only loss == HF shifted loss {unit}")

    # 1) single process, 2 epochs (grad accumulation 2), default val mode
    run([py, HERE / "train.py", "--results-dir", res, "--epochs", "2", *common_train], env, work / "train.log")
    check_train_outputs(ch, res, res / "checkpoints", 2, "train/1proc")

    # 1b) time guard: limit already exceeded at step 1 -> stop, validate, save, select
    res_t = work / "results-timelimit"
    res_t.mkdir()
    for f in ("split.json", "prompt.md"):
        shutil.copy(res / f, res_t / f)
    run([py, HERE / "train.py", "--results-dir", res_t, "--epochs", "2", "--time-limit-min", "0",
         *common_train], env, work / "train_timelimit.log")
    cfg_t = json.loads((res_t / "train-config.json").read_text())
    ch.ok(cfg_t["stopped_early"] == "time_limit" and cfg_t["completed_steps"] == 1
          and len(C.read_csv(res_t / "train-log.csv")) == 1 and len(C.read_csv(res_t / "val-log.csv")) == 1
          and cfg_t["checkpoints"][0]["partial_epoch"] and cfg_t["selected_checkpoint"] == "checkpoint-1"
          and (res_t / "adapter.tar.gz").is_file() and (res_t / "model-card.json").is_file(),
          "time guard: stops after 1 step, still writes val-log/adapter/model-card")
    acfg = json.loads((res / "adapter" / "adapter_config.json").read_text())
    ch.ok(acfg["r"] == 8 and acfg["base_model_name_or_path"] == str(model)
          and set(acfg["target_modules"]) == {"q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj",
                                              "down_proj"}, "adapter_config: rank/targets/base id")

    # 2) eval_val local backend (Baseline = adapter disabled, trained = selected adapter)
    run([py, HERE / "eval_val.py", "--backend", "local", "--results-dir", res, "--dataset", data,
         "--model", model, "--batch-size", "8", "--metrics-out", work / "local-metrics.json"],
        env, work / "eval_local.log")
    check_predictions(ch, res / "val_predictions.jsonl", res / "split.json", "eval/local")
    lrows = [json.loads(x) for x in (res / "val_predictions.jsonl").read_text().splitlines()]
    for m in ("baseline", "trained"):
        n_ok = sum(1 for r in lrows if r["model"] == m and r["answer"] is not None)
        ch.ok(n_ok > 0, f"eval/local: {m} has valid answers ({n_ok})")
    lm = json.loads((work / "local-metrics.json").read_text())
    print(f"[smoke] val macro_f1 baseline {lm['baseline']['macro_f1']:.3f} -> trained "
          f"{lm['trained']['macro_f1']:.3f} (tiny model, synthetic data)", flush=True)
    run([py, HERE / "eval_val.py", "--score-only", "--results-dir", res, "--metrics-out", work / "score.json"],
        env, work / "score.log")
    ch.ok(json.loads((work / "score.json").read_text()) == json.loads((work / "local-metrics.json").read_text()),
          "score-only recomputes the same metrics")

    # 3) eval_val http backend against the stub NGINX/vLLM
    srv = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    http_out = work / "http_val_predictions.jsonl"
    run([py, HERE / "eval_val.py", "--backend", "http", "--results-dir", res, "--dataset", data,
         "--base-url", f"http://127.0.0.1:{srv.server_address[1]}", "--api-key", "smoke-key",
         "--out", http_out], env, work / "eval_http.log")
    srv.shutdown()
    check_predictions(ch, http_out, res / "split.json", "eval/http", local=False)
    hrows = [json.loads(x) for x in http_out.read_text().splitlines()]
    ch.ok(any(r["status"] == 500 and r["answer"] is None and r["error"] == "http_500" for r in hrows),
          "http: 500 recorded as error with null answer")
    ch.ok(any(r["status"] == 200 and r["error"] == "invalid_json" for r in hrows), "http: invalid JSON -> error")
    neu = [r for r in hrows if r["answer"] and r["answer"]["label"] == "neu"]
    ch.ok(all(len(r["raw"]["logprobs"]) == 2 and r["answer"]["conf_pct"] == math.floor(math.exp(-0.06) * 100)
              for r in neu) and neu, "http: neu = 2 tokens, conf from summed logprob")
    ch.ok(all(r["answer"]["conf_pct"] == 93 for r in hrows if r["answer"] and r["answer"]["label"] == "neg"),
          "http: neg conf_pct 93 (DESIGN example)")
    ch.ok(all(HEX32.match(r["request_id"]) and r["x_upstream"].startswith("127.0.0.1:") for r in hrows),
          "http: X-Request-Id / X-Upstream recorded")

    # 4) optional: DDP 2 processes (gloo), 1 epoch, val by greedy generation
    if args.ddp:
        res2 = work / "results-ddp"
        res2.mkdir()
        for f in ("split.json", "prompt.md"):
            shutil.copy(res / f, res2 / f)
        run([py, "-m", "torch.distributed.run", "--standalone", "--nproc_per_node", "2", HERE / "train.py",
             "--results-dir", res2, "--epochs", "1", "--val-mode", "generate", *common_train],
            env, work / "train_ddp.log")
        check_train_outputs(ch, res2, res2 / "checkpoints", 1, "train/ddp2")
        cfg2 = json.loads((res2 / "train-config.json").read_text())
        ch.ok(cfg2["world_size"] == 2 and cfg2["grad_accum"] == 1, "ddp: world 2, accum 1")
        # Same global batches => 2 ranks x 2 rows must reproduce 1 process x 2 rows x accum 2
        # step for step; it only does if DDP really all-reduces the LoRA gradients.
        res1 = work / "results-1proc-1ep"
        res1.mkdir()
        for f in ("split.json", "prompt.md"):
            shutil.copy(res / f, res1 / f)
        run([py, HERE / "train.py", "--results-dir", res1, "--epochs", "1", "--val-mode", "first-token",
             *common_train], env, work / "train_1proc_1ep.log")
        l1 = [float(r["train_loss"]) for r in C.read_csv(res1 / "train-log.csv")]
        l2 = [float(r["train_loss"]) for r in C.read_csv(res2 / "train-log.csv")]
        ch.ok(len(l1) == len(l2) and max(abs(a - b) for a, b in zip(l1, l2)) < 1e-4,
              f"ddp: per-step loss equals 1-process accumulation (max diff "
              f"{max(abs(a - b) for a, b in zip(l1, l2)):.2e})")
        v1, v2 = C.read_csv(res1 / "val-log.csv")[0], C.read_csv(res2 / "val-log.csv")[0]
        ch.ok(abs(float(v1["val_loss"]) - float(v2["val_loss"])) < 1e-4 and v1["val_metric"] == v2["val_metric"],
              f"ddp: val_loss/val_metric equal (first-token 1proc {v1['val_metric']} vs generate ddp "
              f"{v2['val_metric']})")

    print(f"[smoke] {ch.passed} checks passed, {len(ch.failures)} failed", flush=True)
    if ch.failures:
        raise SystemExit(1)
    print(f"[smoke] OK — outputs under {work}", flush=True)


if __name__ == "__main__":
    main()
