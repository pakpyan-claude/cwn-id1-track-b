# REPORT · voiceofcustomer

**run:** `20261219-045101-aeko` · run dir `/workspace/.agent-team/20261219-045101-aeko`

| บล็อก | สกิล | บัญชีแผน | บัญชีจริง | นาทีแผน | นาทีจริง | calls | input | output | tokens* | สถานะ |
|---|---|---|---|---|---|---|---|---|---|---|
| B01 | cyolo | cyolo1 | cyolo1 | 3.0 | 12.067 | 2 | 145365 | 2920 | 25093 | ok |
| B02 | cyolo | cyolo1 | cyolo1 | 3.0 | 0.667 | 1 | 58763 | 1075 | 5517 | ok |
| B03 | review | yolo1+cyolo1 | cyolo1+yolo1+yolo2 | 12.0 | 9.617 | 4 | 385495 | 55697 | 296683 | ok |
| B04 | cyolo | cyolo1 | cyolo1 | 5.0 | 84.317 | 2 | 403046 | 6848 | 39146 | ok |
| B05 | review | yolo1+cyolo1 | cyolo1+yolo2 | 11.9 | 70.867 | 2 | 164920 | 55564 | 224186 | ok |
| B06 | yolo | yolo1 | yolo1 | 14.7 | 8.167 | 1 | 66 | 50660 | 176107 | ok |
| B07 | yolo | yolo1 | yolo1+yolo2 | 14.7 | 66.350 | 2 | 218 | 9868 | 261385 | ok |
| B08 | debate | yolo1+cyolo1+yolo2 | cyolo1+yolo1+yolo2 | 4.9 | 10.533 | 3 | 195018 | 45846 | 166369 | ok |
| B09 | cyolo | cyolo1 | cyolo1 | 5.0 | 1.083 | 1 | 152811 | 2619 | 25761 | ok |
| B10 | review | yolo1+cyolo1 | cyolo1+yolo1 | 23.9 | 89.183 | 4 | 1420511 | 120422 | 489923 | ok |
| B11 | cyolo | cyolo1 | cyolo1 | 5.0 | 1.317 | 1 | 228573 | 3166 | 29098 | ok |
| B12 | cyolo | cyolo1 | cyolo1 | 5.1 | 3.933 | 1 | 849109 | 10770 | 58722 | ok |
| B13 | cyolo | cyolo1 | cyolo1 | 3.0 | 2.217 | 1 | 205585 | 6344 | 32958 | ok |
| B14 | cyolo | cyolo1 | cyolo1 | 5.0 | 16.417 | 1 | 7787077 | 28718 | 143670 | ok |

\* tokens = input (ไม่รวม cache read) + cache_write + output ตามกติกา ledger ของ agent-team · รวม 1974618

สถานะ: ok=14

## ตัวปรับเวลา k (KC-QUEST ⑥ เรียนรู้)

| สกิล | จริง÷แผน | k ใหม่ | บล็อก |
|---|---|---|---|
| yolo | 2.535 | 1.367 | B06, B07 |
| cyolo | 3.578 | 1.593 | B01, B02, B04, B09, B11, B12, B13, B14 |
| review | 3.55 | 1.747 | B03, B05, B10 |
| debate | 2.15 | 1.184 | B08 |

บันทึกที่ `/workspace/plans/calib.json` · `plan` ครั้งถัดไปคูณเวลาด้วย k ของสกิล

## ภาพ

![Gantt จริง](gantt-actual.png)

![แผน vs จริง](compare.png)


## บล็อกที่คลาดจากแผนมากที่สุด

**B10 สคริปต์เทรน (review):** แผน 23.9 นาที · จริง 89.2 นาที (+65.3 นาที มากที่สุดในเชิงนาที) · 4 calls · 0.49 ล้านโทเคน (25% ของทั้ง run)

