# Test Plan · VoiceOfCustomer (`hw-1b-m8nn37`)

ผู้เขียน: Claude Code (Opus 5.6) · ผู้ตรวจไขว้: ดู [PLAN-REVIEW.md](PLAN-REVIEW.md) · ตาราง Test Case สร้างจาก [`e2e/cases.py`](e2e/cases.py) ด้วย [`e2e/plan.py`](e2e/plan.py) รายการในแผนกับในโค้ดจึงตรงกันเสมอ

## 1. ขอบเขต

| ทดสอบ | ไม่ทดสอบในแผนนี้ |
|---|---|
| เว็บโหมดจำลอง (`AI_MODE=mock`) ทุกหน้า: `/login` · `/submit` · `/results` · `/report` · `/telemetry` | คุณภาพโมเดลและความจุ GPU (NFR-01 ถึง NFR-05 · NFR-12) วัดในระยะ C ([COMPARE.md](../results/train/COMPARE.md) · [SERVING.md](../results/serving/SERVING.md)) |
| G1–G12 และ R1–R4 ที่ค่าขอบทุกจุดใน [TEST-DATA.md](../docs/TEST-DATA.md) | รูปแบบคำตอบผิดแบบอื่นของ `parseAnswer` (นอกจาก TC-G5-8) ครอบคลุมด้วย unit test `hw/app/web/lib/rules.test.mjs` |
| Outbox · Dispatcher · ลองซ้ำ · NGINX 2 upstream · API key · ความครบของไฟล์ใน git | การเปิดจาก clone ใหม่ใน 600 วินาที (NFR-09) ตรวจแยกใน [TEST-REPORT.md](TEST-REPORT.md) |

## 2. สภาพแวดล้อมและข้อมูล

- `hw/app`: `cp .env.example .env` · `docker compose up -d --build` · `BUG_MODE=0` · `MOCK_DELAY_MS=200` · เว็บ `http://127.0.0.1:3430`
- บัญชี `staff1` (U1) · `staff2` (U2) · `reviewer1` · `admin1` · Python Playwright (Chromium headless)
- ข้อความทดสอบแต่งขึ้นเองทั้งหมด **ไม่ใช้ชุดวัดผลลับ Dataset หรือข้อความลูกค้าจริง**
- ทุก Test Case เริ่มด้วย `POST /api/test/reset` ในหน้าต่างเบราว์เซอร์ใหม่ จึงไม่ขึ้นกับลำดับการรัน · TC-G6-1 ถึง TC-G6-6 สร้าง P ที่ต้องการใหม่ผ่าน API ทุกข้อ (คำว่า "ต่อจาก" ใน TEST-DATA หมายถึงสภาพข้อมูล ไม่ใช่ลำดับการรัน)
- รันขนานได้ด้วย [`e2e/suite.py`](e2e/suite.py) ซึ่งเปิดระบบจำลองแยกฐานข้อมูลและพอร์ตต่อกลุ่ม
- ทุกข้ออัดเป็น `evidence/gif/<รหัส>.gif` (10 fps · กว้าง 960 px · ≤ 20 วินาที · ≤ 3 MB)

## 3. Test Case (108 ข้อ)

ช่องวิธี — UI: ทำและตรวจผ่านหน้าเว็บ (บางข้อสร้างสภาพผ่าน API) · API: ตรวจที่ HTTP หรือไฟล์ แล้วแสดงผลบนหน้าผลตรวจของชุดทดสอบ · ★ = Test Case ขั้นต่ำของโจทย์

### 3.1 R1–R4 · G7 · ข้อความจำลอง

วิธี: `staff1` ส่งชุดละ 1 บรรทัดที่ `/submit` แล้วรอสถานะสุดท้ายบน `/results`

