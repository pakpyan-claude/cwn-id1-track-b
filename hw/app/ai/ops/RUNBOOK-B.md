# RUNBOOK · แทร็ก B VoiceOfCustomer บนเครื่องเช่า 2 GPU

ลำดับคำสั่งตั้งแต่เช่าเครื่องจนลบเครื่อง ใช้คู่กับ README "ระบบหลักฐาน" · ป้ายเครื่อง `hw-1b-m8nn37` · nonce `m8nn372aosg5` · SEED `368965357`

ไฟล์ลับทั้งหมดอยู่นอก repo ใน `D:\AI Coding\cwn-id1-kit\` (`track-b\.env` = `GH_EVIDENCE_TOKEN` · `vast_state.json` · `devtoolSSH`) · `HF_TOKEN` และ `VAST_API_KEY` อยู่ใน `.env` ของ `03_week03/01_VastAi_Skill` · ค่าลับส่งผ่าน stdin เท่านั้น (ดูท้ายไฟล์)

ซ้อมกับ vLLM image `v0.34.0` แล้ว (ยกเว้นการเปิด vLLM บน GPU ซึ่งเครื่องเราทำไม่ได้): ดู `results/answers/S3-rehearsal.md` หัวข้อ "ซ้อมกับ vLLM 0.34" · **การเปิด vLLM ครั้งแรกเกิดบนเครื่องเช่า: ถ้า replica ไม่ขึ้น ให้ดู `results/serving/vllm_gpu0.log` ก่อนแก้**

## งบเวลา (≈ 2 ชั่วโมง · ≈ $0.95 บน RTX 3090 × 2)

| ช่วง | ประมาณ | เพดาน |
|---|---:|---:|
| เช่า · recorder · setup (ติดตั้ง vLLM · ดาวน์โหลด 4B 8 GB) | 20 นาที | 30 |
| train (`train.py` หยุดเองที่ 40 นาที) | 25 นาที | 60 |
| eval (val 800 × 2 · ชุดลับ 200 × 2) | 15 นาที | 60 |
| serve + E2E บนเว็บ | 10 นาที | — |
| load c1 · c2 · c3 | 45 นาที | — |
| failover · teardown | 10 นาที | — |

ถ้าเกิน 3.5 ชั่วโมงหรือเครดิตเหลือต่ำกว่า $0.50 ให้ข้ามส่วนที่เหลือของ load ไปทำ failover และ teardown ก่อนเครดิตหมด (เครดิตหมดกลางทาง = เครื่องหยุด หลักฐานขาดตอน)

## ตัวแปรบนเครื่องเรา (Git Bash)

```bash
cd "/d/AI Coding/cwn-id1-track-b/hw/app"
KIT="/d/AI Coding/cwn-id1-kit"; CENV="/d/AI Coding/Teaching_CWN2026/03_week03/01_VastAi_Skill/.env"
PY=/c/Users/Admin/AppData/Local/Programs/Python/Python313/python.exe
val() { grep -m1 "^$1=" "$2" | cut -d= -f2- | tr -d '\r'; }     # อ่านค่าโดยไม่แสดง
# หลังเช่า: IID=<instance id> H=<ssh host> P=<ssh port>
SSH="ssh -i $KIT/devtoolSSH -p $P -o StrictHostKeyChecking=accept-new root@$H"
SCP="scp -i $KIT/devtoolSSH -P $P"
```

## 0 · เช่าเครื่อง (เริ่มเสียเงิน)

```bash
$PY ai/ops/rent.py --env "$CENV" search --max-dph 0.6   # RTX 3090 / A5000 2x24GB · rel >= 0.99 · ไม่เอาเครื่องในจีน (HF ช้า/บล็อก)
$PY ai/ops/rent.py --env "$CENV" create <offer_id> --label hw-1b-m8nn37 --disk 80
$PY ai/ops/rent.py --env "$CENV" wait <IID>             # running + ssh host/port (เกิน 15 นาที = destroy แล้วเลือกใหม่)
```
disk 80 GB: pip ของ vLLM + torch ≈ 15 GB · โมเดล 8 GB · checkpoint · log

## 1 · recorder เป็นงานแรก (phase `setup`)

```bash
$SCP "$KIT/track-b/recorder.py" "$KIT/track-b/hidden_eval_p02_voice_of_customer.zip" ai/ops/remote_b.sh root@$H:~/
val GH_EVIDENCE_TOKEN "$KIT/track-b/.env" | $SSH "bash ~/remote_b.sh recorder $IID"
$PY ai/ops/rent.py --env "$CENV" show $IID --out /tmp/vast_instance_start.json   # ลบ extra_env jupyter_token onstart แล้ว
$SCP /tmp/vast_instance_start.json root@$H:~/evidence/evidence/live/
```

## 2 · setup

```bash
val HF_TOKEN "$CENV" | $SSH 'bash ~/remote_b.sh setup'     # ต้องเห็นเวอร์ชัน vllm 0.34.0 · "True 2" · split 8000/800
$SSH 'bash ~/remote_b.sh feed'
```
อีก 2 แท็บบนเครื่องเรา:
```bash
ssh -i "$KIT/devtoolSSH" -p $P -N -L 8090:127.0.0.1:8090 root@$H                      # แท็บ tunnel
$PY ai/ops/timelapse.py --state "$KIT/vast_state.json" --ssh-host $H --ssh-port $P --ssh-key "$KIT/devtoolSSH"
```
timelapse จับภาพเฉพาะ phase `train` / `eval` · ทุกภาพต้องขึ้น `scp ok`

## 3 · train (≤ 60 นาที)

```bash
$SSH 'bash ~/remote_b.sh train'                                           # torchrun 2 GPU เบื้องหลัง
$SSH 'tail -3 ~/train.log; tail -2 ~/hw/results/train/train-log.csv'      # ดูเป็นระยะ
$SSH 'ls ~/hw/results/train/adapter ~/hw/results/train/adapter.tar.gz && cat ~/hw/results/train/val-log.csv'
```

## 4 · eval (≤ 60 นาที)

```bash
AIK=$(openssl rand -hex 24); printf 'AI_API_KEY=%s\n' "$AIK" > "$KIT/track-b/ai_api_key.env"
$SSH 'echo eval > ~/hw/PHASE'
echo "$AIK" | $SSH 'bash ~/remote_b.sh serve c3'                                     # replica :8001 :8002 up
echo "$AIK" | $SSH 'read -r AI_API_KEY; export AI_API_KEY; cd ~/hw/app && python3 ai/train/eval_val.py --metrics-out ~/hw/results/train/val_metrics.json'
echo "$AIK" | $SSH 'read -r AI_API_KEY; export AI_API_KEY; cd ~/hw/app && python3 ai/train/eval_hidden.py --hidden ~/hidden_eval'
```
ตรวจ: trained − baseline บน val ≥ 0.030 · ชุดลับ 200/200 ทั้ง 2 ไฟล์ · error 0 · upstream มีทั้ง :8001 และ :8002
จากนั้นหยุด timelapse (Ctrl-C) แล้วทำวิดีโอบนเครื่องเช่า:
```bash
$SSH 'apt-get install -y -qq ffmpeg >/dev/null; cd ~/evidence/evidence/live/timelapse && for k in train eval; do ffmpeg -y -loglevel error -framerate 1 -i frames/${k}_%04d.jpg -vf scale=1280:-2 -c:v libx264 -crf 28 -preset slow -pix_fmt yuv420p $k.mp4; done; ls -la'
```

## 5 · serve · C1 (เว็บบนเครื่องเรา AI_MODE=gpu)

```bash
$SSH 'echo serve > ~/hw/PHASE'
ssh -i "$KIT/devtoolSSH" -p $P -N -L 18080:127.0.0.1:8080 root@$H         # แท็บ tunnel ที่ 2
```
แก้ `hw/app/.env` (gitignored): `AI_MODE=gpu` · `AI_BASE_URL=http://host.docker.internal:18080` · `AI_API_KEY=<ค่าใน ai_api_key.env>` · `VAST_INSTANCE_ID=$IID` แล้ว `docker compose up -d web` · ส่งข้อความจริงจากเว็บ ≥ 20 รายการ (ต้องเห็นทั้ง GPU 0 และ GPU 1 ใน `/telemetry`) · อัด GIF ระหว่างส่ง

