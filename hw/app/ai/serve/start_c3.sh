#!/usr/bin/env bash
set -Eeuo pipefail

# Run from any working directory. Override ADAPTER_DIR / SERVING_DIR when the
# homework artifacts are stored elsewhere on the rented node.
APP_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
HW_DIR="$(cd -- "$APP_DIR/.." && pwd)"
ADAPTER_DIR="${ADAPTER_DIR:-$HW_DIR/results/train/adapter}"
SERVING_DIR="${SERVING_DIR:-$HW_DIR/results/serving}"
MODEL="Qwen/Qwen3-4B-Instruct-2507"
# Which replicas to start and how many sequences each may batch:
#   c1: GPUS=0 MAX_NUM_SEQS=1     c2: GPUS=0     c3 (default): GPUS="0 1"
#   restart the GPU 1 group after the failover window (C4): GPUS=1
GPUS="${GPUS:-0 1}"
MAX_NUM_SEQS="${MAX_NUM_SEQS:-256}"
# Qwen3-4B-2507 defaults to a 262k context; its KV cache does not fit in 24 GB, so vLLM would refuse
# to start. Prompt (system + 500 chars) + 16 answer tokens stays far below 2048.
MAX_MODEL_LEN="${MAX_MODEL_LEN:-2048}"
MODEL="${MODEL_PATH:-$MODEL}"   # local rehearsal only (a small Qwen3 under the same served name)

if [[ ! -d "$ADAPTER_DIR" ]]; then
  echo "LoRA adapter directory not found: $ADAPTER_DIR" >&2
  exit 1
fi
if ! command -v vllm >/dev/null 2>&1; then
  echo "vllm is not installed or not on PATH" >&2
  exit 1
fi

mkdir -p "$SERVING_DIR"

for gpu in $GPUS; do
  port=$((8001 + gpu))
  pid_file="$SERVING_DIR/vllm_gpu${gpu}.pid"
  log_file="$SERVING_DIR/vllm_gpu${gpu}.log"

  if [[ -f "$pid_file" ]] && kill -0 "$(<"$pid_file")" 2>/dev/null; then
    echo "GPU $gpu vLLM already running (PID $(<"$pid_file"))" >&2
    exit 1
  fi
  if command -v nvidia-smi >/dev/null 2>&1 && \
     nvidia-smi --id="$gpu" --query-compute-apps=pid --format=csv,noheader 2>/dev/null | grep -q .; then
    echo "GPU $gpu already has a compute process; stop it before starting c3" >&2
    exit 1
  fi
done

start_replica() {
  local gpu="$1" port="$2"
  local pid_file="$SERVING_DIR/vllm_gpu${gpu}.pid"
  local log_file="$SERVING_DIR/vllm_gpu${gpu}.log"

  CUDA_VISIBLE_DEVICES="$gpu" nohup vllm serve "$MODEL" \
    --host 127.0.0.1 \
    --port "$port" \
    --enable-lora \
    --lora-modules "voc=$ADAPTER_DIR" \
    --max-num-seqs "$MAX_NUM_SEQS" \
    --max-model-len "$MAX_MODEL_LEN" \
    --served-model-name "Qwen/Qwen3-4B-Instruct-2507" \
    --gpu-memory-utilization "${GPU_MEM_UTIL:-0.90}" \
    ${VLLM_EXTRA_ARGS:-} \
    >"$log_file" 2>&1 </dev/null &
  echo "$!" >"$pid_file"
  echo "Started vLLM GPU $gpu on 127.0.0.1:$port (PID $(<"$pid_file")); log: $log_file"
}

for gpu in $GPUS; do
  start_replica "$gpu" $((8001 + gpu))
done