| รหัส | ข้อมูล → ผลที่คาด | อ้างอิง | วิธี |
|---|---|---|---|
| TC-R1-1 ★ | `[[neg:79]] ส่งช้า` → WARN | BR-R1 · FR-08 · FR-17 | UI |
| TC-R1-2 ★ | `[[neg:80]] ส่งช้า` → ALERT | BR-R1 · FR-08 · FR-17 | UI |
| TC-R1-3 ★ | `[[neg:81]] ส่งช้า` → ALERT | BR-R1 · FR-08 · FR-17 | UI |
| TC-R2-1 ★ | `[[q:10]] มีสีดำไหม` → WARN | BR-R2 · FR-08 · FR-17 | UI |
| TC-R2-2 ★ | `[[q:99]] มีสีดำไหม` → WARN | BR-R2 · FR-08 · FR-17 | UI |
| TC-R3-1 ★ | `[[pos:49]] ใช้ได้` → WARN | BR-R3 · FR-08 · FR-17 | UI |
| TC-R3-2 ★ | `[[pos:50]] ใช้ได้` → OK | BR-R3 · FR-08 · FR-17 | UI |
| TC-R3-3 ★ | `[[pos:51]] ใช้ได้` → OK | BR-R3 · FR-08 · FR-17 | UI |
| TC-R3-4 ★ | `[[neu:49]] ใช้ได้` → WARN | BR-R3 · FR-08 · FR-17 | UI |
| TC-R3-5 ★ | `[[neu:50]] ใช้ได้` → OK | BR-R3 · FR-08 · FR-17 | UI |
| TC-R3-6 ★ | `[[neu:51]] ใช้ได้` → OK | BR-R3 · FR-08 · FR-17 | UI |
| TC-R4-1 ★ | `ดี` → INVALID | BR-R4 · FR-08 · FR-17 | UI |
| TC-R4-2 ★ | `ดีๆ` → OK | BR-R4 · FR-08 · FR-17 | UI |
| TC-R4-3 ★ | `ดีนะ` → OK | BR-R4 · FR-08 · FR-17 | UI |
| TC-R4-4 ★ | `[[xx:90]] ส่งช้า` → INVALID | BR-R4 · FR-08 · FR-17 | UI |
| TC-R4-5 | `[[NEG:85]] ส่งช้า` → ALERT | BR-R1 · BR-R4 · FR-08 · FR-17 | UI |
| TC-PRI-1 ★ | `[[neg:95]] แย` → INVALID | BR-G7 · FR-08 | UI |
| TC-PRI-2 | `[[q:30]] ไง` → INVALID | BR-G7 · FR-08 | UI |
| TC-PRI-3 | `[[neg:45]] ส่งช้า` → WARN | BR-G7 · BR-R1 · FR-08 | UI |
| TC-MOCK-1 ★ | `สินค้าถึงแล้ว` → OK | FR-15 | UI |
| TC-MOCK-2 | `[[pos:100]] ดีมาก` → OK | BR-R3 · FR-15 | UI |
| TC-MOCK-3 | `[[neg:0]] แย่มาก` → WARN | BR-R1 · FR-15 | UI |

### 3.2 G1 · G2 · G3 การรับชุด

วิธี: `staff1` วางข้อความที่ `/submit` · ข้อที่รับตรวจจำนวนแถวและ `data-item` 1…n · ข้อที่ปฏิเสธตรวจ `submit-error` และตรวจว่าไม่มีแถวใหม่

