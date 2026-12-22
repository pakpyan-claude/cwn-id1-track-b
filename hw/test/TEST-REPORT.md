# Test Report · VoiceOfCustomer (`hw-1b-m8nn37`)

แผน: [TEST-PLAN.md](TEST-PLAN.md) (แก้ตามผลตรวจไขว้ [PLAN-REVIEW.md](PLAN-REVIEW.md)) · ชุดทดสอบ: [`e2e/`](e2e/) (`python test/e2e/suite.py`) · ผลดิบ: [`e2e/results.json`](e2e/results.json)

| รายการ | ค่า |
|---|---|
| รอบที่บันทึก | 2026-12-22T08:46:57Z → 2026-12-22T08:53:08Z (UTC) |
| เว็บ | `AI_MODE=mock` · `BUG_MODE=0` · `MOCK_DELAY_MS=200` · commit `807684b` (เห็นใน `build-stamp` ของหน้าเว็บ) |
| เบราว์เซอร์ | Chromium headless (Python Playwright) · viewport 1280×720 |
| ผล | **ผ่าน 108 / 108** · ไม่ผ่าน 0 · สคริปต์ล้ม 0 |
| GIF | 108 / 108 ไฟล์ใน `evidence/gif/TC-*.gif` · ใหญ่สุด 2.47 MB · รวมทุก GIF ใน `evidence/gif/` + `test/evidence/bughunt/gif/` 87.0 MB (เพดาน 90 MB) · วิดีโอยาวสุด 208.0 วินาที · 10 fps · กว้าง 960 px |

## Exit Criteria

| เกณฑ์ | ผล | ผ่าน |
|---|---|---|
| รันครบ 100% และมี GIF ทุกข้อ | 108 / 108 รัน · GIF 108 / 108 | ✅ |
| ผ่าน ≥ 95% · ผ่าน 100% ของขั้นต่ำ 17 ข้อและของกติกา G/R | 100.0% · ขั้นต่ำ ครบ · กติกา 88 / 88 | ✅ |
| ข้อไม่ผ่านจัดสาเหตุครบ · เว็บผิดรุนแรงสูงค้าง 0 | ไม่ผ่านในรอบนี้ 0 ข้อ · ปัญหาที่พบระหว่างสร้างชุดทดสอบจัดสาเหตุครบและแก้แล้ว (ข้อด้านล่าง) | ✅ |
| TC-G1-2 สถานะสุดท้ายครบ 30 รายการ ≤ 60 วินาที | 30 final in 2.6s | ✅ |

## ผลราย Test Case

