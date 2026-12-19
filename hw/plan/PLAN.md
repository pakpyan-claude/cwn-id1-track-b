# PLAN · voiceofcustomer

**โจทย์:** สร้างระบบ VoiceOfCustomer ครบชุด (แทร็ก B ข้อ 2 · ป้ายเครื่อง hw-1b-m8nn37 · nonce m8nn372aosg5 · SEED 368965357) ตาม hw/docs/DESIGN.md: เว็บ Next.js พอร์ต 3430 + PostgreSQL Outbox + Dispatcher + โหมดจำลอง nginx/mock-ai-0/mock-ai-1 ใน docker compose · สคริปต์เตรียม wisesight_sentiment และเทรน LoRA ของ Qwen/Qwen3-4B-Instruct-2507 ใต้ ai/train/ · Serving vLLM 1 replica ต่อ GPU หลัง NGINX ใต้ ai/serve/ · สคริปต์วัดคุณภาพ ai/eval/ · loadgen แบบ stream และ Failover ai/loadgen/ · Live Training Dashboard ใต้ dashboard/ · เอกสารอ้างอิงอยู่ใน cwd: hw/docs/ (USER-STORIES · REQUIREMENTS · DESIGN · TEST-DATA · BUGS-SECRET) และ hw/spec/ (PROBLEM.md = ไฟล์โจทย์ข้อ 2 · HOMEWORK.md = โจทย์กลาง: รูปแบบล็อก NGINX · schema predictions.jsonl · การวัด Serving แบบ stream · รูปแบบไฟล์ผล · ข้อกำหนดของเว็บ) อ่านก่อนเขียนโค้ด · ห้ามแก้ไฟล์ใน hw/

วางแผนเมื่อ 2026-12-19 04:50:48 · โควตาจริง (team.py quota --json) · ความพร้อม: team.py check --json · max agents 8 · แผนนี้ยังไม่ได้รันจริง (KC-QUEST จำลองเวลา)

## 1) บัญชีและโควตา

| บัญชี | ฝั่ง | ใช้ไป 5 ชม. | ใช้ไปสัปดาห์ | headroom | slot | เหลือหลังแผน (5ชม./สัปดาห์) | หมายเหตุ |
|---|---|---|---|---|---|---|---|
| yolo1 | yolo | 0% | 5% | 95.0% | 3 | 67.2% / 90.88% | จริง @2026-12-19T04:50 |
| yolo2 | yolo | 4% | 65% | 35.0% | 3 | 95.5% / 34.94% | จริง @2026-12-19T04:50 |
| cyolo1 | cyolo | 50% | 0% | 50.0% | 3 | 16.5% / 95.78% | จริง @2026-12-18T22:47 · ไม่มีข้อมูล session → ถือว่าใช้ 50% |
| yolo3 | - | - | - | - | 0 | - | ไม่ใช้: not_logged_in (auth status: loggedIn false) |
| yolo4 | - | - | - | - | 0 | - | ไม่ใช้: not_logged_in (auth status: loggedIn false) |
| yolo5 | - | - | - | - | 0 | - | ไม่ใช้: not_logged_in (auth status: loggedIn false) |
| cyolo2 | - | - | - | - | 0 | - | ไม่ใช้: not_logged_in (Not logged in) |
| cyolo3 | - | - | - | - | 0 | - | ไม่ใช้: not_logged_in (Not logged in) |
| cyolo4 | - | - | - | - | 0 | - | ไม่ใช้: not_logged_in (Not logged in) |
| cyolo5 | - | - | - | - | 0 | - | ไม่ใช้: not_logged_in (Not logged in) |

## 2) DAG

![DAG](dag.png)

**สายวิกฤต:** B01 → B03 → B06 → B07 → B14 · ยาว 9.6M tok

## 3) ตารางแจกงาน + เหตุผล KC-QUEST