| รหัส | ข้อมูล → ผลที่คาด | อ้างอิง | วิธี |
|---|---|---|---|
| TC-G1-1 | 29 บรรทัด → รับ 29 แถว | BR-G1 · FR-02 · FR-04 | UI |
| TC-G1-2 | 30 บรรทัด → รับ · สถานะสุดท้ายครบใน 60 วินาที | BR-G1 · FR-02 · NFR-10 | UI |
| TC-G1-3 | 31 บรรทัด → ปฏิเสธทั้งชุด | BR-G1 · FR-02 | UI |
| TC-G1-4 | ช่องว่างเปล่า → ปฏิเสธ | BR-G1 · FR-02 | UI |
| TC-G1-5 | 1 บรรทัด → รับ | BR-G1 · FR-02 | UI |
| TC-G1-6 | 30 บรรทัด + ขึ้นบรรทัดใหม่ท้ายสุด 1 ครั้ง → รับ 30 แถว | BR-G1 · FR-02 · FR-03 | UI |
| TC-G1-7 | 2 บรรทัด → รับ 2 แถว (R-02) | BR-G1 · FR-02 | UI |
| TC-G1-8 | 3 บรรทัดแบบ CRLF → รับ 3 แถว · ไม่มี \r ในข้อความ (R-07) | BR-G1 · FR-02 · FR-03 | API |
| TC-G2-1 | 499 ตัวอักษร → รับ | BR-G2 · FR-03 | UI |
| TC-G2-2 | 500 ตัวอักษร → รับ | BR-G2 · FR-03 | UI |
| TC-G2-3 | 501 ตัวอักษร + ข้อความปกติ → ปฏิเสธทั้งชุด | BR-G2 · FR-03 | UI |
| TC-G2-4 | ส่วนนำ + 500 ตัวอักษร → รับ | BR-G2 · FR-03 | UI |
| TC-G2-5 | บรรทัดว่างตรงกลาง → ปฏิเสธทั้งชุด | BR-G2 · FR-03 | UI |
| TC-G2-6 | บรรทัดที่มีแต่ช่องว่าง → ปฏิเสธทั้งชุด | BR-G2 · FR-03 | UI |
| TC-G2-7 | สระและวรรณยุกต์นับตัวละ 1: 501 → ปฏิเสธ · 500 → รับ | BR-G2 · FR-03 | UI |
| TC-G2-8 | 1 ตัวอักษร → รับเข้าคิว แล้วได้ INVALID | BR-G2 · BR-R4 · FR-03 | UI |
| TC-G2-10 | 2 ตัวอักษร → รับเข้าคิว แล้วได้ INVALID (R-03) | BR-G2 · FR-03 | UI |
| TC-G2-9 | อักขระ NUL → HTTP 400 ไม่ใช่ 500 · ไม่มีแถว (F2) | BR-G2 · FR-03 | API |
| TC-G3-1 | ด่วน 4 บรรทัด → รับ · data-urgent=true | BR-G3 · FR-02 · FR-17 | UI |
| TC-G3-2 | ด่วน 5 บรรทัด → รับ · data-urgent=true | BR-G3 · FR-02 · FR-17 | UI |
| TC-G3-3 | ด่วน 6 บรรทัด → ปฏิเสธทั้งชุด | BR-G3 · FR-02 · FR-17 | UI |

### 3.3 G4 ลำดับ 4 : 1

วิธี: พัก Dispatcher → ส่งตามลำดับ → เปิด → ตรวจ `data-seq` 1…n ลำดับด่วน/ปกติ และการเรียงตามเวลารับในกลุ่มเดียวกัน

| รหัส | ข้อมูล → ผลที่คาด | อ้างอิง | วิธี |
|---|---|---|---|
| TC-G4-1 | ส่งปกติ 10 · ด่วน 5 · ด่วน 5 (รวม 20) → seq: ด่วน 1–4 · ปกติ 5 · ด่วน 6–9 · ปกติ 10 · ด่วน 11–12 · ปกติ 13–20 | BR-G4 · FR-05 · FR-17 | UI |
| TC-G4-2 | ส่งด่วน 5 · ด่วน 5 ไม่มีปกติ → ด่วน seq 1–10 ติดกัน | BR-G4 · FR-05 · FR-17 | UI |
| TC-G4-3 | ส่งปกติ 3 · ด่วน 3 → seq: ด่วน 1–3 · ปกติ 4–6 | BR-G4 · FR-05 · FR-17 | UI |
| TC-G4-4 | ส่งปกติ 2 · ด่วน 5 · ด่วน 5 → seq: ด่วน 1–4 · ปกติ 5 · ด่วน 6–9 · ปกติ 10 · ด่วน 11–12 | BR-G4 · FR-05 · FR-17 | UI |

### 3.4 G5 ลองซ้ำ

วิธี: ส่งชุดเดียวที่มี `fail2` · `poison` · คำถาม · ข้อความปกติ · ข้อเรื่องเวลาเปลี่ยน `MOCK_DELAY_MS`

