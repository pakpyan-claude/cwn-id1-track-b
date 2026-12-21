"""Shared helpers for VoiceOfCustomer training and validation (block B10).

Used by ``train.py`` and ``eval_val.py``. Everything that must be *identical*
between training, Baseline evaluation and the trained-model evaluation lives
here: constants, text normalisation, the chat messages, the assistant answer
format, the raw -> answer conversion (DESIGN.md section 5) and the metrics
(PROBLEM.md section 6).

Heavy libraries (torch / transformers / datasets) are imported lazily so that
``eval_val.py --backend http`` and ``--score-only`` run with the stdlib only.
"""

from __future__ import annotations

import csv
import datetime as _dt
import gzip
import hashlib
import io
import json
import math
import os
import random
import re
import tarfile
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any, Iterable, Sequence

# --------------------------------------------------------------------------- #
# Constants (PROBLEM.md · HOMEWORK.md · DECISION.md)
# --------------------------------------------------------------------------- #
TAG = "hw-1b-m8nn37"
NONCE = "m8nn372aosg5"
SEED = 368965357
BASE_MODEL = "Qwen/Qwen3-4B-Instruct-2507"
DATASET_ID = "pythainlp/wisesight_sentiment"
LABELS: tuple[str, ...] = ("pos", "neu", "neg", "q")
LABEL_BY_ID = {0: "pos", 1: "neu", 2: "neg", 3: "q"}
MAX_CHARS = 500
MAX_TOKENS = 16            # max_tokens for Baseline and trained model
TRAIN_SIZES = {"train": 21628, "validation": 2404}
TRAIN_COUNTS = {"train": 8000, "validation": 800}

TRAIN_LOG_HEADER = ["tag", "ts_utc", "step", "epoch", "train_loss", "lr", "gpu_mem_mb"]
VAL_LOG_HEADER = ["tag", "ts_utc", "epoch", "step", "val_loss", "val_metric"]

APP_DIR = Path(__file__).resolve().parents[2]       # .../app
HW_DIR = APP_DIR.parent                              # .../hw (parent of app/)
DEFAULT_RESULTS_DIR = Path(os.environ.get("RESULTS_DIR", HW_DIR / "results" / "train"))

LABEL_VALUE_RE = re.compile(r'"label"\s*:\s*"([^"]*)"')

assert SEED == int(hashlib.sha256(NONCE.encode()).hexdigest()[:8], 16), "SEED does not match NONCE"


# --------------------------------------------------------------------------- #
# Small utilities
# --------------------------------------------------------------------------- #
def utc_now_iso() -> str:
    """UTC ISO-8601 with milliseconds, e.g. 2026-12-20T08:15:30.123Z."""
    now = _dt.datetime.now(_dt.timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def round_half_up(value: float, ndigits: int) -> float:
    q = Decimal(1).scaleb(-ndigits)
    return float(Decimal(repr(float(value))).quantize(q, rounding=ROUND_HALF_UP))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str | os.PathLike) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def set_all_seeds(seed: int = SEED) -> None:
    """Seed python, numpy, torch (CPU + CUDA) and transformers."""
    random.seed(seed)
    os.environ.setdefault("PYTHONHASHSEED", str(seed))
    try:
        import numpy as np

        np.random.seed(seed % (2**32))
    except ImportError:  # pragma: no cover
        pass
    try:
        import torch

        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
    except ImportError:  # pragma: no cover
        pass
    try:
        from transformers import set_seed

        set_seed(seed)
    except ImportError:  # pragma: no cover
        pass


def write_json(path: str | os.PathLike, obj: Any) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


class CsvLog:
    """Append-only CSV that is flushed after every row (the live dashboard tails it)."""

    def __init__(self, path: str | os.PathLike, header: Sequence[str]):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.header = list(header)
        self._fh = open(self.path, "w", newline="", encoding="utf-8")
        self._w = csv.writer(self._fh)
        self._w.writerow(self.header)
        self._fh.flush()

    def write(self, row: dict[str, Any]) -> None:
        self._w.writerow([row[k] for k in self.header])
        self._fh.flush()
        os.fsync(self._fh.fileno())

    def close(self) -> None:
        self._fh.close()


