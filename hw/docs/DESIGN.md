# Design · VoiceOfCustomer (แทร็ก B ข้อ 2)

อ้างอิง: [REQUIREMENTS.md](REQUIREMENTS.md) · ป้ายเครื่อง `hw-1b-m8nn37` · nonce `m8nn372aosg5`

ระบบมี 2 ฝั่งที่คุยกันด้วย HTTP โดยตรง ไม่มีโบรกเกอร์ข้อความ: **เครื่องเรา** (เว็บ · PostgreSQL · Dispatcher) กับ **เครื่องเช่า 1 โหนด × 2 GPU** (NGINX · vLLM 2 replica ของ Qwen3-4B + LoRA ที่เทรนเอง) · เครื่องเช่าเรียกกลับมาหาเครื่องเราไม่ได้ Dispatcher จึงเป็นฝ่ายเรียก NGINX เสมอ · **กติกา R1–R4 คิดที่เว็บ** ฝั่ง GPU ส่งกลับเฉพาะข้อความคำตอบและ logprobs · ข้อความลูกค้าไม่ออกนอก 2 เครื่องนี้

## 1. Architecture

```mermaid
flowchart LR
  subgraph local["เครื่องเรา (docker compose)"]
    B["เบราว์เซอร์<br/>staff · reviewer · admin"] -->|HTTP :3430| W["web<br/>Next.js"]
    W <-->|SQL| DB[("db<br/>PostgreSQL<br/>Outbox")]
    D["Dispatcher<br/>(worker ใน web)"] <-->|FOR UPDATE SKIP LOCKED| DB
  end
  subgraph mock["โหมดจำลอง (เครื่องเรา)"]
    NM["nginx<br/>least_conn :8080"] --> M0["mock-ai-0"]
    NM --> M1["mock-ai-1"]
  end
  subgraph gpu["โหมด GPU · เครื่องเช่า 2 GPU"]
    NG["NGINX least_conn :8080<br/>API key · proxy_buffering off"]
    NG --> G0["GPU 0<br/>vLLM :8001"]
    NG --> G1["GPU 1<br/>vLLM :8002"]
  end
  D -->|"POST /v1/chat/completions<br/>Bearer AI_API_KEY"| NM
  D -->|"POST /v1/chat/completions<br/>Bearer AI_API_KEY"| NG
```

| ส่วน | ทำงานที่ | เทคโนโลยี | หน้าที่ |
|---|---|---|---|
| `web` | เครื่องเรา พอร์ต 3430 | Next.js (App Router) · Node 20 | หน้าจอทั้งหมด · ตรวจสิทธิ์ · ตรวจ G1–G3 · G6 · แปลงคำตอบเป็น `answer` · คิดสถานะ R1–R4 · G7 · รายงาน · `/telemetry` · API ทดสอบ |
| Dispatcher | process เดียวกับ `web` (worker 8 ตัว) | Node · `pg` | หยิบรายการตาม G4 → เรียก NGINX → บันทึกผล · ลองซ้ำตาม G5 |
| `db` | เครื่องเรา | PostgreSQL 16 | บัญชี · ข้อความ · ผล · ประวัติการแก้ · Outbox · สถานะ Dispatcher |
| `nginx` (โหมดจำลอง) | เครื่องเรา | nginx 1.27 | `least_conn` + Failover · log format `hw` ที่ `hw/app/logs/nginx_access.log` |
| `mock-ai-0` · `mock-ai-1` | เครื่องเรา | Python FastAPI | ตอบแบบ OpenAI Chat Completions จากส่วนนำจำลอง · `poison` · `fail2` |
| NGINX (โหมด GPU) | เครื่องเช่า พอร์ต 8080 | nginx ≥ 1.18 | ตรวจ API key · `least_conn` · `proxy_buffering off` · `proxy_next_upstream error timeout non_idempotent` · `max_fails=1 fail_timeout=30s` · log ที่ `~/hw/results/serving/` |
| vLLM | GPU 0: 8001 (`CUDA_VISIBLE_DEVICES=0`) · GPU 1: 8002 (`CUDA_VISIBLE_DEVICES=1`) | vLLM · Continuous Batching (`--max-num-seqs 256` · `--gpu-memory-utilization 0.90`) | `Qwen/Qwen3-4B-Instruct-2507` + `--enable-lora --lora-modules voc=<adapter>` · เลือกโมเดลด้วยช่อง `model` |

