# ค่าใช้จ่าย · VoiceOfCustomer (`hw-1b-m8nn37`)

ยอดรวมใช้แถวของ instance `67269887` ใน `vast_billing.csv` (Billing → Transaction History → Export All → Export CSV · export 2026-12-22 08:45 UTC หลังลบเครื่อง 1 ชั่วโมง)

| รายการ | ค่า |
|---|---|
| instance id | `67269887` (เครื่องเดียว เช่าต่อเนื่องครั้งเดียว) |
| ป้ายเครื่อง | `hw-1b-m8nn37` · nonce `m8nn372aosg5` |
| รุ่น GPU | 2 × NVIDIA GeForce RTX 3090 (24,576 MiB ต่อใบ) · Bulgaria, BG · verified · reliability 0.992 |
| image | `pytorch/pytorch:2.7.1-cuda12.8-cudnn9-runtime` · disk 80 GB |
| ราคา GPU (`dph_base`) | $0.4053 / ชั่วโมง |
| ราคา disk 80 GB (`storage_total_cost`) | $0.0148 / ชั่วโมง |
| ราคารวมต่อชั่วโมง (`dph_total`) | **$0.4201 / ชั่วโมง** |
| ราคารับส่งข้อมูล | ขาเข้า $0.0026 / GB · ขาออก $0.0039 / GB (`inet_down_cost` · `inet_up_cost`) |
| เวลาเริ่ม (UTC) | `2026-12-22T06:18:03Z` (`start_date` ใน `vast_instance_end.json`) |
| เวลาจบ (UTC) | `2026-12-22T07:42:42Z` (`instances_empty.txt` บันทึก `instances: 0` หลังลบเครื่อง) |
| ระยะเวลาเช่า | 84.64 นาที = 1.4107 ชั่วโมง |

## สรุปค่าใช้จ่าย (ยอดเรียกเก็บจริงจาก `vast_billing.csv`)

| หมวด | แถวใน `vast_billing.csv` | ปริมาณ × ราคา | USD |
|---|---|---|---:|
| ค่า GPU | `Instance 67269887 GPU charge` | 1.413 h × $0.4053 | $0.573 |
| ค่า disk | `Instance 67269887 storage charge` | 1.427 h × $0.0148 | $0.021 |
| รับข้อมูลเข้า | `Instance 67269887 download charge` | 11.700 GB × $0.003 | $0.030 |
| ส่งข้อมูลออก | `Instance 67269887 upload charge` | 0.364 GB × $0.004 | $0.001 |
| **รวม** | | | **$0.625** |

เทียบกับการคำนวณเองจากเวลาเริ่ม–จบ: 1.4107 h × $0.4201 = $0.593 เทียบกับแถว GPU + disk ในบิล $0.594 ต่างกัน $0.001 (0.2%) · ส่วนที่เหลือ $0.031 คือค่ารับส่งข้อมูล (ส่วนใหญ่คือดาวน์โหลดโมเดลและ vLLM)

เครดิตก่อนเช่า $2.21 → หลังลบเครื่อง $1.58 (ลดลง $0.63 ตรงกับบิล)

## เวลาแต่ละช่วง (จาก `heartbeat.jsonl` 726 บรรทัด · จบที่ `seq=725` · `phase=teardown` · `reason=exit`)

| ช่วง | เวลา UTC | นาที | ประมาณค่าเช่า ($0.4201/h) |
|---|---|---:|---:|
| เปิดเครื่อง + รอ image (ก่อน recorder) | 06:18:03 – 06:19:37 | 1.57 | $0.011 |
| `setup` | 06:19:37 – 06:26:11 | 6.55 | $0.046 |
| `train` | 06:26:11 – 06:41:40 | 15.49 | $0.108 |
| `eval` | 06:41:40 – 06:52:52 | 11.21 | $0.078 |
| `serve` | 06:52:52 – 06:53:36 | 0.73 | $0.005 |
| `load` | 06:53:36 – 07:30:07 | 36.52 | $0.256 |
| `failover` (ครั้งแรก) | 07:30:07 – 07:32:39 | 2.53 | $0.018 |
| `load` (วัดซ้ำ) | 07:32:39 – 07:34:01 | 1.38 | $0.010 |
| `failover` (ครั้งที่ใช้รายงาน) | 07:34:01 – 07:40:12 | 6.17 | $0.043 |
| `teardown` | 07:40:12 – 07:41:52 | 1.66 | $0.012 |
| หลัง heartbeat สุดท้ายจนลบเครื่อง | 07:41:52 – 07:42:42 | 0.83 | $0.006 |
| **รวม** | 06:18:03 – 07:42:42 | **84.64** | **$0.593** |

สาเหตุที่มี `load` และ `failover` อย่างละ 2 ช่วง อยู่ใน [SERVING.md](serving/SERVING.md)

## หลักฐาน (branch `evidence-live`)

- `evidence/live/vast_instance_start.json` · `vast_instance_end.json`
- `evidence/live/heartbeat.jsonl` · `timelapse/train.mp4` · `timelapse/eval.mp4`
- `evidence/live/instances_empty.txt` · `vast_backcheck.mp4` · `vast_billing.csv` (push ใน commit ปิดงาน `5db2782` หลัง heartbeat สุดท้าย)
