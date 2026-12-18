# คำตอบของ AI · A0 สรุปขั้นตอนงาน

ค่าประจำตัวที่คำนวณจาก nonce

| | แทร็ก A · ข้อ 10 CoolerCheck | แทร็ก B · ข้อ 2 VoiceOfCustomer |
|---|---|---|
| repository | `cwn-id1-track-a` | `cwn-id1-track-b` |
| nonce | `cy85i013nsye` | `m8nn372aosg5` |
| ป้ายเครื่อง | `hw-1a-cy85i0` | `hw-1b-m8nn37` |
| SEED = `int(sha256(nonce)[:8], 16)` | `2232005753` | `368965357` |

ลำดับงานที่ AI สรุป

| Step | งาน |
|---|---|
| 0 | สร้าง repository Public · README · `submission.json` · เตรียม `.env` และเครื่องมือ |
| 1 | ระยะ A: USER-STORIES · REQUIREMENTS · DESIGN · TEST-DATA · BUGS-SECRET |
| 2 | ระยะ B: `blocks.json` · PLAN · ให้ทีม AI สร้าง `hw/app/` · REPORT · `agent-team/` |
| 3 | ซ้อมทุกสคริปต์กับโหมดจำลองก่อนเช่าเครื่อง |
| 4 | หลักฐานขั้นที่ 1: branch `evidence-live` · fine-grained token · `recorder.py` · storage state |
| 5 | ระยะ M บนเครื่องเช่า: setup · train ≤ 60 นาที (Baseline = checkpoint จบ epoch 3) · eval · COMPARE |
| 6 | ระยะ C: serve · eval ชุดลับ · load c1/c2/c3 · failover · SERVING |
| 7 | ระยะ D: Charter · Test Plan ≥ 30 TC · ตรวจไขว้ต่างค่าย · Playwright + GIF · Bug Hunt |
| 8 | ระยะ E: teardown · ลบเครื่อง · backcheck · billing · cost · DELIVERY · tag และ Release `hw-final` |
| 9 | ส่ง Google Form |