| บล็อก | ชื่อ | สกิล | ขนาด·c | รอ | rank | บัญชี | นาที | เหตุผล KC-QUEST (คะแนน U F R V L) |
|---|---|---|---|---|---|---|---|---|
| **B01** | โครงโปรเจกต์ docker compose + DB schema | cyolo | S·0.6 | – | 9.6 | cyolo1 | 0.0–3.0 | ผู้ทำ: cyolo1 19.1 (U=0.033 F=0.002 S=0.484 S=0.7 L=0.0) · 0.60M tok ≈ 5ชม. 1.56% / สัปดาห์ 0.2% |
| B08 | เลือก LoRA/QLoRA · rank · epoch · 1 หรือ 2 GPU | debate | S·0.6 | – | 5.7 | yolo1+cyolo1+yolo2 | 0.0–4.9 | ผู้ตอบ A: yolo1 51.8 (U=0.703 F=0.002 S=0.984 S=0.594 L=0.0) · 0.60M tok ≈ 5ชม. 1.56% / สัปดาห์ 0.2% · อันดับ 2 yolo2 36.3 | ผู้ตอบ B: cyolo1 7.7 (U=0.033 F=0.002 S=0.453 S=0.416 L=0.667) · 0.60M tok ≈ 5ชม. 1.56% / สัปดาห์ 0.2% | ผู้ตัดสิน: yolo2 36.4 (U=0.328 F=0.002 S=0.955 S=0.594 L=0.0) · 0.18M tok ≈ 5ชม. 0.47% / สัปดาห์ 0.06% |
| B02 | โลโก้ VoiceOfCustomer (วาดด้วยสคริปต์) | cyolo | S·0.6 | – | 5.1 | cyolo1 | 0.0–3.0 | ผู้ทำ: cyolo1 10.6 (U=0.033 F=0.002 S=0.469 S=0.372 L=0.333) · 0.60M tok ≈ 5ชม. 1.56% / สัปดาห์ 0.2% |
| B09 | เตรียม wisesight_sentiment + split.json + prompt.md | cyolo | M·1.5 | B01 | 6.6 | cyolo1 | 3.0–8.0 | ผู้ทำ: cyolo1 11.5 (U=0.033 F=0.005 S=0.414 S=0.482 L=0.333) · 1.50M tok ≈ 5ชม. 3.9% / สัปดาห์ 0.49% |
| B11 | Serving vLLM 2 GPU + LoRA + NGINX c1/c2/c3 | cyolo | M·1.5 | B01 | 4.5 | cyolo1 | 3.0–8.0 | ผู้ทำ: cyolo1 5.3 (U=0.033 F=0.005 S=0.375 S=0.328 L=0.667) · 1.50M tok ≈ 5ชม. 3.9% / สัปดาห์ 0.49% |
| B04 | mock-ai-0/1 แบบ OpenAI + logprobs + NGINX โหมดจำลอง | cyolo | M·1.5 | B01 | 3 | cyolo1 | 4.9–9.9 | ผู้ทำ: cyolo1 3.1 (U=0.033 F=0.005 S=0.336 S=0.218 L=0.667) · 1.50M tok ≈ 5ชม. 3.9% / สัปดาห์ 0.49% |
| **B03** | กติกา R1–R4 · G1–G12 · parseAnswer · BUG_MODE + unit test | review | M·1.5 | B01 | 9 | yolo1+cyolo1 | 8.0–20.0 | ผู้ทำ: yolo1 56.5 (U=0.703 F=0.005 S=0.945 S=0.938 L=0.0) · 1.50M tok ≈ 5ชม. 3.9% / สัปดาห์ 0.49% · อันดับ 2 yolo2 41.2 | ผู้ตรวจ: cyolo1 8.7 (U=0.033 F=0.003 S=0.278 S=0.657 L=0.667) · 0.75M tok ≈ 5ชม. 1.95% / สัปดาห์ 0.24% |
| B12 | สคริปต์วัดคุณภาพ + loadgen แบบ stream + Failover | cyolo | M·1.5 | B11 | 3 | cyolo1 | 8.0–13.1 | ผู้ทำ: cyolo1 5.8 (U=0.033 F=0.005 S=0.297 S=0.218 L=0.333) · 1.50M tok ≈ 5ชม. 3.9% / สัปดาห์ 0.49% |
| B10 | สคริปต์เทรน LoRA + วัด Validation (Baseline เทียบ) | review | L·3 | B08, B09 | 5.1 | yolo1+cyolo1 | 9.9–33.8 | ผู้ทำ: yolo1 46.0 (U=0.703 F=0.01 S=0.867 S=0.531 L=0.333) · 3.00M tok ≈ 5ชม. 7.8% / สัปดาห์ 0.98% · อันดับ 2 yolo2 34.8 | ผู้ตรวจ: cyolo1 3.9 (U=0.033 F=0.005 S=0.239 S=0.372 L=0.667) · 1.50M tok ≈ 5ชม. 3.9% / สัปดาห์ 0.49% |
| **B06** | API: auth · ส่งชุด · ผล · แก้ผล · รายงาน · test API | yolo | L·3 | B01, B03 | 7.5 | yolo1 | 20.0–34.7 | ผู้ทำ: yolo1 48.5 (U=0.703 F=0.01 S=0.789 S=0.781 L=0.333) · 3.00M tok ≈ 5ชม. 7.8% / สัปดาห์ 0.98% · อันดับ 2 yolo2 38.6 |
| B05 | Dispatcher: G4 ด่วน 4:1 · G5 ลองซ้ำ · G6 เพดาน | review | M·1.5 | B01, B03 | 3 | yolo1+cyolo1 | 20.0–31.9 | ผู้ทำ: yolo1 37.5 (U=0.703 F=0.005 S=0.75 S=0.312 L=0.667) · 1.50M tok ≈ 5ชม. 3.9% / สัปดาห์ 0.49% · อันดับ 2 yolo2 31.8 | ผู้ตรวจ: cyolo1 4.6 (U=0.033 F=0.003 S=0.219 S=0.218 L=0.333) · 0.75M tok ≈ 5ชม. 1.95% / สัปดาห์ 0.24% |
| B13 | Live Training Dashboard 1280×720 | cyolo | S·0.6 | B10 | 2.1 | cyolo1 | 33.8–36.8 | ผู้ทำ: cyolo1 6.7 (U=0.033 F=0.002 S=0.204 S=0.153 L=0.0) · 0.60M tok ≈ 5ชม. 1.56% / สัปดาห์ 0.2% |
| **B07** | หน้าเว็บทั้งหมด + data-testid | yolo | L·3 | B02, B06 | 4.5 | yolo1 | 34.7–49.4 | ผู้ทำ: yolo1 45.5 (U=0.703 F=0.011 S=0.672 S=0.469 L=0.0) · 3.00M tok ≈ 5ชม. 7.8% / สัปดาห์ 0.98% · อันดับ 2 yolo2 33.9 |
| **B14** | รวมระบบ + ทดสอบโหมดจำลอง | cyolo | M·1.5 | B04, B05, B07, B10, B12, B13 | 1.5 | cyolo1 | 49.4–54.4 | ผู้ทำ: cyolo1 5.5 (U=0.033 F=0.005 S=0.165 S=0.109 L=0.0) · 1.50M tok ≈ 5ชม. 3.9% / สัปดาห์ 0.49% |