## 2. ER Diagram

```mermaid
erDiagram
  USERS ||--o{ BATCHES : submits
  BATCHES ||--|{ ITEMS : contains
  ITEMS ||--o{ OVERRIDES : "has history"
  USERS ||--o{ OVERRIDES : makes
  USERS {
    int id PK
    text username UK
    text password_hash
    text role "staff | reviewer | admin"
    text unit "U1 | U2 | null"
  }
  BATCHES {
    int id PK
    int user_id FK
    text unit
    bool urgent
    timestamptz created_at
  }
  ITEMS {
    bigint id PK
    int batch_id FK
    int item_no "line 1..30"
    text text_raw "line as typed"
    text text_model "sent to model"
    int length_l
    text unit
    bool urgent
    text state "QUEUED | PROCESSING | DONE"
    text status "OK | WARN | ALERT | INVALID | ERROR"
    text original_status
    int seq "first pick, global"
    int attempts "0..3"
    text upstream
    text request_id
    jsonb raw
    text label
    int conf_pct
    text last_error
    timestamptz created_at
    timestamptz finished_at
  }
  OVERRIDES {
    bigint id PK
    bigint item_id FK
    text old_status
    text new_status
    text reason
    int reviewer_id FK
    timestamptz created_at
  }
  DISPATCHER_STATE {
    int id PK "always 1"
    bool paused
    int next_seq
    int urgent_streak
  }
  UPSTREAM_STATS {
    text upstream PK
    int count
    text last_result "ok | fail"
    timestamptz last_ok_at
    timestamptz last_fail_at
  }
```

ดัชนีหลัก: `items (state, urgent, created_at, id)` สำหรับหยิบงาน · `items (unit, created_at DESC)` สำหรับ `/results` · `items ((created_at AT TIME ZONE 'Asia/Bangkok')::date, unit)` สำหรับรายงาน · API ของ `/telemetry` อ่านเฉพาะตัวนับ ไม่ SELECT คอลัมน์ข้อความ

## 3. Sequence Diagram (ชุดปกติ 1 ชุด)

```mermaid
sequenceDiagram
  actor U as เจ้าหน้าที่ดูแลลูกค้า
  participant W as web
  participant DB as PostgreSQL
  participant D as Dispatcher
  participant N as NGINX :8080
  participant G as vLLM GPU 0 / GPU 1
  U->>W: POST /api/batches (ข้อความ 1–30 บรรทัด, urgent)
  W->>W: ตรวจสิทธิ์ · แยกบรรทัด · G1 · G2 · G3
  W->>DB: BEGIN · pg_advisory_xact_lock · นับ P (G6)
  alt P + n > 200 และไม่ด่วน
    W-->>U: 429 + Retry-After
  else ผ่าน
    W->>DB: INSERT batch + items (QUEUED) · COMMIT
    W-->>U: 201 รับแล้ว
  end
  loop worker 8 ตัว จนคิวว่าง
    D->>DB: เลือกรายการถัดไปตาม G4 · ตั้ง PROCESSING · seq
    loop attempt 1..3 (G5)
      D->>N: POST /v1/chat/completions + Bearer key (timeout 60 s)
      N->>G: least_conn
      G-->>N: 200 {"label": "neg"} + logprobs
      N-->>D: 200 + X-Upstream + X-Request-Id
    end
    D->>DB: บันทึก raw · label · conf_pct · คิด R1–R4 + G7 · DONE
  end
  U->>W: GET /results
  W->>DB: SELECT ตามสิทธิ์ (ทีม)
  W-->>U: result-row พร้อม data-status
```

## 4. State Diagram ของรายการ

