#!/usr/bin/env python3
"""LoRA fine-tuning of Qwen/Qwen3-4B-Instruct-2507 on the fixed Wisesight subset (B10).

Values follow ai/train/DECISION.md (B08): LoRA bf16 · r=16 · alpha 32 · dropout 0 ·
all 7 linear projections · lr 2e-4 cosine · 25 warmup steps · 2 epochs ·
global batch 32 (16 per GPU x 2 GPU, or 16 x accum 2 on 1 GPU) · max_seq_len 512 ·
gradient checkpointing (non-reentrant) · length-grouped batches · loss on the
answer tokens only · SEED 368965357 · 40-minute time guard.

Run (phase ``train`` on the rented node, from anywhere):

    torchrun --nproc_per_node 2 app/ai/train/train.py           # DDP, 2 GPU
    python app/ai/train/train.py                                 # 1 GPU fallback

Outputs (default ``<hw>/results/train``, override with --results-dir / RESULTS_DIR):

    train-log.csv     1 row per optimizer step  tag,ts_utc,step,epoch,train_loss,lr,gpu_mem_mb
    val-log.csv       1 row per epoch           tag,ts_utc,epoch,step,val_loss,val_metric (macro_f1)
    checkpoints/checkpoint-<step>/              LoRA adapter after every epoch
    adapter/          copy of the checkpoint selected on validation (vLLM --lora-modules voc=...)
    adapter.tar.gz    Release asset (deterministic tar of adapter/)
    train-config.json · model-card.json · curves.png

Why a hand-written loop instead of ``transformers.Trainer``: the answer-only
loss must run *through* DDP's forward (calling ``model.module.model(...)``
from ``Trainer.compute_loss`` would skip DDP's gradient all-reduce), and the
loop gives exact per-step rows, per-epoch validation and the time guard
without depending on Trainer internals that changed in transformers 5.
"""

from __future__ import annotations

import argparse
import contextlib
import math
import os
import random
import shutil
import sys
import time
from pathlib import Path

T_START = time.time()

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

import torch  # noqa: E402
import torch.distributed as dist  # noqa: E402
import torch.nn.functional as F  # noqa: E402

DEFAULT_TARGETS = "q_proj,k_proj,v_proj,o_proj,gate_proj,up_proj,down_proj"


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model", default=C.BASE_MODEL, help="HF id or local dir of the base model")
    p.add_argument("--dataset", default=C.DATASET_ID,
                   help="HF dataset id, or a local dir with train.jsonl/validation.jsonl (texts, category)")
    p.add_argument("--results-dir", default=str(C.DEFAULT_RESULTS_DIR))
    p.add_argument("--split", default=None, help="default <results-dir>/split.json")
    p.add_argument("--prompt", default=None, help="default <results-dir>/prompt.md")
    p.add_argument("--checkpoint-dir", default=None, help="default <results-dir>/checkpoints")
    p.add_argument("--epochs", type=int, default=2)
    p.add_argument("--batch-size", type=int, default=32, help="global batch (all GPUs x accumulation)")
    p.add_argument("--per-device-batch-size", type=int, default=16)
    p.add_argument("--learning-rate", type=float, default=2e-4)
    p.add_argument("--warmup-steps", type=int, default=25)
    p.add_argument("--weight-decay", type=float, default=0.0)
    p.add_argument("--max-grad-norm", type=float, default=1.0)
    p.add_argument("--lora-rank", type=int, default=16)
    p.add_argument("--lora-alpha", type=int, default=32)
    p.add_argument("--lora-dropout", type=float, default=0.0)
    p.add_argument("--target-modules", default=DEFAULT_TARGETS)
    p.add_argument("--max-seq-len", type=int, default=512)
    p.add_argument("--no-gradient-checkpointing", action="store_true")
    p.add_argument("--val-batch-size", type=int, default=32, help="per device")
    p.add_argument("--val-mode", choices=["auto", "first-token", "generate"], default="auto",
                   help="first-token = 1 teacher-forced forward, argmax at the first label token "
                        "(DECISION.md); generate = greedy decode max_tokens 16; auto = first-token "
                        "when the 4 first label tokens are unique")
    p.add_argument("--time-limit-min", type=float, default=40.0,
                   help="stop training after this many minutes from process start, then validate and save")
    p.add_argument("--max-steps", type=int, default=0,
                   help="stop after N optimizer steps (setup smoke / ETA test); 0 = full run")
    p.add_argument("--log-every", type=int, default=10, help="stdout progress every N steps")
    a = p.parse_args(argv)
    rd = Path(a.results_dir)
    a.split = a.split or str(rd / "split.json")
    a.prompt = a.prompt or str(rd / "prompt.md")
    a.checkpoint_dir = a.checkpoint_dir or str(rd / "checkpoints")
    return a


