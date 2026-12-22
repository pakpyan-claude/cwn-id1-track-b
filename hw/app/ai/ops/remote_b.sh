#!/usr/bin/env bash
# Track B (VoiceOfCustomer) on the rented 2-GPU machine. Run each step from the local machine:
#   ssh ... 'bash -s' -- <step> < ai/ops/remote_b.sh      (or copy it up once: bash ~/remote_b.sh <step>)
# Secrets come on stdin (one line) and are never written into the repository:
#   recorder : GH_EVIDENCE_TOKEN      setup : HF_TOKEN      serve : AI_API_KEY
# Steps (in order, see RUNBOOK-B.md):
#   recorder [iid]   clone evidence-live, PHASE=setup, start recorder.py (FIRST job on the machine)
#   setup            packages (nginx, vllm, peft), repo, hidden_eval, torch check (True 2),
#                    base model download, prepare_data.py
#   train            PHASE=train, torchrun 2 GPU in the background (log ~/train.log)
#   serve <c1|c2|c3> api_key.conf + results/serving/nginx*.conf + the matching vLLM replicas
#   stop             stop vLLM replicas and NGINX
#   feed             dashboard feed on 127.0.0.1:8090 (timelapse via ssh tunnel)
set -euo pipefail
STEP="${1:?step}"; shift || true
NONCE=m8nn372aosg5
REPO=https://github.com/pakpyan-claude/cwn-id1-track-b.git
APP=~/hw/app
SERVING=~/hw/results/serving
VLLM_VERSION="${VLLM_VERSION:-0.34.0}"   # = Docker image vllm/vllm-openai:v0.34.0 rehearsed locally (RUNBOOK-B.md)
export DEBIAN_FRONTEND=noninteractive

stop_all() {
  for f in "$SERVING"/vllm_gpu*.pid; do
    [ -f "$f" ] || continue
    kill "$(cat "$f")" 2>/dev/null || true
    rm -f "$f"
  done
  nginx -s quit 2>/dev/null || true
  for i in $(seq 1 60); do
    [ -n "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader)" ] || break   # no pipe: pipefail + grep -q ends the wait early
    sleep 2
  done
}

case "$STEP" in
recorder)
  read -r GH_EVIDENCE_TOKEN
  command -v git >/dev/null || { apt-get update -qq && apt-get install -y -qq git >/dev/null; }
  [ -d ~/evidence ] || git clone -q --branch evidence-live --single-branch \
      "https://x-access-token:${GH_EVIDENCE_TOKEN}@github.com/pakpyan-claude/cwn-id1-track-b.git" ~/evidence
  unset GH_EVIDENCE_TOKEN
  mkdir -p ~/hw/results ~/evidence/evidence/live/timelapse/frames
  echo setup > ~/hw/PHASE
  test "$(sha256sum ~/recorder.py | cut -d' ' -f1)" = 954d3c36115e00a9f0d90f5f1024283e3d6addc6126e3ac0ead50517545d4f3a
  IID="${1:-}"
  cd ~ && setsid nohup python3 recorder.py --nonce "$NONCE" --examinee 1b --repo ~/evidence \
      --watch ~/hw/results --phase-file ~/hw/PHASE ${IID:+--instance-id "$IID"} < /dev/null > ~/recorder.log 2>&1 &
  echo "recorder pid $!"; sleep 20; head -5 ~/recorder.log
  ;;