```mermaid
stateDiagram-v2
  [*] --> QUEUED: ชุดผ่าน G1–G3 · G6
  QUEUED --> PROCESSING: Dispatcher หยิบ (ให้ seq ครั้งแรก)
  PROCESSING --> PROCESSING: ไม่สำเร็จ และ attempts < 3
  PROCESSING --> OK: สำเร็จ · R3
  PROCESSING --> WARN: สำเร็จ · R1 R2 R3
  PROCESSING --> ALERT: สำเร็จ · R1
  PROCESSING --> INVALID: สำเร็จ · R4
  PROCESSING --> ERROR: ไม่สำเร็จครบ 3 ครั้ง
  OK --> WARN: reviewer แก้ผล (G8)
  WARN --> OK: reviewer แก้ผล (G8)
  ALERT --> WARN: reviewer แก้ผล (G8)
  INVALID --> OK: reviewer แก้ผล (G8)
  ERROR --> [*]: ผู้ส่งงานส่งข้อความใหม่เป็นรายการใหม่
  OK --> [*]
  WARN --> [*]
  ALERT --> [*]
  INVALID --> [*]
```

การแก้ผลเปลี่ยนได้ระหว่างสถานะสุดท้าย `OK` · `WARN` · `ALERT` · `INVALID` ทุกคู่ (ภาพแสดงบางเส้นเพื่อให้อ่านง่าย) · `original_status` เก็บสถานะที่ระบบให้ครั้งแรกและไม่เปลี่ยนอีก · `ERROR` แก้ไม่ได้ ให้ส่งข้อความใหม่

## 5. API contract ระหว่าง Dispatcher กับ NGINX

ใช้ contract แบบ OpenAI Chat Completions ของ vLLM ทั้ง `mock-ai-*` และโหมด GPU · NGINX ไม่แก้ body

### คำขอ (Dispatcher · สคริปต์วัดผล)

```http
POST /v1/chat/completions HTTP/1.1
Host: <AI_BASE_URL>
Authorization: Bearer <AI_API_KEY>
Content-Type: application/json
```

```json
{
  "model": "voc",
  "messages": [
    {"role": "system", "content": "<system prompt จาก results/train/prompt.md>"},
    {"role": "user", "content": "<ข้อความลูกค้า ตัดช่องว่างหัวท้าย ไม่เกิน 500 ตัวอักษร>"}
  ],
  "temperature": 0,
  "max_tokens": 16,
  "logprobs": true,
  "top_logprobs": 1,
  "stream": false
}
```

| ช่อง | ค่า |
|---|---|
| `model` | `voc` = โมเดลตั้งต้น + LoRA ที่เทรน (โมเดลที่ใช้ในระบบ) · `Qwen/Qwen3-4B-Instruct-2507` = Baseline ไม่ใส่ adapter (ใช้ตอนวัดผลเท่านั้น) |
| `messages[1].content` | โหมด GPU: ข้อความทั้งบรรทัด · โหมดจำลอง: บรรทัดเต็มรวมส่วนนำ `[[label:conf]]` เพื่อให้ mock อ่านได้ |
| `stream` | Dispatcher และสคริปต์วัดคุณภาพใช้ `false` · `loadgen` ใช้ `true` พร้อม `stream_options: {"include_usage": true}` |
| `Authorization` | ต้องตรงกับ key ใน `api_key.conf` ที่ `include` เข้า `nginx.conf` (ไม่ commit) · ไม่ตรง → NGINX ตอบ **401** โดยไม่ส่งต่อ |
| timeout | 60 วินาทีต่อครั้ง |

### คำตอบสำเร็จ (200 · ตัดช่องที่ไม่ใช้)

```json
{
  "model": "voc",
  "choices": [{
    "message": {"role": "assistant", "content": "{\"label\": \"neg\"}"},
    "logprobs": {"content": [
      {"token": "{\"", "logprob": -0.0001},
      {"token": "label", "logprob": 0.0},
      {"token": "\":", "logprob": 0.0},
      {"token": " \"", "logprob": -0.0002},
      {"token": "neg", "logprob": -0.0712},
      {"token": "\"}", "logprob": 0.0}
    ]},
    "finish_reason": "stop"
  }],
  "usage": {"completion_tokens": 6}
}
```