# --------------------------------------------------------------------------- #
# Distributed helpers
# --------------------------------------------------------------------------- #
class Dist:
    def __init__(self) -> None:
        self.world = int(os.environ.get("WORLD_SIZE", "1"))
        self.rank = int(os.environ.get("RANK", "0"))
        self.local_rank = int(os.environ.get("LOCAL_RANK", "0"))
        self.cuda = torch.cuda.is_available()
        if self.cuda:
            torch.cuda.set_device(self.local_rank)
            self.device = torch.device("cuda", self.local_rank)
        else:
            self.device = torch.device("cpu")
        if self.world > 1:
            dist.init_process_group(backend="nccl" if self.cuda else "gloo")

    @property
    def main(self) -> bool:
        return self.rank == 0

    def barrier(self) -> None:
        if self.world > 1:
            if self.cuda:
                dist.barrier(device_ids=[self.local_rank])
            else:
                dist.barrier()

    def mean(self, value: torch.Tensor) -> float:
        t = value.detach().float().reshape(1).to(self.device)
        if self.world > 1:
            dist.all_reduce(t, op=dist.ReduceOp.SUM)
            t /= self.world
        return float(t.item())

    def any_flag(self, flag: bool) -> bool:
        if self.world == 1:
            return flag
        t = torch.tensor([1.0 if flag else 0.0], device=self.device)
        dist.all_reduce(t, op=dist.ReduceOp.MAX)
        return bool(t.item() > 0)

    def gather(self, obj):
        if self.world == 1:
            return [obj]
        out = [None] * self.world
        dist.all_gather_object(out, obj)
        return out

    def close(self) -> None:
        if self.world > 1:
            dist.destroy_process_group()


def log(d: Dist, msg: str) -> None:
    if d.main:
        print(f"[train {time.time() - T_START:7.1f}s] {msg}", flush=True)


# --------------------------------------------------------------------------- #
# Model: answer-only loss wrapper (goes through DDP.forward)
# --------------------------------------------------------------------------- #
class AnswerOnlyLM(torch.nn.Module):
    """Runs the decoder, then lm_head only at positions whose (shifted) label != -100.

    Avoids materialising [batch, seq, 151936] logits (DECISION.md section 4.1).
    """

    def __init__(self, peft_model) -> None:
        super().__init__()
        self.peft_model = peft_model

    def answer_logits(self, input_ids, attention_mask, labels):
        causal = self.peft_model.get_base_model()
        hidden = causal.get_decoder()(input_ids=input_ids, attention_mask=attention_mask,
                                      use_cache=False).last_hidden_state
        target = labels[:, 1:]
        mask = target != -100
        logits = causal.get_output_embeddings()(hidden[:, :-1][mask]).float()
        return logits, target[mask], mask

    def forward(self, input_ids, attention_mask, labels):
        logits, target, _ = self.answer_logits(input_ids, attention_mask, labels)
        return F.cross_entropy(logits, target)


def collate(items, pad_id: int, device) -> dict[str, torch.Tensor]:
    width = max(len(p) + len(a) for p, a in items)
    ids = torch.full((len(items), width), pad_id, dtype=torch.long)
    mask = torch.zeros((len(items), width), dtype=torch.long)
    labels = torch.full((len(items), width), -100, dtype=torch.long)
    for r, (p, a) in enumerate(items):
        seq = p + a
        ids[r, : len(seq)] = torch.tensor(seq)
        mask[r, : len(seq)] = 1
        labels[r, len(p): len(seq)] = torch.tensor(a)
    return {"input_ids": ids.to(device), "attention_mask": mask.to(device), "labels": labels.to(device)}