## 6 · load (c1 → c2 → c3)

```bash
$SSH 'echo load > ~/hw/PHASE'
for c in c1 c2 c3; do
  echo "$AIK" | $SSH "bash ~/remote_b.sh serve $c"
  echo "$AIK" | $SSH "ulimit -n 65535; read -r AI_API_KEY; export AI_API_KEY; cd ~/hw && python3 app/ai/loadgen/loadgen.py --config $c --manifest ~/hidden_eval/manifest.csv --input-dir ~/hidden_eval"
done
```
loadgen หยุดไล่ระดับเองเมื่อผิด SLO (p95 ttft ≤ 2,000 ms · p5 speed ≥ 15 tok/s · error < 1%)

## 7 · failover

```bash
$SSH 'echo failover > ~/hw/PHASE'
echo "$AIK" | $SSH "bash ~/remote_b.sh serve c3"
echo "$AIK" | $SSH "read -r AI_API_KEY; export AI_API_KEY; cd ~/hw && python3 app/ai/loadgen/loadgen.py --config failover --manifest ~/hidden_eval/manifest.csv --input-dir ~/hidden_eval --restart-cmd 'GPUS=1 bash ~/hw/app/ai/serve/start_c3.sh'"
```

## 8 · teardown (ตามขั้นที่ 7 ของ README)