| รหัส | สิ่งที่ทดสอบ | ผล | เวลา (s) | สิ่งที่เห็น | GIF |
|---|---|---|---|---|---|
| TC-R1-1 | `[[neg:79]] ส่งช้า` → WARN | ✅ ผ่าน | 5.3 | [[neg:79]] ส่งช้า -> WARN (neg 79 · attempts 1) | [GIF](../evidence/gif/TC-R1-1.gif) |
| TC-R1-2 | `[[neg:80]] ส่งช้า` → ALERT | ✅ ผ่าน | 3.8 | [[neg:80]] ส่งช้า -> ALERT (neg 80 · attempts 1) | [GIF](../evidence/gif/TC-R1-2.gif) |
| TC-R1-3 | `[[neg:81]] ส่งช้า` → ALERT | ✅ ผ่าน | 3.9 | [[neg:81]] ส่งช้า -> ALERT (neg 81 · attempts 1) | [GIF](../evidence/gif/TC-R1-3.gif) |
| TC-R2-1 | `[[q:10]] มีสีดำไหม` → WARN | ✅ ผ่าน | 3.8 | [[q:10]] มีสีดำไหม -> WARN (q 10 · attempts 1) | [GIF](../evidence/gif/TC-R2-1.gif) |
| TC-R2-2 | `[[q:99]] มีสีดำไหม` → WARN | ✅ ผ่าน | 3.8 | [[q:99]] มีสีดำไหม -> WARN (q 99 · attempts 1) | [GIF](../evidence/gif/TC-R2-2.gif) |
| TC-R3-1 | `[[pos:49]] ใช้ได้` → WARN | ✅ ผ่าน | 3.7 | [[pos:49]] ใช้ได้ -> WARN (pos 49 · attempts 1) | [GIF](../evidence/gif/TC-R3-1.gif) |
| TC-R3-2 | `[[pos:50]] ใช้ได้` → OK | ✅ ผ่าน | 3.8 | [[pos:50]] ใช้ได้ -> OK (pos 50 · attempts 1) | [GIF](../evidence/gif/TC-R3-2.gif) |
| TC-R3-3 | `[[pos:51]] ใช้ได้` → OK | ✅ ผ่าน | 3.7 | [[pos:51]] ใช้ได้ -> OK (pos 51 · attempts 1) | [GIF](../evidence/gif/TC-R3-3.gif) |
| TC-R3-4 | `[[neu:49]] ใช้ได้` → WARN | ✅ ผ่าน | 3.7 | [[neu:49]] ใช้ได้ -> WARN (neu 49 · attempts 1) | [GIF](../evidence/gif/TC-R3-4.gif) |
| TC-R3-5 | `[[neu:50]] ใช้ได้` → OK | ✅ ผ่าน | 3.7 | [[neu:50]] ใช้ได้ -> OK (neu 50 · attempts 1) | [GIF](../evidence/gif/TC-R3-5.gif) |
| TC-R3-6 | `[[neu:51]] ใช้ได้` → OK | ✅ ผ่าน | 3.8 | [[neu:51]] ใช้ได้ -> OK (neu 51 · attempts 1) | [GIF](../evidence/gif/TC-R3-6.gif) |
| TC-R4-1 | `ดี` → INVALID | ✅ ผ่าน | 3.7 | ดี -> INVALID (neu 90 · attempts 1) | [GIF](../evidence/gif/TC-R4-1.gif) |
| TC-R4-2 | `ดีๆ` → OK | ✅ ผ่าน | 3.7 | ดีๆ -> OK (neu 90 · attempts 1) | [GIF](../evidence/gif/TC-R4-2.gif) |
| TC-R4-3 | `ดีนะ` → OK | ✅ ผ่าน | 3.7 | ดีนะ -> OK (neu 90 · attempts 1) | [GIF](../evidence/gif/TC-R4-3.gif) |
| TC-R4-4 | `[[xx:90]] ส่งช้า` → INVALID | ✅ ผ่าน | 3.8 | [[xx:90]] ส่งช้า -> INVALID (xx 90 · attempts 1) | [GIF](../evidence/gif/TC-R4-4.gif) |
| TC-R4-5 | `[[NEG:85]] ส่งช้า` → ALERT | ✅ ผ่าน | 4.1 | [[NEG:85]] ส่งช้า -> ALERT (neg 85 · attempts 1) | [GIF](../evidence/gif/TC-R4-5.gif) |
| TC-PRI-1 | `[[neg:95]] แย` → INVALID | ✅ ผ่าน | 3.9 | [[neg:95]] แย -> INVALID (neg 95 · attempts 1) | [GIF](../evidence/gif/TC-PRI-1.gif) |
| TC-PRI-2 | `[[q:30]] ไง` → INVALID | ✅ ผ่าน | 4.1 | [[q:30]] ไง -> INVALID (q 30 · attempts 1) | [GIF](../evidence/gif/TC-PRI-2.gif) |
| TC-PRI-3 | `[[neg:45]] ส่งช้า` → WARN | ✅ ผ่าน | 3.1 | [[neg:45]] ส่งช้า -> WARN (neg 45 · attempts 1) | [GIF](../evidence/gif/TC-PRI-3.gif) |
| TC-MOCK-1 | `สินค้าถึงแล้ว` → OK | ✅ ผ่าน | 3.8 | สินค้าถึงแล้ว -> OK (neu 90 · attempts 1) | [GIF](../evidence/gif/TC-MOCK-1.gif) |
| TC-MOCK-2 | `[[pos:100]] ดีมาก` → OK | ✅ ผ่าน | 3.8 | [[pos:100]] ดีมาก -> OK (pos 100 · attempts 1) | [GIF](../evidence/gif/TC-MOCK-2.gif) |
| TC-MOCK-3 | `[[neg:0]] แย่มาก` → WARN | ✅ ผ่าน | 3.8 | [[neg:0]] แย่มาก -> WARN (neg 0 · attempts 1) | [GIF](../evidence/gif/TC-MOCK-3.gif) |
| TC-G1-1 | 29 บรรทัด → รับ 29 แถว | ✅ ผ่าน | 2.0 | — | [GIF](../evidence/gif/TC-G1-1.gif) |
| TC-G1-2 | 30 บรรทัด → รับ · สถานะสุดท้ายครบใน 60 วินาที | ✅ ผ่าน | 3.4 | 30 final in 2.6s | [GIF](../evidence/gif/TC-G1-2.gif) |
| TC-G1-3 | 31 บรรทัด → ปฏิเสธทั้งชุด | ✅ ผ่าน | 3.7 | error: ชุดละไม่เกิน 30 ข้อความ กรุณาแบ่งส่ง (ได้รับ 31 ข้อความ) | [GIF](../evidence/gif/TC-G1-3.gif) |
| TC-G1-4 | ช่องว่างเปล่า → ปฏิเสธ | ✅ ผ่าน | 3.5 | error: กรุณาวางข้อความอย่างน้อย 1 บรรทัด | [GIF](../evidence/gif/TC-G1-4.gif) |
| TC-G1-5 | 1 บรรทัด → รับ | ✅ ผ่าน | 2.1 | — | [GIF](../evidence/gif/TC-G1-5.gif) |
| TC-G1-6 | 30 บรรทัด + ขึ้นบรรทัดใหม่ท้ายสุด 1 ครั้ง → รับ 30 แถว | ✅ ผ่าน | 2.0 | — | [GIF](../evidence/gif/TC-G1-6.gif) |
| TC-G1-7 | 2 บรรทัด → รับ 2 แถว (R-02) | ✅ ผ่าน | 1.9 | — | [GIF](../evidence/gif/TC-G1-7.gif) |
| TC-G1-8 | 3 บรรทัดแบบ CRLF → รับ 3 แถว · ไม่มี \r ในข้อความ (R-07) | ✅ ผ่าน | 2.3 | stored ['ส่งช้า', 'ใช้ได้', 'มีสีดำไหม'] | [GIF](../evidence/gif/TC-G1-8.gif) |
| TC-G2-1 | 499 ตัวอักษร → รับ | ✅ ผ่าน | 1.9 | — | [GIF](../evidence/gif/TC-G2-1.gif) |
| TC-G2-2 | 500 ตัวอักษร → รับ | ✅ ผ่าน | 1.9 | — | [GIF](../evidence/gif/TC-G2-2.gif) |
| TC-G2-3 | 501 ตัวอักษร + ข้อความปกติ → ปฏิเสธทั้งชุด | ✅ ผ่าน | 3.5 | error: บรรทัดที่ 1 ยาวเกิน 500 ตัวอักษร ชุดนี้ยังไม่ถูกบันทึก · บรรทัดที่ 1 | [GIF](../evidence/gif/TC-G2-3.gif) |
| TC-G2-4 | ส่วนนำ + 500 ตัวอักษร → รับ | ✅ ผ่าน | 3.3 | — | [GIF](../evidence/gif/TC-G2-4.gif) |
| TC-G2-5 | บรรทัดว่างตรงกลาง → ปฏิเสธทั้งชุด | ✅ ผ่าน | 3.6 | error: บรรทัดที่ 2 ว่าง (ไม่รับบรรทัดว่าง) ชุดนี้ยังไม่ถูกบันทึก · บรรทัดที่ 2 | [GIF](../evidence/gif/TC-G2-5.gif) |
| TC-G2-6 | บรรทัดที่มีแต่ช่องว่าง → ปฏิเสธทั้งชุด | ✅ ผ่าน | 3.6 | error: บรรทัดที่ 2 ว่าง (ไม่รับบรรทัดว่าง) ชุดนี้ยังไม่ถูกบันทึก · บรรทัดที่ 2 | [GIF](../evidence/gif/TC-G2-6.gif) |
| TC-G2-7 | สระและวรรณยุกต์นับตัวละ 1: 501 → ปฏิเสธ · 500 → รับ | ✅ ผ่าน | 4.6 | error: บรรทัดที่ 1 ยาวเกิน 500 ตัวอักษร ชุดนี้ยังไม่ถูกบันทึก · บรรทัดที่ 1 | [GIF](../evidence/gif/TC-G2-7.gif) |
| TC-G2-8 | 1 ตัวอักษร → รับเข้าคิว แล้วได้ INVALID | ✅ ผ่าน | 4.5 | — | [GIF](../evidence/gif/TC-G2-8.gif) |
| TC-G2-10 | 2 ตัวอักษร → รับเข้าคิว แล้วได้ INVALID (R-03) | ✅ ผ่าน | 4.4 | — | [GIF](../evidence/gif/TC-G2-10.gif) |
| TC-G2-9 | อักขระ NUL → HTTP 400 ไม่ใช่ 500 · ไม่มีแถว (F2) | ✅ ผ่าน | 3.4 | — | [GIF](../evidence/gif/TC-G2-9.gif) |
| TC-G3-1 | ด่วน 4 บรรทัด → รับ · data-urgent=true | ✅ ผ่าน | 3.3 | — | [GIF](../evidence/gif/TC-G3-1.gif) |
| TC-G3-2 | ด่วน 5 บรรทัด → รับ · data-urgent=true | ✅ ผ่าน | 3.3 | — | [GIF](../evidence/gif/TC-G3-2.gif) |
| TC-G3-3 | ด่วน 6 บรรทัด → ปฏิเสธทั้งชุด | ✅ ผ่าน | 3.6 | error: ชุดด่วนมีได้ไม่เกิน 5 ข้อความ (ได้รับ 6 ข้อความ) | [GIF](../evidence/gif/TC-G3-3.gif) |
| TC-G4-1 | ส่งปกติ 10 · ด่วน 5 · ด่วน 5 (รวม 20) → seq: ด่วน 1–4 · ปกติ 5 · ด่วน 6–9 · ปกติ 10 · ด่วน 11–12 · ปกติ 13–20 | ✅ ผ่าน | 4.6 | seq order UUUUNUUUUNUUNNNNNNNN (expected UUUUNUUUUNUUNNNNNNNN) | [GIF](../evidence/gif/TC-G4-1.gif) |
| TC-G4-2 | ส่งด่วน 5 · ด่วน 5 ไม่มีปกติ → ด่วน seq 1–10 ติดกัน | ✅ ผ่าน | 4.6 | seq order UUUUUUUUUU (expected UUUUUUUUUU) | [GIF](../evidence/gif/TC-G4-2.gif) |
| TC-G4-3 | ส่งปกติ 3 · ด่วน 3 → seq: ด่วน 1–3 · ปกติ 4–6 | ✅ ผ่าน | 4.5 | seq order UUUNNN (expected UUUNNN) | [GIF](../evidence/gif/TC-G4-3.gif) |
| TC-G4-4 | ส่งปกติ 2 · ด่วน 5 · ด่วน 5 → seq: ด่วน 1–4 · ปกติ 5 · ด่วน 6–9 · ปกติ 10 · ด่วน 11–12 | ✅ ผ่าน | 4.4 | seq order UUUUNUUUUNUU (expected UUUUNUUUUNUU) | [GIF](../evidence/gif/TC-G4-4.gif) |
| TC-G5-1 | fail2 → ALERT · attempts 3 (อยู่ชุดเดียวกับ poison) | ✅ ผ่าน | 4.5 | [[neg:85]] fail2 ส่งช้ามาก=ALERT/3 · [[pos:90]] poison ดีมาก=ERROR/3 · [[q:70]] มีสีดำไหม=WARN/1 · สินค้าถึงแล้ว=OK/1 | [GIF](../evidence/gif/TC-G5-1.gif) |
| TC-G5-2 | poison → ERROR · attempts 3 · mock ถูกเรียก 3 ครั้งพอดี | ✅ ผ่าน | 6.0 | [[neg:85]] fail2 ส่งช้ามาก=ALERT/3 · [[pos:90]] poison ดีมาก=ERROR/3 · [[q:70]] มีสีดำไหม=WARN/1 · สินค้าถึงแล้ว=OK/1 · HTTP 500 lines in nginx_access.log: 5 (poison 3 + fail2 2) | [GIF](../evidence/gif/TC-G5-2.gif) |
| TC-G5-3 | รายการอื่นในชุดเดียวกัน → WARN · OK · attempts 1 | ✅ ผ่าน | 5.7 | [[neg:85]] fail2 ส่งช้ามาก=ALERT/3 · [[pos:90]] poison ดีมาก=ERROR/3 · [[q:70]] มีสีดำไหม=WARN/1 · สินค้าถึงแล้ว=OK/1 | [GIF](../evidence/gif/TC-G5-3.gif) |
| TC-G5-4 | ส่ง poison ซ้ำ → รายการใหม่ ERROR · รายการเดิมไม่เปลี่ยน | ✅ ผ่าน | 8.0 | old ERROR/3 · new ERROR/3 | [GIF](../evidence/gif/TC-G5-4.gif) |
| TC-G5-5 | ตอบใน 59 วินาที → สำเร็จครั้งแรก | ✅ ผ่าน | 79.8 | mock delay 59s → OK attempts 1 after 62s | [GIF](../evidence/gif/TC-G5-5.gif) |
| TC-G5-6 | ตอบใน 61 วินาที → timeout ทุกครั้ง → ERROR · attempts 3 | ✅ ผ่าน | 206.8 | mock delay 61s → ERROR attempts 3 after 187s | [GIF](../evidence/gif/TC-G5-6.gif) |
| TC-G5-7 | ตอบใน 60 วินาที → สำเร็จครั้งแรก (R-04) | ✅ ผ่าน | 79.3 | mock delay 60s → OK attempts 1 after 62s | [GIF](../evidence/gif/TC-G5-7.gif) |
| TC-G5-8 | คำตอบ HTTP 200 ที่ไม่ใช่ JSON → ลอง 3 ครั้ง → ERROR (R-10) | ✅ ผ่าน | 4.9 | ERROR/3 · attempt 3: แปลงคำตอบไม่ได้: คำตอบไม่ใช่ JSON · plain OK/1 | [GIF](../evidence/gif/TC-G5-8.gif) |
| TC-G6-1 | P = 199 → รับทุกชุด · telemetry-pending 199 | ✅ ผ่าน | 3.5 | pending 199 | [GIF](../evidence/gif/TC-G6-1.gif) |
| TC-G6-2 | P + n = 200 → รับ · pending 200 | ✅ ผ่าน | 4.0 | success HTTP 201 · pending 200 | [GIF](../evidence/gif/TC-G6-2.gif) |
| TC-G6-3 | P + n = 201 → 429 · Retry-After 60 · ไม่มีแถวใหม่ | ✅ ผ่าน | 2.1 | error HTTP 429 Retry-After 60 rows 200: ระบบเต็ม ส่งใหม่ในอีก 1 นาที | [GIF](../evidence/gif/TC-G6-3.gif) |
| TC-G6-4 | ที่ P = 200 ส่งด่วน 5 → รับ | ✅ ผ่าน | 1.5 | success HTTP 201 | [GIF](../evidence/gif/TC-G6-4.gif) |
| TC-G6-5 | P + n = 209 → 429 · Retry-After 120 | ✅ ผ่าน | 3.5 | — | [GIF](../evidence/gif/TC-G6-5.gif) |
| TC-G6-6 | P + n = 208 → 429 · Retry-After 60 | ✅ ผ่าน | 3.5 | — | [GIF](../evidence/gif/TC-G6-6.gif) |
| TC-G8-1 | เหตุผล 9 ตัวอักษร → ปฏิเสธ | ✅ ผ่าน | 9.4 | reason 9 code points · accepted False เหตุผลต้องยาวอย่างน้อย 10 ตัวอักษร · status OK original OK | [GIF](../evidence/gif/TC-G8-1.gif) |
| TC-G8-2 | เหตุผล 10 ตัวอักษร → รับ · เก็บสถานะเดิม ผู้แก้ และเวลา | ✅ ผ่าน | 10.4 | reason 10 code points · accepted True  · status WARN original OK · history {"id": "22", "old_status": "OK", "new_status": "WARN", "reason": "ลูกค้าประช", "reviewer": "reviewer1", "created_at": "2026-12-22T08:47:06.953Z"} | [GIF](../evidence/gif/TC-G8-2.gif) |
| TC-G8-3 | เหตุผล 11 ตัวอักษร → รับ | ✅ ผ่าน | 7.6 | reason 11 code points · accepted True  · status WARN original OK | [GIF](../evidence/gif/TC-G8-3.gif) |
| TC-G8-4 | เหตุผล 8 ตัวอักษร + ช่องว่างหัวท้าย → ปฏิเสธ | ✅ ผ่าน | 7.5 | reason 8 code points · accepted False เหตุผลต้องยาวอย่างน้อย 10 ตัวอักษร · status OK original OK | [GIF](../evidence/gif/TC-G8-4.gif) |
| TC-G8-5 | staff1 → ไม่มีปุ่มแก้ผล · API 403 | ✅ ผ่าน | 5.8 | — | [GIF](../evidence/gif/TC-G8-5.gif) |
| TC-G8-6 | admin1 → API แก้ผล 403 | ✅ ผ่าน | 5.9 | — | [GIF](../evidence/gif/TC-G8-6.gif) |
| TC-G8-7 | กล่องแก้ผลแสดงผลเดิม ALERT · neg · 85 | ✅ ผ่าน | 4.5 | dialog ['ALERT', 'neg', '85'] | [GIF](../evidence/gif/TC-G8-7.gif) |
| TC-G8-8 | แก้ซ้ำ 2 ครั้ง → สถานะเดิมยังเป็นผลแรกของระบบ | ✅ ผ่าน | 9.4 | status WARN original OK | [GIF](../evidence/gif/TC-G8-8.gif) |
| TC-G9-1 | OK 3 · WARN 2 → 60.0 · none | ✅ ผ่าน | 4.3 | U1 ok_rate 60.0 · alert none · total 5 · [3, 2, 0, 0, 0] | [GIF](../evidence/gif/TC-G9-1.gif) |
| TC-G9-2 | OK 82 · WARN 55 → 59.9 · red | ✅ ผ่าน | 7.6 | U1 ok_rate 59.9 · alert red · total 137 · [82, 55, 0, 0, 0] | [GIF](../evidence/gif/TC-G9-2.gif) |
| TC-G9-3 | OK 83 · WARN 55 → 60.1 · none | ✅ ผ่าน | 7.8 | U1 ok_rate 60.1 · alert none · total 138 · [83, 55, 0, 0, 0] | [GIF](../evidence/gif/TC-G9-3.gif) |
| TC-G9-4 | OK 1 · WARN 15 → 6.3 · red | ✅ ผ่าน | 4.1 | U1 ok_rate 6.3 · alert red · total 16 · [1, 15, 0, 0, 0] | [GIF](../evidence/gif/TC-G9-4.gif) |
| TC-G9-5 | INVALID 2 · ERROR 1 → NA · none | ✅ ผ่าน | 5.0 | U1 ok_rate NA · alert none · total 3 · [0, 0, 0, 2, 1] | [GIF](../evidence/gif/TC-G9-5.gif) |
| TC-G9-6 | OK 3 · WARN 1 · ALERT 1 · INVALID 4 · ERROR 1 → 60.0 · none | ✅ ผ่าน | 5.0 | U1 ok_rate 60.0 · alert none · total 10 · [3, 1, 1, 4, 1] | [GIF](../evidence/gif/TC-G9-6.gif) |
| TC-G9-7 | แก้ OK 1 รายการเป็น WARN → 40.0 · แดง | ✅ ผ่าน | 6.1 | after override U1 ok_rate 40.0 · alert red | [GIF](../evidence/gif/TC-G9-7.gif) |
| TC-G9-8 | U2 ไม่ส่ง → total 0 · NA · ไม่แดง | ✅ ผ่าน | 2.7 | U2 {'rate': 'NA', 'alert': 'none', 'total': '0', 'date': '2026-12-22', 'n': [0, 0, 0, 0, 0]} | [GIF](../evidence/gif/TC-G9-8.gif) |
| TC-G9-9 | วันของรายการตามเวลาไทย: 16:59:59Z · 17:00:00Z · 17:00:01Z | ✅ ผ่าน | 3.2 | — | [GIF](../evidence/gif/TC-G9-9.gif) |
| TC-G11-1 | ดาวน์โหลด CSV → หัวคอลัมน์และแถว U1 ตรงกับรายงาน | ✅ ผ่าน | 8.0 | — | [GIF](../evidence/gif/TC-G11-1.gif) |
| TC-REP-1 | เลือกวันอื่น → ไม่มีรายการของวันนี้ · วันที่ผิดรูปแบบ → 400 | ✅ ผ่าน | 5.6 | default 2026-12-22 total 1 · 2026-01-01 total 0 · {'2026-02-30': 400, 'abc': 400} | [GIF](../evidence/gif/TC-REP-1.gif) |
| TC-G12-1 | staff2 ไม่เห็นผลของ U1 ทั้งในหน้าและ API รายการเดี่ยว | ✅ ผ่าน | 5.0 | staff2 rows 0 · GET U1 item HTTP 403 | [GIF](../evidence/gif/TC-G12-1.gif) |
| TC-G12-2 | admin1 เปิด /submit และเรียก API ส่งชุด → ถูกกัน | ✅ ผ่าน | 4.0 | เปิด /submit: HTTP 200 · /login · POST /api/batches: HTTP 403 | [GIF](../evidence/gif/TC-G12-2.gif) |
| TC-G12-3 | admin1 เห็น /telemetry · ไม่มีข้อความลูกค้า | ✅ ผ่าน | 5.9 | upstream rows 1 · text in page False · in API False | [GIF](../evidence/gif/TC-G12-3.gif) |
| TC-G12-4 | staff1 เปิด /telemetry และ /report → ถูกกัน | ✅ ผ่าน | 4.7 | เปิด /telemetry: HTTP 200 · /login · เปิด /report: HTTP 200 · /login · GET /api/telemetry: HTTP 403 · GET /api/report: HTTP 403 · GET /api/report/csv: HTTP 403 | [GIF](../evidence/gif/TC-G12-4.gif) |
| TC-G12-5 | reviewer1 เห็นทั้ง U1 และ U2 · ส่งงานไม่ได้ | ✅ ผ่าน | 3.1 | units ['U1', 'U2'] · POST /api/batches HTTP 403 | [GIF](../evidence/gif/TC-G12-5.gif) |
| TC-G12-6 | ไม่ล็อกอิน เปิด /results → /login · API 401 | ✅ ผ่าน | 1.7 | url http://127.0.0.1:3430/login · API HTTP 401 | [GIF](../evidence/gif/TC-G12-6.gif) |
| TC-G12-7 | admin1 เปิด /results และ /report → ถูกกัน | ✅ ผ่าน | 4.8 | เปิด /results: HTTP 200 · /login · เปิด /report: HTTP 200 · /login · GET /api/results: HTTP 403 · GET /api/report: HTTP 403 | [GIF](../evidence/gif/TC-G12-7.gif) |
| TC-AUTH-1 | ล็อกอิน 4 บัญชี → หน้าแรกตามบทบาท · ออกจากระบบได้ | ✅ ผ่าน | 3.5 | staff1 → /submit (staff1 · ผู้ส่งงาน · U1) · staff2 → /submit (staff2 · ผู้ส่งงาน · U2) · reviewer1 → /results (reviewer1 · ผู้ตรวจทาน) · admin1 → /telemetry (admin1 · ผู้ดูแลระบบ) | [GIF](../evidence/gif/TC-AUTH-1.gif) |
| TC-AUTH-2 | รหัสผ่านผิด → login-error · ไม่มี session | ✅ ผ่าน | 1.5 | url http://127.0.0.1:3430/login · session cookie False · /api/auth/me HTTP 401 | [GIF](../evidence/gif/TC-AUTH-2.gif) |
| TC-UP-1 | 30 บรรทัด → ทั้ง 2 upstream รับงาน | ✅ ผ่าน | 6.8 | upstream rows [{'up': '172.19.0.3:8000', 'state': 'up', 'count': 15}, {'up': '172.19.0.4:8000', 'state': 'up', 'count': 15}] · nginx_access.log {'172.19.0.3:8000': 15, '172.19.0.4:8000': 15} | [GIF](../evidence/gif/TC-UP-1.gif) |
| TC-UP-2 | หยุด mock-ai-1 → 20 รายการไม่ ERROR · upstream-row down 1 แถว | ✅ ผ่าน | 36.3 | ERROR 0 / 30 · upstreams [{'up': '172.19.0.3:8000', 'state': 'up', 'count': 24}, {'up': '172.19.0.4:8000', 'state': 'down', 'count': 10}] | [GIF](../evidence/gif/TC-UP-2.gif) |
| TC-UP-3 | upstream ล่มทั้งคู่แล้วกลับมา → ERROR ครั้งที่ 3 · งานใหม่สำเร็จ · ไม่มีแถวชื่อกลุ่ม (F4) | ✅ ผ่าน | 32.5 | all down: ERROR attempts 3 · after restart {'OK': 6, 'ERROR': 1} · [{'up': '172.19.0.3:8000', 'state': 'up', 'count': 4}, {'up': '172.19.0.4:8000', 'state': 'up', 'count': 4}] | [GIF](../evidence/gif/TC-UP-3.gif) |
| TC-KEY-1 | NGINX ไม่มี Authorization หรือ key ผิด → 401 | ✅ ผ่าน | 3.0 | ไม่มี Authorization: HTTP 401 · key ผิด: HTTP 401 | [GIF](../evidence/gif/TC-KEY-1.gif) |
| TC-STAMP-1 | build-stamp ครบทุกหน้า · รูปบนหน้าโหลดได้ทุกรูป (F11) | ✅ ผ่าน | 7.8 | /login: hw-1b-m8nn37 · AI_MODE=mock · commit 807684b · 2026-12-22T08:51:41Z · /submit: hw-1b-m8nn37 · AI_MODE=mock · commit 807684b · 2026-12-22T08:51:43Z · /results: hw-1b-m8nn37 · AI_MODE=mock · commit 807684b · 2026-1 | [GIF](../evidence/gif/TC-STAMP-1.gif) |
| TC-TEL-1 | พัก Dispatcher มีปกติ 7 + ด่วน 2 → telemetry-pending 7 | ✅ ผ่าน | 3.6 | pending 7 · paused true | [GIF](../evidence/gif/TC-TEL-1.gif) |
| TC-API-1 | POST /api/test/reset และ /api/test/dispatcher ไม่มี key หรือ key ผิด → 403 ทั้ง 4 แบบ · ข้อมูลไม่ถูกลบ · ไม่ถูกพัก | ✅ ผ่าน | 6.1 | reset ไม่มี key: HTTP 403 · reset key ผิด: HTTP 403 · dispatcher ไม่มี key: HTTP 403 · dispatcher key ผิด: HTTP 403 · รายการยังอยู่: 1 แถว · Dispatcher ยังไม่ถูกพัก: paused=False | [GIF](../evidence/gif/TC-API-1.gif) |
| TC-API-2 | reset 20 ครั้งระหว่างประมวลผล → 200 ทุกครั้ง (deadlock) | ✅ ผ่าน | 8.6 | — | [GIF](../evidence/gif/TC-API-2.gif) |
| TC-HEALTH-1 | GET /api/health → 200 {"status":"ok"} | ✅ ผ่าน | 2.8 | — | [GIF](../evidence/gif/TC-HEALTH-1.gif) |
| TC-FILE-1 | หน้า /submit ไม่มีช่องไฟล์ · POST ไฟล์แบบ multipart → 400 ไม่มีแถว (R-06) | ✅ ผ่าน | 3.5 | input[type=file] ใน /submit: 0 · POST ไฟล์ในช่อง file: HTTP 400 · POST ไฟล์ในช่อง text: HTTP 400 · แถวใหม่: 0 | [GIF](../evidence/gif/TC-FILE-1.gif) |
| TC-OUTBOX-1 | พัก Dispatcher → ส่ง 3 → ใน PostgreSQL เป็น QUEUED ลำดับ 1–3 · เริ่มเว็บใหม่แล้วยังครบ · เปิดแล้วเสร็จ (R-08) | ✅ ผ่าน | 7.0 | before restart 1:QUEUED:0,2:QUEUED:0,3:QUEUED:0 · after 1:QUEUED:0,2:QUEUED:0,3:QUEUED:0 · then ['OK', 'OK', 'OK'] | [GIF](../evidence/gif/TC-OUTBOX-1.gif) |
| TC-DISP-1 | Dispatcher 2 ตัวทำงานพร้อมกัน 150 รายการ → ไม่ซ้ำ ไม่ตกหล่น · seq 1–150 (R-09) | ✅ ผ่าน | 14.2 | distinct seq,min,max,max attempts,OK = 150,1,150,1,150 · most items in progress 16 (one dispatcher: 8) · NGINX requests 150 | [GIF](../evidence/gif/TC-DISP-1.gif) |
| TC-RES-1 | ทุกแถวมีข้อมูลครบ · รายการใหม่อยู่บน | ✅ ผ่าน | 4.4 | [('448', '1', 'ALERT', 'neg', '90'), ('448', '2', 'INVALID', 'neu', '90'), ('447', '1', 'OK', 'pos', '90'), ('447', '2', 'WARN', 'q', '90')] | [GIF](../evidence/gif/TC-RES-1.gif) |
| TC-RES-2 | 300 รายการแสดงครบในหน้าเดียว | ✅ ผ่าน | 12.5 | rows on one page 300 | [GIF](../evidence/gif/TC-RES-2.gif) |
| TC-XSS-1 | ข้อความที่เป็น HTML → แสดงเป็นข้อความ ไม่รัน | ✅ ผ่าน | 4.7 | dialogs [] · tags in table 0 · ['<script>alert(1)</script>', '<img src=x onerror=alert(2)>'] | [GIF](../evidence/gif/TC-XSS-1.gif) |
| TC-DUP-1 | กดส่ง 3 ครั้งติดกัน → ได้ 1 ชุด (F1) | ✅ ผ่าน | 3.3 | rows 1 | [GIF](../evidence/gif/TC-DUP-1.gif) |
| TC-GIT-1 | ไฟล์โค้ดของเว็บทุกไฟล์อยู่ใน git (F7) | ✅ ผ่าน | 3.0 | ไฟล์โค้ดใน hw/app ที่ถูก ignore: ไม่มี · ไฟล์ที่เว็บต้องใช้แต่ไม่อยู่ใน git: ไม่มี | [GIF](../evidence/gif/TC-GIT-1.gif) |
| TC-SEC-1 | ไม่มี API key / token ใน git ทุก branch ทุก commit (NFR-07) | ✅ ผ่าน | 5.0 | ค้น 4 ค่า ใน 34 commit: evidence-live, main, origin/evidence-live, origin/main · AI_API_KEY: พบ 0 ครั้ง · HF_TOKEN: พบ 0 ครั้ง · ROBOFLOW_API_KEY: พบ 0 ครั้ง · VAST_API_KEY: พบ 0 ครั้ง | [GIF](../evidence/gif/TC-SEC-1.gif) |
| TC-GPU-1 | หลักฐานโหมด GPU: 200 คำขอ · 2 replica พอร์ต 8001/8002 + LoRA · request_id ตรงกับ NGINX · ค่าคำขอตาม FR-06 (R-11) | ✅ ผ่าน | 3.2 | คำขอใน predictions.jsonl: 200 · แบ่งงานต่อ replica (≥ 20%): {'127.0.0.1:8002': 100, '127.0.0.1:8001': 100} · request_id และ upstream ตรงกับ nginx_access.log: 200 / 200 · nginx.conf: least_conn · proxy_buffering off · X-U | [GIF](../evidence/gif/TC-GPU-1.gif) |

