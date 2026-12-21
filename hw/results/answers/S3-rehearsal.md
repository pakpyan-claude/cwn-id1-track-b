# ซ้อมก่อนเช่าเครื่อง · VoiceOfCustomer (แทร็ก B)

วันที่ 2026-12-19 · เครื่องเรา (Windows · ใช้ CPU) · venv แยก `torch 2.16 CPU · transformers 5.27 · peft 0.22 · datasets`
ไม่ใช่หลักฐานของระยะ M/C: ใช้ Qwen3 จิ๋วที่สร้างจาก config ในเครื่องและข้อความสังเคราะห์

| ขั้นที่ซ้อม | คำสั่ง | ผล |
|---|---|---|
| เทรน + eval | `python ai/train/smoke_test.py --work-dir <tmp>` | 62/62 checks ผ่านใน 45 วินาที · train 2 epoch → adapter + `adapter.tar.gz` · `eval_val.py` ทั้ง `--backend local` · `--backend http` (stub vLLM) · `--score-only` · ได้ `train-log.csv` · `val-log.csv` · `curves.png` · `model-card.json` · `val_predictions.jsonl` |
| loadgen stream c3 | stack โหมดจำลอง (`docker compose`) · `loadgen.py --config c3 --levels 1 8` | ttft p95 206 ms · error 0% · อ่าน `X-Request-Id` · `X-Upstream` จาก NGINX · กระจาย 2 upstream |
| NGINX | `nginx -t` ใน `nginx:1.27-alpine` ทั้ง c1 · c2 · c3 | ผ่านทั้ง 3 ไฟล์ |
| Failover | stack โหมดจำลอง · `loadgen.py --config failover` หยุด `mock-ai-1` ที่วินาที 30 แล้วเปิดกลับหลังวินาที 90 | หยุดที่ 30.01 s · error 0/0/0 · stream_broken 0/0/0 · pass · `failover_timeline.json` ครบทุกช่อง |
| Dashboard | `dashboard/index.html?base=…` กับ CSV ของ smoke | กราฟ train loss · val loss · macro-F1 แสดงได้ · หน้าเป็นกรอบตายตัว 1280×720 (สำหรับ timelapse) จับภาพด้วยหน้าต่าง ≥ 1280×720 |

## บั๊กที่เจอและแก้แล้ว

1. **ไม่มีไฟล์ NGINX ของ c1 · c2 · c3** (โจทย์ C3 ต้องส่ง `nginx.conf` · `nginx_c1.conf` · `nginx_c2.conf`) → เพิ่ม `ai/serve/nginx_c1/c2/c3.conf`: `least_conn` · `proxy_buffering off` · `proxy_next_upstream error timeout non_idempotent` · `max_fails=1 fail_timeout=30s` · รูปแบบล็อกของโจทย์ (ป้าย `hw-1b-m8nn37`) · API key อยู่ใน `/etc/nginx/api_key.conf` ที่ไม่ commit
2. **ไม่มีขั้น Failover (C4)** → เพิ่มโหมด `--config failover` ใน `loadgen.py`: N_f จาก `summary.json` · 90 วินาที · `--stop-cmd` ที่วินาที 30 (ค่าเริ่มต้น `kill "$(cat results/serving/vllm_gpu1.pid)"`) · นับ error และ `stream_broken` แยกช่วง · เขียน `failover_timeline.json` และ `summary["failover"]`
3. **`start_c3.sh` เปิดได้แค่แบบ c3** → เพิ่ม `GPUS` และ `MAX_NUM_SEQS`: c1 = `GPUS=0 MAX_NUM_SEQS=1` · c2 = `GPUS=0` · เปิด GPU 1 กลับหลัง Failover = `GPUS=1`

## ซ้อม `prepare_data.py` กับ wisesight จริง

ผล: train 8,000 (pos 1,387 · neu 4,443 · neg 2,002 · q 168) · val 800 (145 · 426 · 218 · 11) · เลขแถวตรงสูตร `sorted(random.Random(SEED).sample(...))` ทั้งสองชุด · `common.load_examples()` ที่ `train.py` ใช้อ่านได้ครบ · ไม่ได้โหลด split `test`

4. **`split.json` ไม่ตรงรูปแบบของโจทย์กลาง** — ใช้คีย์ `validation` (โจทย์: `train` และ `val`) และ sha256 คิดจากข้อความที่ตัดเหลือ 500 ตัว (โจทย์: ข้อความหลังตัดช่องว่างหัวท้าย) ซึ่งมีผลจริงกับ 212 ข้อความที่ยาวเกิน 500 → แก้ทั้งสองข้อ · เขียนไฟล์ลงโฟลเดอร์เดียวกับ `train.py` (`<hw>/results/train` หรือ `$RESULTS_DIR`) แทนโฟลเดอร์ปัจจุบัน

## ยังซ้อมไม่ได้