def length_grouped_batches(lengths: list[int], global_bs: int, seed: int, epoch: int) -> list[list[int]]:
    """Same idea as HF ``group_by_length``: shuffle, sort inside mega-batches of 50 batches,
    longest batch first (fail fast on OOM), rest shuffled. Padded to full batches so
    every rank always gets the same number of non-empty micro-batches."""
    g = random.Random(seed + epoch)
    idx = list(range(len(lengths)))
    g.shuffle(idx)
    rem = (-len(idx)) % global_bs
    while rem:
        take = idx[: min(rem, len(lengths))]
        idx += take
        rem -= len(take)
    mega = global_bs * 50
    batches: list[list[int]] = []
    for s in range(0, len(idx), mega):
        chunk = sorted(idx[s: s + mega], key=lambda i: -lengths[i])
        batches += [chunk[k: k + global_bs] for k in range(0, len(chunk), global_bs)]
    longest = max(range(len(batches)), key=lambda b: max(lengths[i] for i in batches[b]))
    first = batches.pop(longest)
    g.shuffle(batches)
    return [first] + batches


# --------------------------------------------------------------------------- #
# Validation (all ranks; val rows sharded, results gathered)
# --------------------------------------------------------------------------- #
def run_validation(d: Dist, wrapper: AnswerOnlyLM, tokenizer, val_items, val_examples,
                   mode: str, first_pos: int | None, first_map: dict[int, str] | None,
                   batch_size: int, autocast) -> dict:
    peft_model = wrapper.peft_model
    peft_model.eval()
    pad_id = tokenizer.pad_token_id
    shard = list(range(d.rank, len(val_items), d.world))
    shard.sort(key=lambda i: len(val_items[i][0]) + len(val_items[i][1]))
    local: list[tuple[int, str | None, float, int]] = []
    with torch.no_grad():
        for s in range(0, len(shard), batch_size):
            idxs = shard[s: s + batch_size]
            batch = collate([val_items[i] for i in idxs], pad_id, d.device)
            with autocast():
                logits, target, mask = wrapper.answer_logits(**batch)
            ce = F.cross_entropy(logits, target, reduction="none")
            counts = mask.sum(dim=1).tolist()
            for r, (row_logits, row_ce) in enumerate(zip(logits.split(counts), ce.split(counts))):
                pred = None
                if mode == "first-token":
                    pred = first_map.get(int(row_logits[first_pos].argmax()))
                local.append((idxs[r], pred, float(row_ce.sum()), int(counts[r])))
        if mode == "generate":
            gens = C.generate_greedy(peft_model, tokenizer, [val_items[i][0] for i, *_ in local],
                                     max_new_tokens=C.MAX_TOKENS, batch_size=batch_size, device=d.device)
            fixed = []
            for (i, _, loss_sum, n), g in zip(local, gens):
                _, answer, _ = C.parse_completion(g["text"], g["tokens"], g["completion_tokens"])
                fixed.append((i, answer["label"] if answer else None, loss_sum, n))
            local = fixed
    peft_model.train()
    rows = sorted((r for part in d.gather(local) for r in part), key=lambda r: r[0])
    assert len(rows) == len(val_items), "validation gather lost rows"
    loss_sum = sum(r[2] for r in rows)
    n_tok = sum(r[3] for r in rows)
    truth = [val_examples[r[0]].label for r in rows]
    pred = [r[1] for r in rows]
    metrics = C.compute_metrics(truth, pred)
    metrics["val_loss"] = loss_sum / max(1, n_tok)
    return metrics