## 4) Gantt

![Gantt](gantt-plan.png)

## 5) รอบแจกงาน

| นาทีที่ | บล็อกที่เริ่ม |
|---|---|
| 0.0 | B01→cyolo1, B02→cyolo1, B08→yolo1+cyolo1+yolo2 |
| 3.0 | B09→cyolo1, B11→cyolo1 |
| 4.9 | B04→cyolo1 |
| 8.0 | B12→cyolo1, B03→yolo1+cyolo1 |
| 9.9 | B10→yolo1+cyolo1 |
| 20.0 | B06→yolo1, B05→yolo1+cyolo1 |
| 33.8 | B13→cyolo1 |
| 34.7 | B07→yolo1 |
| 49.4 | B14→cyolo1 |

## 6) สรุป

- รวม ≈ **54 นาที** · worker พร้อมกันสูงสุด 5
- ตัวปรับเวลา k (จาก run ก่อน): {"yolo": 0.588, "cyolo": 0.269, "review": 0.545, "debate": 0.541}
- ขั้นต่อไป: `dagplan.py export voiceofcustomer` → `dagplan.py run voiceofcustomer` (ใช้โทเคนจริง ทำเมื่อผู้ใช้สั่ง)

## 7) บล็อกที่เสี่ยงที่สุด: B10 สคริปต์เทรน LoRA + วัด Validation

| เหตุผล | รายละเอียด |
|---|---|
| ทดสอบจริงได้บนเครื่องเช่าเท่านั้น | บนเครื่องเราไม่มี GPU 24 GB สำหรับ Qwen3-4B จึงตรวจได้แค่ว่าโค้ดรันผ่านกับโมเดลเล็กและข้อมูลชุดเล็ก · ข้อผิดพลาดที่เหลือจะโผล่ตอนช่วง `train` ซึ่งเสียค่าเช่าทุกนาที |
| เวลาจำกัดแข็ง | ช่วง `train` ต้องไม่เกิน 60 นาที บน 8,000 ข้อความ · ถ้าค่าใน `DECISION.md` (B08) ประเมินเวลาผิด ต้องเทรนใหม่ทั้งรอบ |
| ส่งผลต่อคะแนนหลายหมวด | adapter (`adapter.tar.gz`) · `train-log.csv` · `val-log.csv` · `val_predictions.jsonl` ของ Baseline และโมเดลที่เทรน · เกณฑ์ `macro_f1` ≥ 0.450 และส่วนต่าง ≥ 0.030 เป็นอินพุตของระยะ M · C และของ Dashboard (B13) |
| งานใหญ่ที่สุดนอกสายวิกฤต | ขนาด L และอยู่ท้าย B08 กับ B09 · ถ้าวน review ครบ 2 รอบ จะชนเวลาเริ่ม B14 |

