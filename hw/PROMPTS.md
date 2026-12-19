# PROMPTS · VoiceOfCustomer (แทร็ก B ข้อ 2)

พรอมต์ที่ใช้จริงในแต่ละขั้น · คำตอบของ AI เก็บใน `hw/results/answers/` · เครื่องมือ: Claude Code (Claude Opus 5.5)

## ระยะ A · Requirement และ Design

### A0 · สรุปงานจากโจทย์

```text
อ่านโฟลเดอร์ 05_Final_Homework แล้วสรุปเป็นขั้นตอนงานที่ต้องทำ ในแต่ละ step
โดยผู้สอบ สุ่มข้อสอบ แทร็ก A + B ได้หัวข้อเป็น
ID: 1
แทร็ก A : 10 CoolerCheck
แทร็ก B : 2 VoiceOfCustomer
```

คำตอบ: [results/answers/A0-overview.md](results/answers/A0-overview.md)

### A1–A4 · เอกสารระยะ A

```text
ทำแทร็ก B ต่อ
```

บริบทที่ให้ AI ใช้: บทสัมภาษณ์ลูกค้า (หัวข้อ 1.1) · กติกา R1–R4 · ตัวชี้วัด · SLO ในไฟล์โจทย์ข้อ 2 · กติกากลาง G1–G12 · ข้อกำหนดของเว็บเพื่อการตรวจ · เกณฑ์คะแนน A1–A4 ในโจทย์กลาง · โครงเอกสารเดียวกับที่ทำแล้วในแทร็ก A

ผลลัพธ์: `docs/USER-STORIES.md` · `docs/REQUIREMENTS.md` · `docs/DESIGN.md` · `docs/TEST-DATA.md` · `docs/BUGS-SECRET.md` · บันทึกคำตอบ [results/answers/A1-A4.md](results/answers/A1-A4.md)

## ระยะ B · Planning และ Build

### B1–B2 · แตกบล็อก · DAG · Gantt · What-if

```text
เริ่ม Step 2
```

บริบทที่ให้ AI ใช้: สกิล `dag-planner` (กติกาแตกบล็อก · ตารางสกิล · ฟิลด์ของ `blocks.json`) · `docs/DESIGN.md` · ข้อกำหนด "วิธีสร้าง" และเกณฑ์ B1–B2 ในโจทย์กลาง · บัญชีที่มี Claude 2 + Codex 1

คำสั่งที่รัน (สคริปต์ `dag-planner/scripts/dagplan.py` บนเครื่องเรา โควตาเป็นค่าสมมติ):

```bash
dagplan.py dag voiceofcustomer --blocks hw/plan/blocks.json
dagplan.py plan voiceofcustomer --accounts yolo1:80,yolo2:80,cyolo1:80
dagplan.py plan voiceofcustomer-whatif --accounts yolo1:80,yolo2:0,cyolo1:80
dagplan.py plan voiceofcustomer-fix --accounts yolo1:80,yolo2:0,cyolo1:80    # B08 เปลี่ยนเป็น yolo
```

ผลลัพธ์: `plan/blocks.json` · `plan/PLAN.md` · `plan/dag.png` · `plan/gantt-plan.png` · `plan/gantt-whatif.png` · `plan/gantt-whatif-fix.png`

### B3 · ให้ทีม agent สร้างโค้ดจริง

```text
เริ่มแทร็ก B
```

บริบทที่ให้ AI ใช้: `plan/blocks.json` (แก้ B02 · B10 ก่อนรันตามบทเรียนจากแทร็ก A) · `docs/` · `spec/PROBLEM.md` (= โจทย์ข้อ 2) · `spec/HOMEWORK.md` (= โจทย์กลาง) คัดลอกเข้า `/workspace/plans/voiceofcustomer/app/hw/` ใน container `multi-account` · สกิล `dag-planner` และ `agent-team`

คำสั่งที่รัน (ใน container):

```bash
team.py quota
dagplan.py dag voiceofcustomer --blocks /workspace/plans/voiceofcustomer/blocks.json
dagplan.py plan voiceofcustomer        # โควตาจริง · k จาก run แทร็ก A
dagplan.py export voiceofcustomer
dagplan.py run voiceofcustomer --detach                                   # รอบ 1: B01 ถูก OOM ฆ่า
team.py run graph.json --resume 20261219-045101-aeko --max-total 2         # รอบ 2: ok 7 · OOM/timeout 3
# ปิด stack ที่ค้างใน container (แทร็ก A · b07pg · next-server)
team.py run graph.json --resume 20261219-045101-aeko --per-account 1 --max-total 2 --timeout 5400   # รอบ 3: ok 14/14
dagplan.py report voiceofcustomer
```

หลังดึงผลออกมา: `ai/train/DECISION.md` มาจากคำตอบที่ชนะของ B08 (`out/B08.md`) · unit test ของ B03 ย้ายมาไว้ที่ `web/lib/rules.test.mjs` (แก้ import เป็น `./rules.ts`) · ชุดทดสอบ Dispatcher ของ B05 อยู่ที่ `web/tests/dispatcher/`

ผลลัพธ์: `app/` · `agent-team/` (board.md · state.json · ledger.jsonl) · `plan/REPORT.md` · `plan/gantt-actual.png` · `plan/compare.png` · `plan/blocks.b2.json`

## ซ้อมก่อนเช่าเครื่อง (Step 3)

```text
เริ่ม Step 3
```

บริบทที่ให้ AI ใช้: checklist ข้อ "ซ้อมเทรน 1 epoch, eval, loadgen, dashboard กับ mock หรือข้อมูลชุดเล็ก" · หัวข้อ "การวัด Serving" · "รูปแบบล็อก NGINX" · "รูปแบบของไฟล์ผล" ในโจทย์กลาง

ผลและบั๊กที่แก้: `results/answers/S3-rehearsal.md`