## ข้อที่ไม่ผ่านในรอบที่บันทึก

ไม่มี (ผ่านทุกข้อ)

## ปัญหาที่พบระหว่างสร้างและรันชุดทดสอบ (ก่อนรอบที่บันทึก)

| สาเหตุ | อาการ | ต้นเหตุ | การแก้ |
|---|---|---|---|
| เว็บผิด (สูง) | `fail2` ได้ `ERROR` แทนที่จะสำเร็จครั้งที่ 3 (F3) | NGINX โหมดจำลองนับ HTTP 500 เป็นเซิร์ฟเวอร์ล่ม จึงตัด upstream ทั้งคู่ | เอา `http_500` ออกจาก `proxy_next_upstream` |
| เว็บผิด (สูง) | หน้า `/results` ไม่อยู่ใน git (F7) | `hw/app/.gitignore` มี `results/` ที่ตรงกับทุกโฟลเดอร์ย่อย | เปลี่ยนเป็น `/results/` และ commit ไฟล์ · commit e6be52c |
| เว็บผิด (สูง) | TC-AUTH-1 ล้มในรอบลอง: ออกจากระบบแล้วไปหน้าที่เปิดไม่ได้ (F10) | ใน container `req.url` เป็น `http://0.0.0.0:3000` | ส่ง path สัมพัทธ์ |
| เว็บผิด | กดส่ง 3 ครั้งติดกันได้ 3 ชุด (F1) | ปุ่มถูกปิดหลัง React วาดใหม่เท่านั้น | ล็อกด้วย `useRef` |
| เว็บผิด | อักขระ NUL ได้ HTTP 500 (F2) | PostgreSQL เก็บ U+0000 ไม่ได้ | ตอบ 400 |
| เว็บผิด | แถว upstream ชื่อ `mock_ai` (F4) · `commit unknown` (F5) | นับชื่อกลุ่มของ NGINX เป็นเซิร์ฟเวอร์ · ไม่มีค่า commit ใน container | รับเฉพาะ `host:port` · อ่าน HEAD จาก `.git` |
| เว็บผิด | โลโก้โหลดไม่ขึ้น (F11) · พบตอนดู GIF ของรอบเต็มรอบแรก (ผ่าน 108 / 108) จึงแก้แล้วรันบันทึกใหม่ทั้งชุด | `Dockerfile` ไม่ได้คัดลอก `public` | เพิ่ม `COPY public` · TC-STAMP-1 ตรวจรูปทุกหน้า |
| สคริปต์ผิด | TC-GPU-1 ไม่ผ่านในรอบลอง 1 ครั้ง | เทียบ system prompt โดยไม่ต่อข้อความที่โค้ดแบ่งเป็นหลายบรรทัด | ต่อข้อความก่อนเทียบ |