- **สาเหตุ 1 · หน่วยความจำของ container เต็ม:** Docker VM มี RAM 2 GB · ระหว่าง resume รอบ 1 มี codex · claude 2 ตัว · smoke test ของ B10 (venv torch CPU 2 process) และ stack ทดสอบที่ค้างจากแทร็ก A (5 container) ใช้หน่วยความจำพร้อมกัน → ระบบ swap หนัก · ผู้เขียน (yolo1) ใช้ 18 นาทีและ smoke test ผ่าน 108/108 แต่ผู้ตรวจ Codex รัน smoke test ซ้ำไม่จบใน 60 นาที → `timeout`
- **แก้:** ปิด stack ที่ค้างใน container แล้ว resume ด้วย `--per-account 1 --timeout 5400` · ผู้เขียนรอบใหม่ใช้โค้ดเดิมที่มีอยู่ 4 นาที · ผู้ตรวจ 4.6 นาที → APPROVED ในรอบ 1
- **บทเรียน:** แผน KC-QUEST คิดแค่โควตาของบัญชี ไม่ได้คิดหน่วยความจำของเครื่องที่รัน agent · ก่อนรันต้องเช็ก `free -m` และปิดของค้างจาก run ก่อน · จำกัด worker ต่อบัญชีตามหน่วยความจำ

**B04 mock-ai (cyolo):** แผน 5 นาที · จริง 84.3 นาที (16.9 เท่า มากที่สุดในเชิงสัดส่วน) · ครั้งแรกถูก OOM killer ฆ่าหลังเริ่ม 6 วินาที (`exit -9`) เพราะ cyolo1 ถูกสั่งพร้อมกัน 3 งาน · นาทีจริงนับตั้งแต่ครั้งแรกจนถึงครั้งที่ผ่านใน resume รอบ 2 จึงรวมช่วงรอ · งานจริงใช้ 2.9 นาที

**B05 · B07:** เกินแผนด้วยเหตุเดียวกัน (swap) · B07 รอบแรก timeout 60 นาที · รอบใหม่หลังคืนหน่วยความจำใช้ 2.7 นาที

## สรุปการรัน 3 รอบ

| รอบ | คำสั่ง | ผล |
|---|---|---|
| 1 | `dagplan.py run voiceofcustomer --detach` | ok 2 (B02 · B08) · B01 ถูก OOM ฆ่า (`exit -9`) → บล็อกที่เหลือถูกบล็อกตาม |
| 2 | `team.py run graph.json --resume 20261219-045101-aeko --max-total 2` | ok 7 (B01 · B03 · B05 · B06 · B09 · B11 · B12) · B04 OOM · B07 · B10 timeout · B13 · B14 ถูกบล็อก |
| 3 | ปิด stack ที่ค้างใน container → `team.py run graph.json --resume 20261219-045101-aeko --per-account 1 --max-total 2 --timeout 5400` | ok 14/14 |

ทั้ง run ใช้เวลา 04:51–06:52 (≈ 121 นาที เทียบแผน 54 นาที) · ledger 26 calls (ล้ม 4)

## ตรวจซ้ำบนเครื่องเรา (หลัง run)

นำ `app/` ออกมาจาก container แล้วสั่ง `docker compose up -d --build` บน Docker Desktop ของเครื่องเรา (ไฟล์ `.env` จาก `.env.example`)

- ครบ 5 service (web · db · nginx · mock-ai-0 · mock-ai-1) · `GET /api/health` → 200 `{"status":"ok"}`
- ส่งชุด 30 บรรทัดผ่าน `POST /api/batches` (staff1) วนค่าขอบ `[[neg:80]]`→ALERT · `[[neg:79]]`→WARN · `[[q:95]]`→WARN · `[[pos:49]]`→WARN · `[[pos:50]]`→OK · `[[neu:50]]`→OK · `ไง` (L=2)→INVALID → **ตรง 30/30 ใน 1.07 วินาที** · กระจายไป 2 upstream (16/14)
- `node --test web/lib/rules.test.mjs` (unit test ของ B03) → pass 71 fail 0