| รหัส | ข้อมูล → ผลที่คาด | อ้างอิง | วิธี |
|---|---|---|---|
| TC-G5-1 | fail2 → ALERT · attempts 3 (อยู่ชุดเดียวกับ poison) | BR-G5 · FR-07 · FR-15 · FR-17 | UI |
| TC-G5-2 | poison → ERROR · attempts 3 · mock ถูกเรียก 3 ครั้งพอดี | BR-G5 · FR-07 · FR-15 · FR-17 | UI |
| TC-G5-3 | รายการอื่นในชุดเดียวกัน → WARN · OK · attempts 1 | BR-G5 · FR-07 | UI |
| TC-G5-4 | ส่ง poison ซ้ำ → รายการใหม่ ERROR · รายการเดิมไม่เปลี่ยน | BR-G5 · FR-07 | UI |
| TC-G5-5 | ตอบใน 59 วินาที → สำเร็จครั้งแรก | BR-G5 · FR-07 | UI |
| TC-G5-6 | ตอบใน 61 วินาที → timeout ทุกครั้ง → ERROR · attempts 3 | BR-G5 · FR-07 | UI |
| TC-G5-7 | ตอบใน 60 วินาที → สำเร็จครั้งแรก (R-04) | BR-G5 · FR-07 | UI |
| TC-G5-8 | คำตอบ HTTP 200 ที่ไม่ใช่ JSON → ลอง 3 ครั้ง → ERROR (R-10) | BR-G5 · FR-07 | UI |

### 3.5 G6 เพดาน 429

วิธี: พัก Dispatcher → สร้าง P ผ่าน API → ส่งชุดสุดท้าย → ตรวจ HTTP · `Retry-After` · จำนวนแถว · `telemetry-pending`

| รหัส | ข้อมูล → ผลที่คาด | อ้างอิง | วิธี |
|---|---|---|---|
| TC-G6-1 | P = 199 → รับทุกชุด · telemetry-pending 199 | BR-G6 · FR-17 | UI |
| TC-G6-2 | P + n = 200 → รับ · pending 200 | BR-G6 · FR-17 | UI |
| TC-G6-3 | P + n = 201 → 429 · Retry-After 60 · ไม่มีแถวใหม่ | BR-G6 · FR-17 | UI |
| TC-G6-4 | ที่ P = 200 ส่งด่วน 5 → รับ | BR-G6 · FR-17 | UI |
| TC-G6-5 | P + n = 209 → 429 · Retry-After 120 | BR-G6 · FR-17 | API |
| TC-G6-6 | P + n = 208 → 429 · Retry-After 60 | BR-G6 · FR-17 | API |

### 3.6 G8 การแก้ผล

วิธี: `staff1` ส่ง 1 ข้อความ → แก้ผ่านกล่องแก้ผลหรือเรียก API ตรง

| รหัส | ข้อมูล → ผลที่คาด | อ้างอิง | วิธี |
|---|---|---|---|
| TC-G8-1 | เหตุผล 9 ตัวอักษร → ปฏิเสธ | BR-G8 · FR-10 | UI |
| TC-G8-2 | เหตุผล 10 ตัวอักษร → รับ · เก็บสถานะเดิม ผู้แก้ และเวลา | BR-G8 · FR-10 | UI |
| TC-G8-3 | เหตุผล 11 ตัวอักษร → รับ | BR-G8 · FR-10 | UI |
| TC-G8-4 | เหตุผล 8 ตัวอักษร + ช่องว่างหัวท้าย → ปฏิเสธ | BR-G8 · FR-10 | UI |
| TC-G8-5 | staff1 → ไม่มีปุ่มแก้ผล · API 403 | BR-G8 · BR-G12 · FR-10 | API |
| TC-G8-6 | admin1 → API แก้ผล 403 | BR-G8 · BR-G12 · FR-10 | API |
| TC-G8-7 | กล่องแก้ผลแสดงผลเดิม ALERT · neg · 85 | BR-G8 · FR-10 | UI |
| TC-G8-8 | แก้ซ้ำ 2 ครั้ง → สถานะเดิมยังเป็นผลแรกของระบบ | BR-G8 · FR-10 | UI |

### 3.7 G9 · G10 · G11 รายงาน

วิธี: `staff1` ส่งข้อความให้ได้สถานะตามจำนวน → `reviewer1` เปิด `/report`