header ที่ NGINX แนบ: `X-Upstream: 127.0.0.1:8002` (หลายค่าคั่นจุลภาคเมื่อ NGINX ลองซ้ำ) · `X-Request-Id: <32 ตัวอักษรฐาน 16>` · ผู้เรียกบันทึกตามที่ได้รับ ไม่สร้างเอง

### การแปลงเป็น `raw` และ `answer` (ที่เว็บและสคริปต์วัดผล ใช้ฟังก์ชันเดียวกัน)

1. `raw.text` = `choices[0].message.content` · `raw.completion_tokens` = `usage.completion_tokens`
2. แปลง `raw.text` เป็น JSON · แปลงไม่ได้หรือไม่มีช่อง `label` ที่เป็น string → attempt ล้มเหลว (G5)
3. หาช่วงตัวอักษรของ **ค่า** ของ `label` ใน `raw.text` ด้วย regex `"label"\s*:\s*"([^"]*)"` (ช่วงของกลุ่มที่ 1)
4. ต่อ token ใน `logprobs.content` ตามลำดับเพื่อรู้ช่วงตัวอักษรของแต่ละ token · เลือก token ที่ช่วงซ้อนกับช่วงของค่า → `raw.logprobs` = รายการ `{token, logprob}` ของ token เหล่านั้น
5. `conf_pct` = ⌊exp(Σ logprob ของ `raw.logprobs`) × 100⌋ (ตัดที่ 0–100) · ตัวอย่างข้างบน: exp(−0.0712) = 0.9313 → `conf_pct` = 93
6. `answer` = `{"label": <ค่าตัวพิมพ์เล็ก ตัดช่องว่าง>, "conf_pct": <จำนวนเต็ม>}` · `label` นอก 4 ค่าเก็บตามจริง (เข้า R4)

### คำตอบไม่สำเร็จ

| กรณี | ผล |
|---|---|
| 401 · 5xx · 502/504 จาก NGINX · เชื่อมต่อไม่ได้ · เกิน 60 วินาที · JSON แปลงไม่ได้ | attempt ล้มเหลวตาม G5 |
| `GET /health` (vLLM) · `GET /healthz` (mock) | ใช้ตรวจก่อนเปิดรับงาน |

### mock-ai

- อ่านส่วนนำ `^\[\[([^:\]]+):(\d{1,3})\]\] ` จาก `messages[1].content` · ไม่มีส่วนนำใช้ `neu` 90
- ตอบ `content` = `{"label": "<label>"}` · token ของค่า `label` เป็น 1 token ที่ `logprob` = ln((conf + 0.5) ÷ 100) (conf = 100 ใช้ 0) จึงได้ `conf_pct` = conf พอดีเมื่อแปลงด้วยสูตรเดียวกับโหมด GPU
- รอ `MOCK_DELAY_MS` · ข้อความมี `poison` → 500 ทุกครั้ง · มี `fail2` → 500 ใน 2 ครั้งแรกของรายการนั้น (นับร่วมกันทั้ง 2 ตัวผ่านตาราง `mock_attempts` ใน db คีย์ด้วย sha256 ของข้อความ) แล้วตอบปกติ
- รองรับ `stream: true` แบบเดียวกับ vLLM เพื่อซ้อม `loadgen` ก่อนเช่าเครื่อง

## 6. การออกแบบ Outbox และ Dispatcher (G3 · G4 · G5 · G6)

### การแยกบรรทัดและ G1 · G2 · G3 (ที่ API ส่งชุด)