# --------------------------------------------------------------------------- #
# Plot
# --------------------------------------------------------------------------- #
def plot_curves(train_log: Path, val_log: Path, out: Path, selected_step: int | None) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    surface, ink, ink2, grid = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
    blue, orange = "#2a78d6", "#eb6834"
    tr = C.read_csv(train_log)
    va = C.read_csv(val_log)
    ts = [int(r["step"]) for r in tr]
    tl = [float(r["train_loss"]) for r in tr]
    vs = [int(r["step"]) for r in va]
    vl = [float(r["val_loss"]) for r in va]
    vm = [float(r["val_metric"]) for r in va]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 6.4), sharex=True, dpi=150,
                                   gridspec_kw={"height_ratios": [3, 2], "hspace": 0.12})
    fig.patch.set_facecolor(surface)
    for ax in (ax1, ax2):
        ax.set_facecolor(surface)
        ax.grid(True, color=grid, linewidth=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(grid)
        ax.tick_params(colors=ink2, labelsize=8)
        for s in vs:
            ax.axvline(s, color=grid, linewidth=1, linestyle=":", zorder=0)
        if selected_step is not None:
            ax.axvline(selected_step, color=ink2, linewidth=1, linestyle="--", zorder=1)

    if tl:
        ax1.plot(ts, tl, color=blue, linewidth=1.0, alpha=0.35, zorder=2)
        k = max(1, len(tl) // 50)
        ema, smooth = None, []
        for v in tl:
            ema = v if ema is None else ema + (v - ema) / k
            smooth.append(ema)
        ax1.plot(ts, smooth, color=blue, linewidth=2, label="train_loss (per step, smoothed)", zorder=3)
    if vl:
        ax1.plot(vs, vl, color=orange, linewidth=2, marker="o", markersize=7,
                 markeredgecolor=surface, markeredgewidth=2, label="val_loss (per epoch)", zorder=4)
        ax1.annotate(f"val {vl[-1]:.3f}", (vs[-1], vl[-1]), xytext=(6, 6), textcoords="offset points",
                     color=ink2, fontsize=8)
    ax1.set_ylabel("loss (answer tokens)", color=ink2, fontsize=9)
    ax1.legend(frameon=False, fontsize=8, labelcolor=ink, loc="upper right")
    ax1.set_title(f"{C.TAG} · LoRA training curves", color=ink, fontsize=11, loc="left")

    if vm:
        ax2.plot(vs, vm, color=blue, linewidth=2, marker="o", markersize=7,
                 markeredgecolor=surface, markeredgewidth=2, zorder=3)
        for s, v in zip(vs, vm):
            ax2.annotate(f"{v:.3f}", (s, v), xytext=(0, 8), textcoords="offset points",
                         ha="center", color=ink, fontsize=8)
        lo, hi = min(vm), max(vm)
        pad = max(0.05, (hi - lo) * 0.3)
        ax2.set_ylim(max(0.0, lo - pad), min(1.0, hi + pad))
    ax2.set_ylabel("val macro_f1", color=ink2, fontsize=9)
    ax2.set_xlabel("optimizer step  (dotted = end of epoch · dashed = selected checkpoint)",
                   color=ink2, fontsize=8)
    fig.savefig(out, facecolor=surface, bbox_inches="tight")
    plt.close(fig)


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main(argv=None) -> None:
    args = parse_args(argv)
    try:                      # fail fast: curves.png is written only after the whole run
        import matplotlib  # noqa: F401
    except ImportError:
        raise SystemExit("matplotlib is required for curves.png: pip install matplotlib") from None
    d = Dist()
    results = Path(args.results_dir)
    ckpt_root = Path(args.checkpoint_dir)
    if d.main:
        results.mkdir(parents=True, exist_ok=True)
        ckpt_root.mkdir(parents=True, exist_ok=True)

    import peft
    import transformers
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer, get_cosine_schedule_with_warmup

    C.set_all_seeds(C.SEED)
    if args.batch_size % (args.per_device_batch_size * d.world):
        raise SystemExit(f"--batch-size {args.batch_size} is not divisible by "
                         f"per-device {args.per_device_batch_size} x world {d.world}")
    grad_accum = args.batch_size // (args.per_device_batch_size * d.world)
    use_bf16 = d.cuda and torch.cuda.is_bf16_supported()
    dtype = torch.bfloat16 if use_bf16 else torch.float32
    autocast = ((lambda: torch.autocast("cuda", dtype=torch.bfloat16)) if use_bf16
                else contextlib.nullcontext)

    # -- data + model files: rank 0 first (download / cache), then the others -- #
    system_prompt = C.load_prompt(args.prompt)
    examples = None
    model_path = args.model
    for turn in ((0,) if d.world == 1 else (0, 1)):
        if (turn == 0) == d.main:
            examples = C.load_examples(args.split, args.dataset)
            if not Path(model_path).is_dir():
                from huggingface_hub import snapshot_download

                model_path = snapshot_download(args.model, allow_patterns=[
                    "*.json", "*.safetensors", "*.model", "*.txt", "*.jinja", "*.tiktoken"])
        d.barrier()
    log(d, f"world={d.world} device={d.device} dtype={dtype} accum={grad_accum} "
           f"train={len(examples['train'])} val={len(examples['val'])}")

    tokenizer = AutoTokenizer.from_pretrained(model_path)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"

    truncated = 0
    train_items, val_items = [], []
    for ex in examples["train"]:
        p, a, t = C.encode_example(tokenizer, system_prompt, ex, args.max_seq_len)
        train_items.append((p, a))
        truncated += t
    for ex in examples["val"]:
        p, a, t = C.encode_example(tokenizer, system_prompt, ex, args.max_seq_len)
        val_items.append((p, a))
        truncated += t
    lengths = [len(p) + len(a) for p, a in train_items]
    log(d, f"tokens/epoch={sum(lengths)} mean_len={sum(lengths) / len(lengths):.1f} "
           f"max_len={max(lengths)} truncated_rows={truncated}")

    val_mode, first_pos, first_map = args.val_mode, None, None
    try:
        first_pos, first_map = C.label_first_tokens(tokenizer)
    except ValueError:
        if val_mode == "first-token":
            raise
    if val_mode == "auto":
        val_mode = "first-token" if first_map else "generate"
    log(d, f"val_mode={val_mode} first_label_pos={first_pos} "
           f"first_tokens={ {lab: tokenizer.convert_ids_to_tokens(t) for t, lab in (first_map or {}).items()} }")

    model = AutoModelForCausalLM.from_pretrained(
        model_path, dtype=dtype, device_map={"": d.device} if d.cuda else None)
    model.config.use_cache = False
    gc = not args.no_gradient_checkpointing
    if gc:
        if hasattr(model, "activation_checkpointing_enable"):      # transformers >= 5.2x name
            model.activation_checkpointing_enable(activation_checkpointing_kwargs={"use_reentrant": False})
        else:
            model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        model.enable_input_require_grads()
    lora_cfg = LoraConfig(r=args.lora_rank, lora_alpha=args.lora_alpha, lora_dropout=args.lora_dropout,
                          target_modules=[m.strip() for m in args.target_modules.split(",") if m.strip()],
                          bias="none", task_type="CAUSAL_LM")
    C.set_all_seeds(C.SEED)                          # identical LoRA init on every rank
    peft_model = get_peft_model(model, lora_cfg)
    peft_model.peft_config["default"].base_model_name_or_path = args.model   # not the cache path
    peft_model.train()
    if not d.cuda:
        peft_model.to(d.device)
    trainable = [p for p in peft_model.parameters() if p.requires_grad]
    n_trainable = sum(p.numel() for p in trainable)
    n_total = sum(p.numel() for p in peft_model.parameters())
    log(d, f"trainable params {n_trainable:,} / {n_total:,} ({100 * n_trainable / n_total:.3f}%)")

    wrapper = AnswerOnlyLM(peft_model)
    if d.world > 1:
        ddp = torch.nn.parallel.DistributedDataParallel(
            wrapper, device_ids=[d.local_rank] if d.cuda else None, find_unused_parameters=False)
        train_forward = ddp
    else:
        ddp, train_forward = None, wrapper

    steps_per_epoch = math.ceil(len(train_items) / args.batch_size)
    total_steps = steps_per_epoch * args.epochs
    if args.max_steps > 0:
        total_steps = min(total_steps, args.max_steps)
    optimizer = torch.optim.AdamW(trainable, lr=args.learning_rate, weight_decay=args.weight_decay,
                                  **({"fused": True} if d.cuda else {}))
    scheduler = get_cosine_schedule_with_warmup(optimizer, args.warmup_steps, total_steps)

    config = {
        "tag": C.TAG,
        "base_model": args.model,
        "method": "lora",
        "seed": C.SEED,
        "epochs": args.epochs,
        "batch_size": args.batch_size,
        "per_device_batch_size": args.per_device_batch_size,
        "grad_accum": grad_accum,
        "learning_rate": args.learning_rate,
        "lr_scheduler": "cosine",
        "warmup_steps": args.warmup_steps,
        "weight_decay": args.weight_decay,
        "max_grad_norm": args.max_grad_norm,
        "optimizer": "adamw_torch_fused" if d.cuda else "adamw_torch",
        "lora_rank": args.lora_rank,
        "lora_alpha": args.lora_alpha,
        "lora_dropout": args.lora_dropout,
        "target_modules": lora_cfg.target_modules if isinstance(lora_cfg.target_modules, list)
        else sorted(lora_cfg.target_modules),
        "max_seq_len": args.max_seq_len,
        "gradient_checkpointing": gc,
        "precision": "bf16" if use_bf16 else "fp32",
        "gpus": d.world if d.cuda else 0,
        "world_size": d.world,
        "device": torch.cuda.get_device_name(d.device) if d.cuda else "cpu",
        "group_by_length": True,
        "data_seed": C.SEED,
        "loss": "answer_tokens_only",
        "val_metric": "macro_f1",
        "val_mode": val_mode,
        "dataset": args.dataset,
        "n_train": len(train_items),
        "n_val": len(val_items),
        "tokens_per_epoch": sum(lengths),
        "truncated_rows": truncated,
        "steps_per_epoch": steps_per_epoch,
        "total_steps": total_steps,
        "trainable_params": n_trainable,
        "time_limit_min": args.time_limit_min,
        "prompt_sha256": C.sha256_bytes(system_prompt.encode("utf-8")),
        "split_sha256": C.sha256_file(args.split),
        "versions": {"torch": torch.__version__, "transformers": transformers.__version__,
                     "peft": peft.__version__},
        "selected_checkpoint": None,
    }
    if d.main:
        C.write_json(results / "train-config.json", config)
        train_log = C.CsvLog(results / "train-log.csv", C.TRAIN_LOG_HEADER)
        val_log = C.CsvLog(results / "val-log.csv", C.VAL_LOG_HEADER)
    time_limit_s = args.time_limit_min * 60
    pad_id = tokenizer.pad_token_id
    mbs = args.per_device_batch_size
    checkpoints: list[dict] = []
    stopped: str | None = None
    step = 0
    t_loop = time.time()
    if d.cuda:
        torch.cuda.reset_peak_memory_stats(d.device)
    log(d, f"start training: {steps_per_epoch} steps/epoch, {total_steps} steps total")

    for epoch in range(1, args.epochs + 1):
        batches = length_grouped_batches(lengths, args.batch_size, C.SEED, epoch)
        for b_i, gbatch in enumerate(batches):
            loss_acc = torch.zeros((), device=d.device)
            for a in range(grad_accum):
                lo = (a * d.world + d.rank) * mbs
                batch = collate([train_items[i] for i in gbatch[lo: lo + mbs]], pad_id, d.device)
                sync_ctx = ddp.no_sync() if (ddp is not None and a < grad_accum - 1) else contextlib.nullcontext()
                with sync_ctx:
                    with autocast():
                        loss = train_forward(**batch)
                    (loss / grad_accum).backward()
                loss_acc += loss.detach()
            torch.nn.utils.clip_grad_norm_(trainable, args.max_grad_norm)
            lr = scheduler.get_last_lr()[0]
            optimizer.step()
            scheduler.step()
            optimizer.zero_grad(set_to_none=True)
            step += 1
            train_loss = d.mean(loss_acc / grad_accum)
            if d.main:
                mem = torch.cuda.max_memory_allocated(d.device) / 2**20 if d.cuda else 0.0
                train_log.write({"tag": C.TAG, "ts_utc": C.utc_now_iso(), "step": step,
                                 "epoch": f"{epoch - 1 + (b_i + 1) / len(batches):.4f}",
                                 "train_loss": f"{train_loss:.6f}", "lr": f"{lr:.6e}",
                                 "gpu_mem_mb": f"{mem:.0f}"})
                if step % args.log_every == 0 or step == 1:
                    per = (time.time() - t_loop) / step
                    log(d, f"step {step}/{total_steps} epoch {epoch} loss {train_loss:.4f} lr {lr:.2e} "
                           f"mem {mem:.0f}MB {per:.2f}s/step eta {per * (total_steps - step) / 60:.1f}min")
            over_time = d.any_flag(time.time() - T_START > time_limit_s)
            if over_time:
                stopped = "time_limit"
            elif args.max_steps > 0 and step >= args.max_steps:
                stopped = "max_steps"
            if stopped:
                log(d, f"stopping early ({stopped}) at step {step}")
                break

        # -- end of epoch (or early stop): validate, save adapter -- #
        tv = time.time()
        m = run_validation(d, wrapper, tokenizer, val_items, examples["val"], val_mode,
                           first_pos, first_map, args.val_batch_size, autocast)
        name = f"checkpoint-{step}"
        if d.main:
            val_log.write({"tag": C.TAG, "ts_utc": C.utc_now_iso(), "epoch": epoch, "step": step,
                           "val_loss": f"{m['val_loss']:.6f}", "val_metric": f"{m['macro_f1']:.3f}"})
            peft_model.save_pretrained(ckpt_root / name)
            log(d, f"epoch {epoch} val_loss {m['val_loss']:.4f} macro_f1 {m['macro_f1']:.3f} "
                   f"acc {m['accuracy_pct']:.1f}% f1 {m['per_class_f1']} invalid {m['invalid']} "
                   f"({time.time() - tv:.1f}s) -> {ckpt_root / name}")
        checkpoints.append({"name": name, "epoch": epoch, "step": step,
                            "partial_epoch": stopped is not None and b_i + 1 < len(batches),
                            "val_loss": round(m["val_loss"], 6), "val_metric": m["macro_f1"],
                            "val_metric_raw": m["macro_f1_raw"], "accuracy_pct": m["accuracy_pct"],
                            "recall_neg": m["recall_neg"], "per_class_f1": m["per_class_f1"]})
        d.barrier()
        if stopped:
            break

    loop_seconds = time.time() - t_loop
    if d.main:
        train_log.close()
        val_log.close()
        # best val macro_f1; tie -> lower val_loss; tie -> earlier checkpoint
        best = min(checkpoints, key=lambda c: (-c["val_metric_raw"], c["val_loss"], c["step"]))
        adapter_dir = results / "adapter"
        if adapter_dir.exists():
            shutil.rmtree(adapter_dir)
        shutil.copytree(ckpt_root / best["name"], adapter_dir)
        tar_path = results / "adapter.tar.gz"
        C.make_deterministic_targz(adapter_dir, tar_path, arcname="adapter")
        config.update({
            "selected_checkpoint": best["name"],
            "selected_epoch": best["epoch"],
            "selected_by": "max val macro_f1 (tie: lower val_loss, then earlier)",
            "checkpoints": checkpoints,
            "completed_steps": step,
            "stopped_early": stopped,
            "train_loop_seconds": round(loop_seconds, 1),
            "peak_gpu_mem_mb": round(torch.cuda.max_memory_allocated(d.device) / 2**20) if d.cuda else 0,
        })
        C.write_json(results / "train-config.json", config)
        train_seconds = round(time.time() - T_START, 1)
        card = {
            "tag": C.TAG,
            "base_model": args.model,
            "train_seconds": train_seconds,
            "best_epoch": best["epoch"],
            "selected_checkpoint": best["name"],
            "val_metric": best["val_metric"],
            "val_loss": best["val_loss"],
            "method": "lora",
            "lora_rank": args.lora_rank,
            "files": [{"name": tar_path.name, "sha256": C.sha256_file(tar_path),
                       "bytes": tar_path.stat().st_size}],
            "adapter_files": [{"name": f"adapter/{p.relative_to(adapter_dir).as_posix()}",
                               "sha256": C.sha256_file(p), "bytes": p.stat().st_size}
                              for p in sorted(adapter_dir.rglob("*")) if p.is_file()],
        }
        C.write_json(results / "model-card.json", card)
        plot_curves(results / "train-log.csv", results / "val-log.csv", results / "curves.png", best["step"])
        log(d, f"done: selected {best['name']} (epoch {best['epoch']}, macro_f1 {best['val_metric']:.3f}) "
               f"train_seconds={train_seconds} sha256(adapter.tar.gz)={card['files'][0]['sha256']}")
    d.barrier()
    d.close()


if __name__ == "__main__":
    main()