| รหัส | ข้อมูล → ผลที่คาด | อ้างอิง | วิธี |
|---|---|---|---|
| TC-G9-1 | OK 3 · WARN 2 → 60.0 · none | BR-G9 · BR-G10 · FR-11 | UI |
| TC-G9-2 | OK 82 · WARN 55 → 59.9 · red | BR-G9 · BR-G10 · FR-11 | UI |
| TC-G9-3 | OK 83 · WARN 55 → 60.1 · none | BR-G9 · BR-G10 · FR-11 | UI |
| TC-G9-4 | OK 1 · WARN 15 → 6.3 · red | BR-G9 · FR-11 | UI |
| TC-G9-5 | INVALID 2 · ERROR 1 → NA · none | BR-G9 · FR-11 | UI |
| TC-G9-6 | OK 3 · WARN 1 · ALERT 1 · INVALID 4 · ERROR 1 → 60.0 · none | BR-G9 · FR-11 | UI |
| TC-G9-7 | แก้ OK 1 รายการเป็น WARN → 40.0 · แดง | BR-G9 · FR-11 | UI |
| TC-G9-8 | U2 ไม่ส่ง → total 0 · NA · ไม่แดง | BR-G9 · BR-G10 · FR-11 | UI |
| TC-G9-9 | วันของรายการตามเวลาไทย: 16:59:59Z · 17:00:00Z · 17:00:01Z | BR-G9 · FR-11 | API |
| TC-G11-1 | ดาวน์โหลด CSV → หัวคอลัมน์และแถว U1 ตรงกับรายงาน | BR-G11 · FR-12 | UI |
| TC-REP-1 | เลือกวันอื่น → ไม่มีรายการของวันนี้ · วันที่ผิดรูปแบบ → 400 | FR-11 | UI |

### 3.8 G12 สิทธิ์ · การเข้าสู่ระบบ

วิธี: เปิด URL ตรงและเรียก API ด้วยบัญชีที่ไม่มีสิทธิ์

| รหัส | ข้อมูล → ผลที่คาด | อ้างอิง | วิธี |
|---|---|---|---|
| TC-G12-1 | staff2 ไม่เห็นผลของ U1 ทั้งในหน้าและ API รายการเดี่ยว | BR-G12 · NFR-06 | UI |
| TC-G12-2 | admin1 เปิด /submit และเรียก API ส่งชุด → ถูกกัน | BR-G12 · FR-20 | API |
| TC-G12-3 | admin1 เห็น /telemetry · ไม่มีข้อความลูกค้า | BR-G12 · FR-13 · NFR-06 | UI |
| TC-G12-4 | staff1 เปิด /telemetry และ /report → ถูกกัน | BR-G12 · FR-20 | API |
| TC-G12-5 | reviewer1 เห็นทั้ง U1 และ U2 · ส่งงานไม่ได้ | BR-G12 | UI |
| TC-G12-6 | ไม่ล็อกอิน เปิด /results → /login · API 401 | BR-G12 · FR-20 | UI |
| TC-G12-7 | admin1 เปิด /results และ /report → ถูกกัน | BR-G12 · FR-20 | API |
| TC-AUTH-1 | ล็อกอิน 4 บัญชี → หน้าแรกตามบทบาท · ออกจากระบบได้ | FR-01 | UI |
| TC-AUTH-2 | รหัสผ่านผิด → login-error · ไม่มี session | FR-01 | UI |

### 3.9 ระบบ · ความทนทาน · ความปลอดภัย

วิธี: ดูชื่อของแต่ละข้อ

