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

## ยังซ้อมไม่ได้

- `prepare_data.py` กับ wisesight จริง และ Qwen3-4B จริง: เครื่องเรามี VRAM 4 GB
- vLLM + LoRA และ loadgen ระดับสูง: ต้องใช้เครื่องเช่า