- Qwen3-4B จริง: เครื่องเรามี VRAM 4 GB
- vLLM + LoRA และ loadgen ระดับสูง: ต้องใช้เครื่องเช่า

## ซ้อมกับ vLLM 0.34 ก่อนเช่าเครื่อง (2026-12-21)

ซ้อมใน Docker image `vllm/vllm-openai:v0.34.0` และ venv บนเครื่องเรา ใช้ Qwen3-0.6B แทน 4B (tokenizer ชุดเดียวกัน)

**ซ้อม vLLM บน GPU ไม่ได้:** Docker Desktop ของเครื่องนี้ใช้ Hyper-V ไม่มี WSL2 container จึงมองไม่เห็น GPU (`libnvidia-ml.so.1` not found) และ vLLM ไม่รองรับ Windows โดยตรง การเปิด vLLM จริงครั้งแรกจึงเกิดบนเครื่องเช่า

| ขั้นที่ซ้อม | ผล |
|---|---|
| เวอร์ชันใน image | vllm 0.34.0 · torch 2.14.0+cu130 (ต้องใช้ driver ที่รองรับ CUDA 13) · transformers 5.22.2 · peft 0.22.0 · datasets 5.2.0 → `rent.py search` กรองเครื่อง `cuda_max_good ≥ 13.0` · `remote_b.sh` ติดตั้ง `vllm==0.34.0` |
| flag ของ vLLM | `--enable-lora` `--lora-modules voc=<dir>` (รูปแบบ name=path ยังใช้ได้) `--max-model-len` `--served-model-name` `--max-num-seqs` `--gpu-memory-utilization` มีครบใน `EngineArgs` · `max_lora_rank` ค่าเริ่มต้น 16 = rank ที่เทรน · route `/health` มีอยู่ |
| `prepare_data.py` ใน image | split.json · prompt.md · DATA-CARD.md สร้างได้ (ต้องมี `HF_TOKEN`) |
| `train.py` (torch CPU + transformers 5.22.2) | 6 step · loss 5.54 → 3.04 · `smoke_test.py` 62/62 ผ่านบน transformers 5.22.2 · adapter เป็น PEFT LoRA safetensors ไม่มี `modules_to_save` (vLLM โหลดได้) |
| `eval_hidden.py` (ใหม่) กับ stub vLLM | 13/13 ผ่าน: 200 บรรทัดต่อไฟล์ · เรียงตาม ORDER · schema ตรง · ไม่มี `truth` · คัดลอก manifest.csv · upstream 2 ตัว |
| `feed.py` + proxy ของ `timelapse.py` | `/tunnel/status.json` · `/tunnel/nvidia-smi.json` · หน้า dashboard ตอบ 200 · ไฟล์ที่ยังไม่มีตอบ 404 |

## บั๊กที่เจอและแก้ก่อนเช่า

5. **เตรียมข้อมูลก่อนเทรนช้ามาก:** `end_of_turn_token()` เรียก `tokenizer.get_vocab()` (สร้าง dict 151k ตัว) ทุกตัวอย่าง วัดได้ 289 ms ต่อตัวอย่าง = **42 นาทีก่อน step แรก** ซึ่งกินเวลาช่วง `train` 60 นาทีเกือบหมด → cache ต่อ tokenizer เหลือ 2.6 ms (0.4 นาที) token ids เหมือนเดิมทุกตัว
6. **vLLM เปิดไม่ขึ้นบน 24 GB:** Qwen3-4B-2507 ตั้ง context 262k เป็นค่าเริ่มต้น KV cache ไม่พอ vLLM จะปฏิเสธการเปิด → `start_c3.sh` ใส่ `--max-model-len 2048` (prompt + ข้อความ 500 ตัวอักษร + คำตอบ 16 token ไม่ถึง)
7. **`prepare_data.py` ต้องมี `HF_TOKEN`** แต่ขั้น setup ไม่ได้ส่ง → `remote_b.sh setup` อ่าน `HF_TOKEN` จาก stdin แล้ว unset หลังใช้
8. **loadgen ส่งข้อความดิบ** ไม่ตัดช่องว่างและไม่ตัดที่ 500 ตัวอักษร ต่างจากตอนเทรนและตอนวัดผล → ใช้กติกาเดียวกัน
9. **ไม่มีสคริปต์ชุดวัดผลลับ (C2)** → เพิ่ม `ai/train/eval_hidden.py` ใช้ `eval_val.http_one` ตัวเดียวกับ validation
10. **ไม่มีสคริปต์ปฏิบัติการบนเครื่องเช่า** → เพิ่ม `ai/ops/` (`rent.py` · `remote_b.sh` · `feed.py` · `timelapse.py` · `backcheck.py` · `billing_csv.py` · `RUNBOOK-B.md`) ดัดแปลงจากแทร็ก A ที่ใช้จริงแล้ว