| รหัส | ข้อมูล → ผลที่คาด | อ้างอิง | วิธี |
|---|---|---|---|
| TC-UP-1 | 30 บรรทัด → ทั้ง 2 upstream รับงาน | FR-06 · FR-13 | UI |
| TC-UP-2 | หยุด mock-ai-1 → 20 รายการไม่ ERROR · upstream-row down 1 แถว | FR-13 · NFR-08 | UI |
| TC-UP-3 | upstream ล่มทั้งคู่แล้วกลับมา → ERROR ครั้งที่ 3 · งานใหม่สำเร็จ · ไม่มีแถวชื่อกลุ่ม (F4) | FR-13 · NFR-08 | UI |
| TC-KEY-1 | NGINX ไม่มี Authorization หรือ key ผิด → 401 | NFR-07 | API |
| TC-STAMP-1 | build-stamp ครบทุกหน้า | FR-14 | UI |
| TC-TEL-1 | พัก Dispatcher มีปกติ 7 + ด่วน 2 → telemetry-pending 7 | FR-04 · FR-13 | UI |
| TC-API-1 | POST /api/test/reset และ /api/test/dispatcher ไม่มี key หรือ key ผิด → 403 ทั้ง 4 แบบ · ข้อมูลไม่ถูกลบ · ไม่ถูกพัก | FR-16 | API |
| TC-API-2 | reset 20 ครั้งระหว่างประมวลผล → 200 ทุกครั้ง (deadlock) | FR-16 | API |
| TC-HEALTH-1 | GET /api/health → 200 {"status":"ok"} | FR-18 | API |
| TC-FILE-1 | หน้า /submit ไม่มีช่องไฟล์ · POST ไฟล์แบบ multipart → 400 ไม่มีแถว (R-06) | FR-02 | API |
| TC-OUTBOX-1 | พัก Dispatcher → ส่ง 3 → ใน PostgreSQL เป็น QUEUED ลำดับ 1–3 · เริ่มเว็บใหม่แล้วยังครบ · เปิดแล้วเสร็จ (R-08) | FR-04 | UI |
| TC-DISP-1 | Dispatcher 2 ตัวทำงานพร้อมกัน 150 รายการ → ไม่ซ้ำ ไม่ตกหล่น · seq 1–150 (R-09) | FR-05 | UI |
| TC-RES-1 | ทุกแถวมีข้อมูลครบ · รายการใหม่อยู่บน | FR-09 | UI |
| TC-RES-2 | 300 รายการแสดงครบในหน้าเดียว | FR-09 · NFR-11 | UI |
| TC-XSS-1 | ข้อความที่เป็น HTML → แสดงเป็นข้อความ ไม่รัน | FR-09 | UI |
| TC-DUP-1 | กดส่ง 3 ครั้งติดกัน → ได้ 1 ชุด (F1) | FR-02 | UI |
| TC-GIT-1 | ไฟล์โค้ดของเว็บทุกไฟล์อยู่ใน git (F7) | FR-18 | API |
| TC-SEC-1 | ไม่มี API key / token ใน git ทุก branch ทุก commit (NFR-07) | NFR-07 | API |
| TC-GPU-1 | หลักฐานโหมด GPU: 200 คำขอ · 2 replica พอร์ต 8001/8002 + LoRA · request_id ตรงกับ NGINX · ค่าคำขอตาม FR-06 (R-11) | FR-06 · FR-19 | API |

## 4. Traceability