```bash
$SSH 'echo teardown > ~/hw/PHASE; bash ~/remote_b.sh stop'
$PY ai/ops/rent.py --env "$CENV" show $IID --out /tmp/vast_instance_end.json && $SCP /tmp/vast_instance_end.json root@$H:~/evidence/evidence/live/
$SCP -r root@$H:~/hw/results ./_results_from_rental        # ห้ามแก้ไฟล์ที่ recorder บันทึกไว้หลังจากนี้
$SCP root@$H:~/hw/results/train/adapter.tar.gz "$KIT/track-b/"   # asset ของ Release
$SSH 'kill $(pgrep -f recorder.py); sleep 30; tail -2 ~/recorder.log'   # ต้องเห็น final_push=ok (ห้าม kill -9)
$PY ai/ops/rent.py --env "$CENV" destroy $IID && $PY ai/ops/rent.py --env "$CENV" list > instances_empty.txt
```
แล้วทำ `vast_backcheck.mp4` ภายใน 60 นาที (`backcheck.py`) · `vast_billing.csv` หลัง 1–24 ชั่วโมง (`billing_csv.py`) · push ไฟล์ปิดงานขึ้น `evidence-live` · ลบ token `hw-evidence-1b` บน GitHub

## รูปแบบการส่งค่าลับ

คัดลอก `remote_b.sh` ขึ้นเครื่องก่อน แล้วส่งค่าทาง stdin 1 บรรทัด:
```bash
val GH_EVIDENCE_TOKEN "$KIT/track-b/.env" | $SSH "bash ~/remote_b.sh recorder $IID"
val HF_TOKEN "$CENV"                      | $SSH "bash ~/remote_b.sh setup"
echo "$AIK"                               | $SSH "bash ~/remote_b.sh serve c3"
```
ค่าจะไม่ปรากฏบนหน้าจอ ไม่อยู่ในประวัติคำสั่ง และไม่ถูกเขียนลงไฟล์บนเครื่องเช่า (ยกเว้น `AI_API_KEY` ใน `/etc/nginx/api_key.conf` ซึ่งอยู่นอก `~/hw/results`)