## เปิดระบบจาก clone ใหม่ (NFR-09 · ≤ 600 วินาที)

| ขั้น | ผล |
|---|---|
| `git clone --depth 1` จาก GitHub (commit `c97d6ae`) | 31 วินาที |
| `cp .env.example .env` · `docker compose build --no-cache` · `up -d` จน `/api/health` ตอบ `{"status":"ok"}` | **77 วินาที** ✅ |
| เงื่อนไข | วัด 2026-12-22 บนเครื่องผู้สอบ · ใช้ชื่อ project และพอร์ตแยกเพราะมีระบบเดิมเปิดอยู่ · image ฐาน (`node` · `python` · `postgres` · `nginx`) มีอยู่ในเครื่องแล้ว เครื่องใหม่ต้องดาวน์โหลดเพิ่ม |

## ข้อจำกัด

- การแปลงคำตอบผิดรูปแบบทดสอบผ่านเว็บแบบเดียว (TC-G5-8) แบบอื่นตรวจด้วย unit test
- GIF ของข้อที่ใช้เวลานานถูกเร่งให้ไม่เกิน 20 วินาที (ช่อง `speed` ใน results.json)
- ข้อที่ตรวจผ่าน HTTP หรือไฟล์ แสดงคำขอและผลบนหน้าผลตรวจของชุดทดสอบใน GIF (ช่องวิธี = API ในแผน)