| ข้อกำหนด | จำนวน | Test Case |
|---|---:|---|
| BR-G1 | 8 | TC-G1-… |
| BR-G2 | 10 | TC-G2-… |
| BR-G3 | 3 | TC-G3-… |
| BR-G4 | 4 | TC-G4-… |
| BR-G5 | 8 | TC-G5-… |
| BR-G6 | 6 | TC-G6-… |
| BR-G7 | 3 | TC-PRI-… |
| BR-G8 | 8 | TC-G8-… |
| BR-G9 | 9 | TC-G9-… |
| BR-G10 | 4 | TC-G9-1 · TC-G9-2 · TC-G9-3 · TC-G9-8 |
| BR-G11 | 1 | TC-G11-1 |
| BR-G12 | 9 | TC-G12-… · TC-G8-5 · TC-G8-6 |
| BR-R1 | 6 | TC-R1-… · TC-R4-5 · TC-PRI-3 · TC-MOCK-3 |
| BR-R2 | 2 | TC-R2-… |
| BR-R3 | 7 | TC-R3-… · TC-MOCK-2 |
| BR-R4 | 6 | TC-R4-… · TC-G2-8 |
| FR-01 | 2 | TC-AUTH-… |
| FR-02 | 13 | TC-G1-… · TC-G3-… · TC-DUP-1 · TC-FILE-1 |
| FR-03 | 12 | TC-G1-6 · TC-G1-8 · TC-G2-… |
| FR-04 | 3 | TC-G1-1 · TC-TEL-1 · TC-OUTBOX-1 |
| FR-05 | 5 | TC-G4-… · TC-DISP-1 |
| FR-06 | 2 | TC-GPU-1 · TC-UP-1 |
| FR-07 | 8 | TC-G5-… |
| FR-08 | 19 | TC-R1-… · TC-R2-… · TC-R3-… · TC-R4-… · TC-PRI-… |
| FR-09 | 3 | TC-RES-… · TC-XSS-1 |
| FR-10 | 8 | TC-G8-… |
| FR-11 | 10 | TC-G9-… · TC-REP-1 |
| FR-12 | 1 | TC-G11-1 |
| FR-13 | 5 | TC-TEL-1 · TC-UP-… · TC-G12-3 |
| FR-14 | 1 | TC-STAMP-1 |
| FR-15 | 5 | TC-MOCK-… · TC-G5-1 · TC-G5-2 |
| FR-16 | 2 | TC-API-… |
| FR-17 | 31 | TC-R1-… · TC-R2-… · TC-R3-… · TC-R4-… · TC-G3-… · TC-G4-… · TC-G5-1 · TC-G5-2 · TC-G6-… |
| FR-18 | 2 | TC-HEALTH-1 · TC-GIT-1 |
| FR-19 | 1 | TC-GPU-1 |
| FR-20 | 4 | TC-G12-2 · TC-G12-4 · TC-G12-6 · TC-G12-7 |
| NFR-06 | 2 | TC-G12-1 · TC-G12-3 |
| NFR-07 | 2 | TC-KEY-1 · TC-SEC-1 |
| NFR-08 | 2 | TC-UP-2 · TC-UP-3 |
| NFR-10 | 1 | TC-G1-2 |
| NFR-11 | 1 | TC-RES-2 |

FR 20 ข้อ และ BR 16 ข้อใน [REQUIREMENTS.md](../docs/REQUIREMENTS.md) มี Test Case ครบ · FR-17 ตรวจด้วยการรันซ้ำที่ `BUG_MODE=1` ([BUG-HUNT.md](BUG-HUNT.md))

## 5. Entry Criteria

- `/api/health` ตอบ 200 · `build-stamp` แสดง commit ที่ทดสอบ · unit test ใน `hw/app/web/lib` ผ่านทั้งหมด · ผลตรวจไขว้ที่รุนแรงสูงถูกแก้ครบ

## 6. Exit Criteria (ส่งมอบได้เมื่อครบทุกข้อ)

1. รันครบ **108 / 108 ข้อ (100%)** และทุกข้อมี GIF
2. ผ่าน **≥ 95%** ของทั้งหมด (≥ 103 ข้อ) และผ่าน **100%** ของขั้นต่ำ 17 ข้อ และของ G1–G12 · R1–R4
3. ข้อที่ไม่ผ่านจัดสาเหตุครบ **100%** และข้อ "เว็บผิด" ที่รุนแรงสูงค้างอยู่ **0 ข้อ**
4. ชุด 30 ข้อความได้สถานะสุดท้ายครบภายใน **60 วินาที** (TC-G1-2)

## 7. ความเสี่ยง

| ความเสี่ยง | ผลกระทบ | การรับมือ |
|---|---|---|
| เส้น timeout 60 วินาทีพอดี | ผลขึ้นกับจังหวะเครือข่าย | ตัดสินเป็นวินาทีเต็ม (60.x ยังสำเร็จ · 61 ตัดทิ้ง) · ทดสอบ 59 · 60 · 61 วินาที |
| วันของรายการที่เส้น 17:00 UTC | สร้างผ่านหน้าเว็บไม่ได้ถ้าไม่เปลี่ยนเวลาเครื่อง | TC-G9-9 เรียกฟังก์ชัน `dayOf` ของเว็บโดยตรง |
| กลุ่มทดสอบ 2 กลุ่มใช้ฐานข้อมูลเดียวกัน | reset ลบข้อมูลของอีกกลุ่ม | `suite.py` แยกระบบต่อกลุ่ม |
| mock ง่ายกว่าโมเดลจริง | ไม่พบปัญหาเฉพาะ GPU | TC-GPU-1 ตรวจหลักฐานจากเครื่องเช่า และการทดสอบ E2E ใน [`E2E.md`](../results/deploy/E2E.md) |