1. แทน `\r\n` ด้วย `\n` · แยกด้วย `\n` · ถ้าบรรทัดสุดท้ายว่างเพราะขึ้นบรรทัดใหม่ท้ายสุด ตัดออก 1 บรรทัด
2. G1: จำนวนบรรทัด 0 หรือ > 30 → 400 (31 บรรทัด: `"ชุดละไม่เกิน 30 ข้อความ กรุณาแบ่งส่ง"`)
3. G2: แต่ละบรรทัด ตัดส่วนนำจำลอง (เฉพาะ `AI_MODE=mock`) แล้วตัดช่องว่างหัวท้าย นับ code point เป็น L · L = 0 (บรรทัดว่าง) หรือ L > 500 → 400 ระบุเลขบรรทัด
4. G3: `urgent = true` และจำนวนบรรทัด > 5 → 400 `"ชุดด่วนมีได้ไม่เกิน 5 ข้อความ"`
5. ผ่านทั้งหมดจึงตรวจ G6 แล้วบันทึก · ปฏิเสธด้วยกติกาใดก็ไม่มีแถวใดถูกบันทึก

### G6 · เพดาน 429

```sql
BEGIN;
SELECT pg_advisory_xact_lock(6006);                -- ส่งชุดเข้าคิวทีละชุด กันนับซ้อน
SELECT count(*) FROM items WHERE urgent = false AND state IN ('QUEUED','PROCESSING');  -- P
-- ชุดปกติ: ถ้า P + n > 200 → ROLLBACK แล้วตอบ 429
--   Retry-After = max(60, ceil((P + n - 200) / 8.0) * 60)   (ข้อความแจ้ง: "ระบบเต็ม ส่งใหม่ในอีก N นาที")
-- ชุดด่วน: ข้ามการตรวจนี้
INSERT INTO batches ...; INSERT INTO items ... state = 'QUEUED';
COMMIT;
```

### G4 · ลำดับด่วน 4 : ปกติ 1

worker ทุกตัวเรียกฟังก์ชันหยิบงานเดียวกัน · การเลือกทำใน transaction ที่ล็อกแถว `dispatcher_state` จึงเกิดทีละครั้งและ `seq` เรียงตามลำดับการหยิบจริง

```sql
BEGIN;
SELECT paused, next_seq, urgent_streak FROM dispatcher_state WHERE id = 1 FOR UPDATE;
-- paused = true → COMMIT แล้วรอ 200 ms
-- has_urgent = EXISTS (urgent QUEUED) · has_normal = EXISTS (ปกติ QUEUED)
--   has_urgent และ (urgent_streak < 4 หรือ ไม่มี has_normal) → ด่วน  · urgent_streak += 1
--   ไม่เช่นนั้น ถ้า has_normal                               → ปกติ · urgent_streak = 0
SELECT id FROM items WHERE state = 'QUEUED' AND urgent = :group
 ORDER BY created_at, id LIMIT 1 FOR UPDATE SKIP LOCKED;
UPDATE items SET state = 'PROCESSING', seq = :next_seq WHERE id = :id;
UPDATE dispatcher_state SET next_seq = next_seq + 1, urgent_streak = :streak WHERE id = 1;
COMMIT;
```

- ข้อความในชุดเดียวกันมี `created_at` เท่ากัน จึงเรียงต่อด้วย `id` (ลำดับบรรทัด)
- ตัวอย่าง: หยุด Dispatcher → ส่งปกติ 10 · ด่วน 5 + 5 → เปิด → `seq`: ด่วน 4 · ปกติ 1 · ด่วน 4 · ปกติ 1 · ด่วน 2 · ปกติ 8

### G5 · ลองซ้ำ 3 ครั้ง

- worker ที่หยิบรายการถือไว้ในสถานะ `PROCESSING` ตลอดทุก attempt (ยังนับใน P)
- แต่ละ attempt: `attempts += 1` บันทึกก่อนส่ง → เรียก NGINX ด้วย `AbortController` 60 วินาที
- สำเร็จ (200 และแปลง `answer` ได้) → บันทึกผลและสถานะ · ไม่สำเร็จและ `attempts < 3` → รอ 500 ms แล้วส่งใหม่ · ไม่สำเร็จและ `attempts = 3` → `ERROR` · ไม่มี attempt ที่ 4
- ผู้ส่งงานส่งข้อความที่ `ERROR` ใหม่ได้เป็นรายการใหม่ในชุดใหม่
- ผลแต่ละครั้งอัปเดต `upstream_stats` ของ upstream ใน `X-Upstream`