setup)
  read -r HF_TOKEN; export HF_TOKEN
  test "$(cat ~/hw/PHASE)" = setup
  apt-get update -qq && apt-get install -y -qq curl nginx unzip git gcc libc6-dev ffmpeg >/dev/null
  service nginx stop >/dev/null 2>&1 || true
  pip install -q uv
  uv pip install --system -q "vllm==${VLLM_VERSION}" peft datasets matplotlib aiohttp "huggingface_hub[cli]" 2>&1 | tail -3
  # The image ships Brotli 1.1.0; the HF client needs a newer one ("process() takes no keyword arguments").
  uv pip install --system -q -U brotli brotlicffi
  python3 -c "import vllm, torch, transformers, peft; print('vllm', vllm.__version__, 'torch', torch.__version__, 'transformers', transformers.__version__, 'peft', peft.__version__)"
  [ -d ~/repo ] || git clone -q "$REPO" ~/repo
  # A real copy, not a symlink: common.py finds results/ with Path.resolve(), which would follow a
  # symlink into ~/repo/hw/results, outside the folder recorder.py watches.
  git -C ~/repo pull -q --ff-only; mkdir -p "$APP" && cp -a ~/repo/hw/app/. "$APP"/
  [ -d ~/hidden_eval ] || { unzip -q ~/hidden_eval_p02_voice_of_customer.zip -d ~ && ls ~/hidden_eval | wc -l; }
  python3 -c "import torch;print(torch.cuda.is_available(), torch.cuda.device_count())" | tee /dev/stderr | grep -qx "True 2"
  (cd "$APP/ai/train" && python3 -c "import common as C, os; print('results dir', C.DEFAULT_RESULTS_DIR); assert str(C.DEFAULT_RESULTS_DIR) == os.path.expanduser('~/hw/results/train')")
  hf download Qwen/Qwen3-4B-Instruct-2507 --exclude "*.pth" > /dev/null
  cd "$APP" && python3 ai/train/prepare_data.py
  unset HF_TOKEN
  ls -la ~/hw/results/train/
  ;;
train)
  echo train > ~/hw/PHASE
  cd "$APP" && setsid nohup torchrun --nproc_per_node 2 ai/train/train.py < /dev/null > ~/train.log 2>&1 &
  echo "train pid $!"; sleep 60; tail -3 ~/train.log
  ;;
serve)
  CFG="${1:?c1|c2|c3}"
  # NGINX needs 2 descriptors per streamed request; the default soft limit (1024) breaks N=512.
  ulimit -n 65535 2>/dev/null || ulimit -n "$(ulimit -Hn)"
  read -r AI_API_KEY
  printf '"Bearer %s" 1;\n' "$AI_API_KEY" > /etc/nginx/api_key.conf && chmod 600 /etc/nginx/api_key.conf
  unset AI_API_KEY
  mkdir -p "$SERVING"
  stop_all
  cp "$APP/ai/serve/nginx_c1.conf" "$APP/ai/serve/nginx_c2.conf" "$SERVING/"
  cp "$APP/ai/serve/nginx_c3.conf" "$SERVING/nginx.conf"
  case "$CFG" in
    c1) GPUS=0 MAX_NUM_SEQS=1 bash "$APP/ai/serve/start_c3.sh" ;;
    c2) GPUS=0 bash "$APP/ai/serve/start_c3.sh" ;;
    c3) bash "$APP/ai/serve/start_c3.sh" ;;
  esac
  nginx -t -c "$APP/ai/serve/nginx_$CFG.conf" && nginx -c "$APP/ai/serve/nginx_$CFG.conf"
  PORTS=8001; [ "$CFG" = c3 ] && PORTS="8001 8002"
  for p in $PORTS; do   # each replica loads the model (~1-3 min); 5 min cap
    for i in $(seq 1 150); do curl -sf -o /dev/null http://127.0.0.1:$p/health && break; kill -0 "$(cat "$SERVING/vllm_gpu$((p - 8001)).pid")" 2>/dev/null || break; sleep 2; done
    curl -sf -o /dev/null http://127.0.0.1:$p/health && echo "replica :$p up" || { echo "replica :$p NOT up"; tail -20 "$SERVING"/vllm_gpu$((p - 8001)).log; exit 1; }
  done
  curl -s -D - -o /dev/null http://127.0.0.1:8080/healthz | grep -iE "^HTTP|^x-upstream"
  ;;
stop)
  stop_all; echo stopped
  ;;
feed)
  pkill -f "ai/ops/feed.py" || true
  setsid nohup python3 "$APP/ai/ops/feed.py" < /dev/null > ~/feed.log 2>&1 &
  sleep 1; curl -s http://127.0.0.1:8090/tunnel/status.json; echo
  ;;
*) echo "unknown step $STEP"; exit 2 ;;
esac