**วิธีลดความเสี่ยง:** ใช้ `review` ให้ Codex ตรวจตามเกณฑ์ done · ก่อนเช่าเครื่องรัน `train.py --max-steps 5 --model Qwen/Qwen3-0.6B --limit 50` บนเครื่องเรา ให้ไฟล์ CSV · adapter · val_predictions ออกครบรูปแบบ และตรวจว่า `conf_pct` จาก logprobs ตรงกับ `parseAnswer` ของเว็บ · ใส่ตัวจับเวลาให้หยุดเองที่ 55 นาทีแล้วเลือก checkpoint ที่ดีที่สุดที่มี

สายวิกฤตตามแผนคือ B01 → B03 → B06 → B07 → B14 (9.6 ล้านโทเคน) · B03 อยู่บนสายวิกฤตแต่ความเสี่ยงต่ำกว่า B10 เพราะทดสอบได้ครบบนเครื่องเราด้วย unit test จาก `TEST-DATA.md`

## 8) What-if: บัญชี Claude `yolo2` โควตาหมด

สั่ง `dagplan.py plan voiceofcustomer-whatif --accounts yolo1:80,yolo2:0,cyolo1:80` (บล็อกเดิมทุกบล็อก)

| แผน | บัญชีที่ใช้ได้ | ผล | เวลา |
|---|---|---|---|
| ปกติ | yolo1 · yolo2 · cyolo1 | แจกได้ 14/14 | ≈ 113.1 นาที |
| yolo2 หมด (บล็อกเดิม) | yolo1 · cyolo1 | **B08 debate แจกไม่ได้** เพราะต้องใช้ 3 บัญชีไม่ซ้ำกัน (ผู้ตอบ Claude · ผู้ตอบ Codex · ผู้ตัดสิน) → B10 · B13 · B14 ถูกบล็อกตามกัน · ทำได้ 10 บล็อก แต่ไม่มีสคริปต์เทรนและไม่ได้รวมระบบ | 75.6 นาที (ไม่ครบ) |
| yolo2 หมด + เปลี่ยน B08 เป็น `yolo` | yolo1 · cyolo1 | แจกได้ 14/14 · B08 ใช้ yolo1 5 นาที | ≈ 94.4 นาที |

![Gantt what-if: yolo2 หมด](gantt-whatif.png)

![Gantt what-if หลังเปลี่ยน B08 เป็น yolo](gantt-whatif-fix.png)

**ข้อสรุป:** บล็อกหลายบัญชี (`debate`) เป็นจุดเปราะเมื่อมีบัญชีน้อย · ถ้าก่อนรันพบว่าบัญชีใดเหลือโควตาไม่พอ ให้เปลี่ยน B08 เป็น `yolo` (เสียการถกเถียงสองฝั่ง แต่ยังได้ `DECISION.md`) หรือรอโควตารีเซ็ต · เวลาที่สั้นลงเป็นผลของการจำลองใน KC-QUEST ที่ไม่ต้องกันบัญชีผู้ตัดสินไว้ ไม่ได้แปลว่างานน้อยลง · `review` ยังใช้ได้เพราะผู้ทำเป็น Claude และผู้ตรวจเป็น Codex ซึ่งยังมีครบ

## 9) หมายเหตุการวางแผน

- แผนในหัวข้อ 1–6 เป็นฉบับโควตาจริง สร้างใน container `multi-account` ก่อนรัน B3 (`team.py quota --json`) · ยาว ≈ 54 นาที เพราะใช้ตัวปรับเวลา k ที่เรียนรู้จาก run ของแทร็ก A (`calib.json`)
- What-if ในหัวข้อ 8 จำลองตอนทำ B2 บนเครื่องเรา ใช้โควตาสมมติ 80% ทุกบัญชี (`--accounts`) แผนปกติตอนนั้นยาว ≈ 113.1 นาที · ข้อสรุปเรื่อง B08 ยังเหมือนเดิมกับโควตาจริง
- บัญชีที่มี: Claude 2 บัญชี (`yolo1` · `yolo2`) · Codex 1 บัญชี (`cyolo1`)
- สกิลตามแผน B2: `cyolo` 7 · `review` 3 · `yolo` 2 · `image` 1 · `debate` 1 · ก่อนรัน B3 เปลี่ยน B02 จาก `image` เป็น `cyolo` (บทเรียนจากแทร็ก A: บัญชี Codex นี้ไม่มีเครื่องมือสร้างภาพ) และเขียนเกณฑ์ done ของ B10 ให้ตรวจได้ใน container (smoke test บน CPU) จึงเหลือ 4 ชนิด: `cyolo` 8 · `review` 3 · `yolo` 2 · `debate` 1 · แผนฉบับ B2 เก็บไว้ที่ `blocks.b2.json`
- คง B08 เป็น `debate` ไว้ ถึงโควตาสัปดาห์ของ yolo2 จะเหลือน้อย เพราะถ้าเปลี่ยนเป็น `yolo` จะเหลือสกิล 3 ชนิด ต่ำกว่าเกณฑ์ B1 (≥ 4)