## 7. ข้อกำหนดของเว็บเพื่อการตรวจ

### 7.1 การเปิดระบบ

```bash
cd hw/app
cp .env.example .env
docker compose up -d --build
```

- `GET http://127.0.0.1:3430/api/health` ตอบ 200 `{"status":"ok"}` ภายใน 600 วินาที โดยไม่ต้องแก้ไฟล์ใด (web รอ db แล้วรัน migration และ seed บัญชีเอง)
- `.env.example`: `AI_MODE=mock` · `ENABLE_TEST_API=1` · `TEST_KEY=hw-test-key` · `BUG_MODE=0` · `MOCK_DELAY_MS=200` · `STUDENT_TAG=hw-1b-m8nn37` · `AI_BASE_URL=http://nginx:8080` · `AI_API_KEY=mock-key` · `AI_MODEL=voc`
- service: `web` · `db` · `nginx` · `mock-ai-0` · `mock-ai-1`
- `nginx` โหมดจำลองใช้ `least_conn` + Failover และ log format `hw` ที่ `hw/app/logs/nginx_access.log`
- ชุด 30 ข้อความได้สถานะสุดท้ายครบภายใน 60 วินาที (worker 8 ตัว × 200 ms ≈ 1 วินาที)

### 7.2 บัญชีทดสอบ

รหัสผ่านทุกบัญชี `Hw-test-pass` (seed เฉพาะโหมดจำลอง)

| ชื่อผู้ใช้ | บทบาท | หน่วยงาน |
|---|---|---|
| `staff1` | ผู้ส่งงาน (เจ้าหน้าที่ทีม Facebook) | `U1` |
| `staff2` | ผู้ส่งงาน (เจ้าหน้าที่ทีม LINE) | `U2` |
| `reviewer1` | ผู้ตรวจทาน (หัวหน้าทีมดูแลลูกค้า) | ทุกหน่วยงาน |
| `admin1` | ผู้ดูแลระบบ (เจ้าหน้าที่ไอที) | — |

### 7.3 ตัวประมวลผลจำลองและ API สำหรับทดสอบ

- `mock-ai-0` · `mock-ai-1` ใช้ contract ในหัวข้อ 5 · ผลมาจากส่วนนำ `[[<label>:<conf_pct>]]` · ไม่มีส่วนนำ = `neu` 90 · ใช้เวลา `MOCK_DELAY_MS`
- `poison` → 500 ทุกครั้ง · `fail2` → 500 ใน 2 ครั้งแรกแล้วตอบปกติครั้งที่ 3
- API ทดสอบ (เปิดเมื่อ `ENABLE_TEST_API=1` · ต้องมี `X-Test-Key: hw-test-key` ไม่ตรง → 403)

| API | ผล |
|---|---|
| `POST /api/test/reset` | ลบ items · batches · overrides · upstream_stats · mock_attempts คงบัญชี · `paused = false` · `next_seq = 1` · `urgent_streak = 0` |
| `POST /api/test/dispatcher` body `{"paused": true}` หรือ `{"paused": false}` | หยุดหรือเปิด Dispatcher |

### 7.4 หน้าเว็บและ data-testid

| หน้า | เส้นทาง | `data-testid` |
|---|---|---|
| เข้าสู่ระบบ | `/login` | `login-username` · `login-password` · `login-submit` · `login-error` |
| ส่งงาน | `/submit` | `submit-text` (`<textarea>` 1 บรรทัด = 1 ข้อความ) · `submit-urgent` · `submit-send` · `submit-error` |
| ผล | `/results` | `result-row` · ปุ่ม `override-open` (เฉพาะ reviewer) |
| แก้ผล | กล่องโต้ตอบ | `override-status` · `override-reason` · `override-submit` · `override-error` |
| รายงานรายวัน | `/report` | `report-date` · `report-row` · `report-export-csv` |
| สถานะระบบ | `/telemetry` | `telemetry-pending` · `upstream-row` |
| ทุกหน้า | — | `build-stamp`: `STUDENT_TAG` · `AI_MODE` · commit สั้น · เวลา UTC · (โหมด GPU) instance id |