def read_csv(path: str | os.PathLike) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


# --------------------------------------------------------------------------- #
# Data: prompt, split.json and rows
# --------------------------------------------------------------------------- #
def normalize_text(value: Any) -> str:
    """Same rule as prepare_data.py: strip surrounding whitespace, keep 500 chars."""
    if not isinstance(value, str):
        raise TypeError(f"expected str, got {type(value).__name__}")
    return value.strip()[:MAX_CHARS]


def load_prompt(path: str | os.PathLike) -> str:
    """System prompt from results/train/prompt.md (one prompt for every run)."""
    prompt = Path(path).read_text(encoding="utf-8").strip()
    if not prompt:
        raise ValueError(f"empty system prompt: {path}")
    return prompt


@dataclass(frozen=True)
class Example:
    id: str          # row number in the dataset split (string, as in predictions.jsonl)
    text: str        # normalised text (strip + 500 chars)
    label: str       # pos | neu | neg | q


def load_split(path: str | os.PathLike) -> dict[str, list[dict[str, Any]]]:
    """Return {"train": [...], "val": [...]} from split.json.

    HOMEWORK names the keys ``train``/``val``; prepare_data.py (B09) writes
    ``train``/``validation``. Both are accepted.
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    val = data.get("val", data.get("validation"))
    if "train" not in data or val is None:
        raise KeyError(f"{path}: split.json needs 'train' and 'val' (or 'validation')")
    return {"train": data["train"], "val": val}


def _open_source_split(source: str, split: str):
    """Rows of one dataset split, indexable by row number.

    ``source`` is either a Hugging Face dataset id (default, real run) or a
    local directory holding ``<split>.jsonl`` with ``texts``/``category``
    columns (smoke test / offline copy). The ``test`` split is never opened.
    """
    assert split in ("train", "validation"), "the test split must never be loaded"
    local = Path(source)
    if local.is_dir():
        with open(local / f"{split}.jsonl", encoding="utf-8") as fh:
            return [json.loads(line) for line in fh if line.strip()]
    from datasets import load_dataset

    token = os.environ.get("HF_TOKEN") or None
    return load_dataset(source, split=split, token=token)


def load_examples(split_path: str | os.PathLike, source: str = DATASET_ID,
                  expect_full_size: bool | None = None) -> dict[str, list[Example]]:
    """Materialise the rows listed in split.json and verify their sha256."""
    split = load_split(split_path)
    if expect_full_size is None:
        expect_full_size = not Path(source).is_dir()
    out: dict[str, list[Example]] = {}
    for key, ds_split in (("train", "train"), ("val", "validation")):
        rows = _open_source_split(source, ds_split)
        if expect_full_size and len(rows) != TRAIN_SIZES[ds_split]:
            raise ValueError(f"{ds_split} has {len(rows)} rows, expected {TRAIN_SIZES[ds_split]}")
        items: list[Example] = []
        for entry in split[key]:
            idx = int(entry["id"])
            row = rows[idx]
            raw_text = row["texts"]
            text = normalize_text(raw_text)
            want = entry.get("sha256")
            # prepare_data.py hashes the 500-char text; HOMEWORK words it as the
            # stripped text. Accept either so a later fix of B09 does not break us.
            if want and want not in (sha256_bytes(text.encode("utf-8")),
                                     sha256_bytes(raw_text.strip().encode("utf-8"))):
                raise ValueError(f"sha256 mismatch for {ds_split} row {idx}")
            cat = int(row["category"])
            if cat not in LABEL_BY_ID:
                raise ValueError(f"unexpected category {cat} in {ds_split} row {idx}")
            items.append(Example(id=str(idx), text=text, label=LABEL_BY_ID[cat]))
        if len({e.id for e in items}) != len(items):
            raise ValueError(f"duplicate ids in split.json[{key}]")
        if expect_full_size and len(items) != TRAIN_COUNTS[ds_split]:
            raise ValueError(f"split.json[{key}] has {len(items)} rows, expected {TRAIN_COUNTS[ds_split]}")
        out[key] = items
    return out


# --------------------------------------------------------------------------- #
# Prompt / answer format (same for training, Baseline, trained model, serving)
# --------------------------------------------------------------------------- #
def build_messages(system_prompt: str, text: str) -> list[dict[str, str]]:
    return [{"role": "system", "content": system_prompt},
            {"role": "user", "content": text}]


def answer_text(label: str) -> str:
    """The exact assistant reply the model is trained to produce: {"label": "neg"}."""
    return json.dumps({"label": label}, ensure_ascii=False)


_EOT_CACHE: dict[int, str] = {}


def end_of_turn_token(tokenizer) -> str:
    # get_vocab() builds a 151k-entry dict on every call (~0.1-0.3 s); encode_answer() runs once per
    # example, so without this cache tokenising 8,800 rows took 14-42 minutes before step 1.
    key = id(tokenizer)
    if key not in _EOT_CACHE:
        vocab = tokenizer.get_vocab()
        if "<|im_end|>" in vocab:
            _EOT_CACHE[key] = "<|im_end|>"
        elif tokenizer.eos_token is None:
            raise ValueError("tokenizer has neither <|im_end|> nor an eos token")
        else:
            _EOT_CACHE[key] = tokenizer.eos_token
    return _EOT_CACHE[key]


def stop_token_ids(tokenizer) -> list[int]:
    ids = {tokenizer.convert_tokens_to_ids(end_of_turn_token(tokenizer))}
    if tokenizer.eos_token_id is not None:
        ids.add(int(tokenizer.eos_token_id))
    return sorted(ids)


def encode_prompt(tokenizer, system_prompt: str, text: str) -> list[int]:
    """Render the chat template to a string, then tokenise it (as vLLM does)."""
    rendered = tokenizer.apply_chat_template(build_messages(system_prompt, text),
                                             tokenize=False, add_generation_prompt=True)
    return list(tokenizer(rendered, add_special_tokens=False)["input_ids"])


def encode_answer(tokenizer, label: str) -> list[int]:
    ids = list(tokenizer(answer_text(label), add_special_tokens=False)["input_ids"])
    return ids + [tokenizer.convert_tokens_to_ids(end_of_turn_token(tokenizer))]


def encode_example(tokenizer, system_prompt: str, ex: Example, max_seq_len: int) -> tuple[list[int], list[int], bool]:
    """Return (prompt_ids, answer_ids, truncated). Shortens the user text if needed."""
    answer = encode_answer(tokenizer, ex.label)
    text = ex.text
    prompt = encode_prompt(tokenizer, system_prompt, text)
    truncated = False
    while len(prompt) + len(answer) > max_seq_len and len(text) > 1:
        text = text[: max(1, int(len(text) * 0.9))]
        prompt = encode_prompt(tokenizer, system_prompt, text)
        truncated = True
    if len(prompt) + len(answer) > max_seq_len:
        raise ValueError(f"system prompt alone exceeds max_seq_len={max_seq_len}")
    return prompt, answer, truncated


def label_first_tokens(tokenizer) -> tuple[int, dict[int, str]]:
    """Common prefix length P of the 4 answers and {first label token id: label}.

    For Qwen3 the answers split as  {" label ": Ġ" | pos / ne u / neg / q | "} <|im_end|>
    so P = 4 and the first label tokens are unique; one teacher-forced forward
    then gives the greedy label at answer position P.
    """
    seqs = {lab: encode_answer(tokenizer, lab) for lab in LABELS}
    p = 0
    while all(len(s) > p for s in seqs.values()) and len({s[p] for s in seqs.values()}) == 1:
        p += 1
    firsts = {seqs[lab][p]: lab for lab in LABELS}
    if len(firsts) != len(LABELS):
        raise ValueError("first label tokens are not unique for this tokenizer")
    return p, firsts


# --------------------------------------------------------------------------- #
# raw -> answer (DESIGN.md section 5, identical to the web and the eval scripts)
# --------------------------------------------------------------------------- #
def parse_completion(text: str, token_logprobs: Sequence[dict[str, Any]],
                     completion_tokens: int | None) -> tuple[dict[str, Any], dict[str, Any] | None, str | None]:
    """Return (raw, answer, error).

    ``token_logprobs`` is the full ``logprobs.content`` list (``{"token", "logprob"}``)
    for the generated text; raw.logprobs keeps only the tokens whose character
    span overlaps the value of "label".
    """
    raw: dict[str, Any] = {"text": text, "logprobs": [], "completion_tokens": completion_tokens}
    try:
        obj = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return raw, None, "invalid_json"
    if not isinstance(obj, dict) or not isinstance(obj.get("label"), str):
        return raw, None, "missing_label"
    m = LABEL_VALUE_RE.search(text)
    if m is not None:
        v0, v1 = m.span(1)
        pos = 0
        for tok in token_logprobs:
            t = tok.get("token") or ""
            t0, t1 = pos, pos + len(t)
            pos = t1
            if t0 < v1 and t1 > v0:
                raw["logprobs"].append({"token": t, "logprob": float(tok["logprob"])})
    answer = {"label": obj["label"].strip().lower(), "conf_pct": conf_pct_from_logprobs(raw["logprobs"])}
    return raw, answer, None


def conf_pct_from_logprobs(logprobs: Iterable[dict[str, Any]]) -> int:
    total = sum(float(t["logprob"]) for t in logprobs)
    value = math.floor(math.exp(total) * 100)
    return max(0, min(100, value))


# --------------------------------------------------------------------------- #
# Metrics (PROBLEM.md section 6)
# --------------------------------------------------------------------------- #
def compute_metrics(truth: Sequence[str], pred: Sequence[str | None]) -> dict[str, Any]:
    """Labels outside the 4 classes (or None) count as wrong: FN of the true class, FP of none."""
    assert len(truth) == len(pred)
    m = len(truth)
    classes = [c for c in LABELS if c in set(truth)]
    per: dict[str, dict[str, Any]] = {}
    for c in classes:
        tp = sum(1 for t, p in zip(truth, pred) if t == c and p == c)
        fp = sum(1 for t, p in zip(truth, pred) if t != c and p == c)
        fn = sum(1 for t, p in zip(truth, pred) if t == c and p != c)
        f1 = (2 * tp) / (2 * tp + fp + fn) if (2 * tp + fp + fn) else 0.0
        per[c] = {"tp": tp, "fp": fp, "fn": fn, "support": tp + fn, "f1": f1}
    macro = sum(v["f1"] for v in per.values()) / len(per) if per else 0.0
    n_neg = sum(1 for t in truth if t == "neg")
    recall_neg = (per["neg"]["tp"] / n_neg) if n_neg else 0.0
    acc = (sum(1 for t, p in zip(truth, pred) if t == p) / m * 100) if m else 0.0
    return {
        "n": m,
        "macro_f1_raw": macro,
        "macro_f1": round_half_up(macro, 3),
        "recall_neg": round_half_up(recall_neg, 3),
        "accuracy_pct": round_half_up(acc, 1),
        "per_class_f1": {c: round_half_up(v["f1"], 3) for c, v in per.items()},
        "per_class": per,
        "invalid": sum(1 for p in pred if p not in LABELS),
    }


# --------------------------------------------------------------------------- #
# Local (transformers) greedy generation — same contract as vLLM temperature 0
# --------------------------------------------------------------------------- #
def generate_greedy(model, tokenizer, prompts: Sequence[Sequence[int]], *,
                    max_new_tokens: int = MAX_TOKENS, batch_size: int = 16,
                    device=None) -> list[dict[str, Any]]:
    """Greedy decode; returns per prompt {"text", "tokens": [{token, logprob}], "completion_tokens"}.

    Token strings come from incremental decoding so that their concatenation
    equals ``text`` (needed for the character-span step of parse_completion).
    """
    import torch
    from transformers import GenerationConfig

    device = device or next(model.parameters()).device
    stops = stop_token_ids(tokenizer)
    pad_id = tokenizer.pad_token_id if tokenizer.pad_token_id is not None else stops[0]
    gen_cfg = GenerationConfig(max_new_tokens=max_new_tokens, do_sample=False,
                               eos_token_id=stops, pad_token_id=pad_id, use_cache=True,
                               return_dict_in_generate=True, output_logits=True)
    results: list[dict[str, Any]] = []
    was_training = model.training
    model.eval()
    order = sorted(range(len(prompts)), key=lambda i: len(prompts[i]))   # fewer pads
    out_by_idx: dict[int, dict[str, Any]] = {}
    with torch.no_grad():
        for s in range(0, len(order), batch_size):
            idxs = order[s:s + batch_size]
            width = max(len(prompts[i]) for i in idxs)
            ids = torch.full((len(idxs), width), pad_id, dtype=torch.long)
            mask = torch.zeros((len(idxs), width), dtype=torch.long)
            for r, i in enumerate(idxs):                       # left padding
                p = list(prompts[i])
                ids[r, width - len(p):] = torch.tensor(p)
                mask[r, width - len(p):] = 1
            gen = model.generate(input_ids=ids.to(device), attention_mask=mask.to(device),
                                 generation_config=gen_cfg)
            new = gen.sequences[:, width:].cpu()
            logps = torch.stack([lg.float().log_softmax(-1) for lg in gen.logits], dim=1).cpu()
            for r, i in enumerate(idxs):
                toks: list[int] = []
                lps: list[float] = []
                n_completion = 0
                for k in range(new.shape[1]):
                    t = int(new[r, k])
                    n_completion += 1
                    if t in stops:
                        break
                    toks.append(t)
                    lps.append(float(logps[r, k, t]))
                text = tokenizer.decode(toks, skip_special_tokens=True)
                pieces, prev = [], ""
                for k in range(len(toks)):
                    cur = tokenizer.decode(toks[: k + 1], skip_special_tokens=True)
                    pieces.append(cur[len(prev):] if cur.startswith(prev) else cur)
                    prev = cur
                out_by_idx[i] = {
                    "text": text,
                    "tokens": [{"token": p, "logprob": lp} for p, lp in zip(pieces, lps)],
                    "completion_tokens": n_completion,
                }
    if was_training:
        model.train()
    for i in range(len(prompts)):
        results.append(out_by_idx[i])
    return results


# --------------------------------------------------------------------------- #
# Release asset: deterministic adapter.tar.gz
# --------------------------------------------------------------------------- #
def make_deterministic_targz(src_dir: str | os.PathLike, out_path: str | os.PathLike,
                             arcname: str = "adapter") -> None:
    """tar.gz of ``src_dir`` stored as ``arcname/`` with fixed mtime/owner so sha256 is reproducible."""
    src = Path(src_dir)
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as tar:
        def add(path: Path, name: str) -> None:
            info = tar.gettarinfo(str(path), arcname=name)
            info.mtime, info.uid, info.gid, info.uname, info.gname = 0, 0, 0, "", ""
            info.mode = 0o755 if path.is_dir() else 0o644
            if path.is_file():
                with open(path, "rb") as fh:
                    tar.addfile(info, fh)
            else:
                tar.addfile(info)
        add(src, arcname)
        for p in sorted(src.rglob("*")):
            add(p, f"{arcname}/{p.relative_to(src).as_posix()}")
    out = Path(out_path)
    tmp = Path(str(out) + ".tmp")
    with open(tmp, "wb") as raw_fh:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw_fh, mtime=0) as gz:
            gz.write(buf.getvalue())
    tmp.replace(out)