| องค์ประกอบ | แอตทริบิวต์ |
|---|---|
| `result-row` | `data-item` (ลำดับของข้อความในชุด เริ่มที่ 1) · `data-unit` · `data-urgent` · `data-status` · `data-original-status` · `data-seq` · `data-attempts` · `data-upstream` · `data-request-id` · แสดงข้อความ · `label` · `conf_pct` |
| `report-row` | `data-unit` · `data-ok-rate` · `data-alert` (`red`/`none`) · `data-total` · `data-n-ok` · `data-n-warn` · `data-n-alert` · `data-n-invalid` · `data-n-error` |
| `upstream-row` | `data-upstream` · `data-state` (`up`/`down`) · `data-count` |

- `/results` ไม่แบ่งหน้า (≥ 300 แถว) รายการใหม่อยู่บน · โหลดผลใหม่ทุก 1 วินาทีจนรายการในหน้าได้สถานะสุดท้ายครบ · แสดงข้อความด้วย textContent เท่านั้น
- `/report` เปิดมาเป็นวันนี้ตามเวลา Asia/Bangkok · `total` = OK + WARN + ALERT + INVALID + ERROR
- `upstream-row` `down` เมื่อคำขอล่าสุดไป upstream นั้นล้มเหลว หรือไม่มีคำตอบจาก upstream นั้นใน 30 วินาทีล่าสุดขณะที่ upstream อื่นมี
- คำขอที่ถูกปฏิเสธแสดงข้อความใน `submit-error` หรือ `override-error` และไม่บันทึกรายการใดในชุด · G6 ตอบ 429 พร้อม `Retry-After` ที่ API ส่งชุด
- ผู้ใช้ที่ไม่มีสิทธิ์ถูกพากลับ `/login` (หน้าเว็บ) หรือได้ 403 (API)

### 7.5 สิ่งที่ชุดทดสอบของผู้สอนตรวจ (V1–V17) และวิธีรองรับ

| รหัส | ตรวจ | รองรับด้วย |
|---|---|---|
| V1 | health · ล็อกอิน 4 บัญชี · รหัสผิด · รายการปกติได้ `OK` | FR-01 · FR-18 · ข้อความไม่มีส่วนนำ → `neu` 90 → `OK` |
| V2–V5 | R1–R4 ที่ค่าขอบ | BR-R1–R4 · ลำดับการคิดสถานะใน REQUIREMENTS |
| V6 | G7 | ลำดับ `INVALID` > `ALERT` > `WARN` > `OK` |
| V7 | G1 · G2 | ตรวจที่ API ส่งชุดก่อนเขียนฐานข้อมูล · นับ code point |
| V8 | G3 · `data-urgent` | หัวข้อ 6 |
| V9 | G4 | `dispatcher_state` + `urgent_streak` |
| V10 | G5 | หัวข้อ 6 G5 · mock `fail2` / `poison` |
| V11 | G6 | advisory lock + สูตร `Retry-After` |
| V12 | G8 | API แก้ผลตรวจบทบาทและความยาวเหตุผล · ตาราง `overrides` |
| V13 | G9 · G10 · G11 | คิดอัตราด้วยจำนวนเต็ม: `floor((2000 × ok + den) ÷ (2 × den)) ÷ 10` |
| V14 | G12 | middleware ตรวจบทบาททุกหน้าและทุก API |
| V15 | กระจาย 2 upstream | NGINX `least_conn` + worker 8 ตัว |
| V16 | `docker compose stop mock-ai-1` | `max_fails=1` · `proxy_next_upstream error timeout non_idempotent` + G5 |
| V17 | `BUG_MODE=1` ผิด ≥ 3 กติกา | [BUGS-SECRET.md](BUGS-SECRET.md) |
