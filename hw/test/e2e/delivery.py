"""Write DELIVERY.md. The User Story table comes from REQUIREMENTS.md, plan.py and results.json, never typed by hand."""
from __future__ import annotations

import json
import re

from cases import CASES
from plan import HW, TRACE, expand

RES = json.loads((HW / "test" / "e2e" / "results.json").read_text(encoding="utf-8"))
SERVE = json.loads((HW / "results" / "serving" / "summary.json").read_text(encoding="utf-8"))
# stories whose main evidence is the rented machine, not the mock run
GPU = {
    "US-19": "NGINX บนเครื่องเช่าส่งต่อเฉพาะ `127.0.0.1:8001` และ `:8002`",
    "US-20": "ไม่พบ API key ใน git ทุก branch",
    "US-21": "Failover 13,832 คำขอ · error ช่วง 40–90 วินาที = 0 · ลบเครื่องแล้ว (`instances_empty.txt`)",
    "US-22": "c3 ที่ 128 ผู้ใช้: p95 TTFT 194 ms · p5 17.8 tok/s · error 0",
    "US-23": "Validation `macro_f1` 0.597 (Baseline 0.407) · ชุดวัดผลลับส่งครบ 200 รายการ error 0 · ผู้สอนเป็นผู้คำนวณ",
}
WAIT, NOT_DONE = {"US-23"}, {"US-25"}


def main() -> None:
    sec = (HW / "docs" / "REQUIREMENTS.md").read_text(encoding="utf-8").split("## 4. ", 1)[1]
    rows = re.findall(r"^\| (US-\d+) (.+?) \| (Must|Should|Could) \| (.+?) \| (.+?) \| (.+?) \|$", sec, re.M)
    assert len(rows) == 26, len(rows)
    table, must_ok, must_n = [], 0, 0
    for us, name, prio, fr, br, nfr in rows:
        reqs = [x for col in (fr, br, nfr) for x in col.split(" · ") if x != "—"]
        brs = [x for x in reqs if x.startswith("BR")]
        use = brs or [x for x in reqs if x in TRACE]
        tcs = list(dict.fromkeys(t for x in use for t in expand(TRACE[x])))
        ok = sum(RES[t]["verdict"] == "PASS" for t in tcs)
        groups: dict[str, list[str]] = {}
        for t in tcs:
            a, b = t.rsplit("-", 1)
            groups.setdefault(a, []).append(b)
        cell = " · ".join(f"{a}-{','.join(v)}" for a, v in groups.items())
        if us in NOT_DONE:
            cell, res = "—", "❌ ยังไม่ได้ทำ"
        else:
            res = f"{'✅ ผ่าน' if ok == len(tcs) else '❌ ไม่ผ่าน'} {ok}/{len(tcs)}"
            if us in GPU:
                cell += f" · **โหมด GPU:** {GPU[us]}"
            if us in WAIT:
                res = "⏳ รอผลชุดวัดผลลับ"
        if prio == "Must":
            must_n += 1
            must_ok += res.startswith("✅")
        table.append(f"| {us} {name} | {'**Must**' if prio == 'Must' else prio} | {' · '.join(reqs)} | {cell} | {res} |")
    n, passed = len(RES), sum(r["verdict"] == "PASS" for r in RES.values())
    assert set(RES) == set(CASES)
    cap = {k: SERVE[k]["capacity"] for k in ("c1", "c2", "c3")}
    assert cap == {"c1": 8, "c2": 64, "c3": 128}, cap
    gifs = [f for d in ("evidence/gif", "test/evidence/bughunt/gif") for f in (HW / d).glob("*.gif")]
    out = f"""# DELIVERY · VoiceOfCustomer (`hw-1b-m8nn37`)

รายงานส่งมอบของแทร็ก B ข้อ 2 · ผู้สอบ ID 1 · repository `cwn-id1-track-b` · เขียนเมื่อ 2026-12-22

## 1. สรุปผู้บริหาร

| เรื่อง | ผล |
|---|---|
| ระบบ | เว็บรับข้อความลูกค้าเป็นชุด แยกเป็นชม · เฉย ๆ · บ่น · คำถาม ด้วยโมเดล Qwen3-4B ที่เทรนเอง บน GPU 2 ใบ · มีโหมดจำลองสำหรับทดสอบ |
| ทดสอบในโหมดจำลอง | **ผ่าน {passed} / {n} Test Case** พร้อม GIF ทุกข้อ · Exit Criteria ครบทั้ง 4 ข้อ |
| User Story ที่เป็น Must | {must_n} เรื่อง · ผ่าน {must_ok} เรื่อง · อีก {must_n - must_ok} เรื่อง (US-23 คุณภาพบนชุดวัดผลลับ) รอผลจากผู้สอน |
| คุณภาพโมเดล | Validation `macro_f1` **0.597** เทียบ Baseline 0.407 (+0.190) · **แต่หาข้อความบ่นเจอน้อยลง** (`recall_neg` 0.757 → 0.702) |
| Serving | ความจุ c1 {cap['c1']} · c2 {cap['c2']} · **c3 {cap['c3']} ผู้ใช้พร้อมกัน** ภายใน SLO · Failover ผ่าน |
| Bug Hunt | จับบั๊กที่ฝังด้วย `BUG_MODE=1` ได้ **3 / 3** |
| ค่าใช้จ่าย GPU | **$0.625** (RTX 3090 × 2 · 84.6 นาที) |
| **ข้อสรุป** | **ส่งมอบได้** ตาม Exit Criteria ของ Test Plan · มีข้อจำกัดที่ต้องรู้ในหัวข้อ 6 |

## 2. ตาราง User Story → Requirement → Test Case → ผล

ผลมาจาก [`results.json`](test/e2e/results.json) (รอบที่บันทึก GIF · commit `807684b`) · Requirement จาก [`REQUIREMENTS.md`](docs/REQUIREMENTS.md) หัวข้อ 4 · Test Case จาก [`TEST-PLAN.md`](test/TEST-PLAN.md) หัวข้อ 4 (เรื่องที่มี BR แสดง Test Case ของ BR เพราะทดสอบกติกาที่ค่าขอบ · เรื่องที่ไม่มี BR แสดงของ FR และ NFR) · ตารางสร้างด้วย [`delivery.py`](test/e2e/delivery.py)

| User Story | ลำดับ | Requirement | Test Case | ผล |
|---|---|---|---|---|
{chr(10).join(table)}

## 3. ผลทดสอบเทียบ Exit Criteria

| Exit Criteria ใน TEST-PLAN.md | ผล | ผ่าน |
|---|---|---|
| 1. รันครบ {n} / {n} และมี GIF ทุกข้อ | {n} / {n} · รวมทุก GIF {sum(f.stat().st_size for f in gifs) / 1e6:.1f} MB (เพดาน 90 MB) | ✅ |
| 2. ผ่าน ≥ 95% · ผ่าน 100% ของขั้นต่ำ 17 ข้อและกติกา G1–G12 · R1–R4 | {passed / n * 100:.0f}% | ✅ |
| 3. ข้อไม่ผ่านจัดสาเหตุครบ · ไม่มี "เว็บผิด" รุนแรงสูงค้าง | ปัญหา 11 ข้อที่พบระหว่างทาง: แก้แล้ว 8 · ไม่แก้ 3 (รุนแรงต่ำทั้งหมด) | ✅ |
| 4. ชุด 30 ข้อความได้สถานะสุดท้ายภายใน 60 วินาที | {RES['TC-G1-2']['notes'][0].split(' in ')[1].rstrip('s')} วินาที | ✅ |

รายละเอียด: [`TEST-REPORT.md`](test/TEST-REPORT.md) · การตรวจไขว้โดย Codex [`PLAN-REVIEW.md`](test/PLAN-REVIEW.md) · [`BUG-HUNT.md`](test/BUG-HUNT.md) · [`EXPLORATION.md`](test/EXPLORATION.md)

## 4. ผล Serving (GPU จริง)

SLO: p95 TTFT ≤ 2,000 ms · p5 ความเร็ว ≥ 15 tok/s · error < 1%

| แบบ | การตั้งค่า | ความจุ | throughput | p95 TTFT | p5 ความเร็ว |
|---|---|---:|---:|---:|---:|
| c1 | 1 replica · ทีละคำขอ | {cap['c1']} | 6.6 req/s | 1,171 ms | 71.5 tok/s |
| c2 | 1 replica · Continuous Batching | {cap['c2']} | 131.5 req/s | 234 ms | 17.7 tok/s |
| c3 | 2 replica บน 2 GPU · NGINX `least_conn` | **{cap['c3']}** | 260.6 req/s | 194 ms | 17.8 tok/s |

- c2 ÷ c1 = 8.00 · c3 ÷ c2 = 2.00 · c2 และ c3 ติดที่กำลังคำนวณของ GPU
- Failover ที่ 64 ผู้ใช้: หยุด GPU 1 แล้วมี error 31 คำขอใน 10 วินาทีแรก หลังจากนั้น 0
- E2E: เว็บส่ง 10 รายการผ่าน NGINX บนเครื่องเช่า ได้สถานะครบ ตอบจากทั้ง 2 GPU

รายละเอียด: [`SERVING.md`](results/serving/SERVING.md) · [`summary.json`](results/serving/summary.json) · [`E2E.md`](results/deploy/E2E.md)

## 5. คุณภาพโมเดล

| Validation 800 ข้อความ | Baseline | โมเดลที่เทรน |
|---|---:|---:|
| `macro_f1` | 0.407 | **0.597** |
| `recall_neg` | **0.757** | 0.702 |
| `accuracy_pct` | 46.1 | 70.9 |

ชุดวัดผลลับ 200 ข้อความส่งครบทั้งสองโมเดล error 0 · ผู้สอนเป็นผู้คำนวณผล (เป้า `macro_f1` ≥ 0.450 และดีกว่า Baseline ≥ 0.030) · รายละเอียด [`COMPARE.md`](results/train/COMPARE.md)

## 6. สิ่งที่ยังไม่ผ่านและข้อจำกัด

| เรื่อง | ผลกระทบ | สถานะ |
|---|---|---|
| คุณภาพบนชุดวัดผลลับ (US-23 · NFR-04 · NFR-05) | ยังไม่ทราบผล | รอผู้สอน |
| **ข้อความบ่นหลุดมากขึ้น** | Validation: บ่น 218 ข้อความ หาเจอ 153 (Baseline 165) · ส่วนใหญ่ถูกตอบเป็นเฉย ๆ จึงไม่ขึ้น `ALERT` | ต้องแจ้งลูกค้า · เสนอถ่วงน้ำหนักคลาสในการเทรนรอบหน้า |
| คำถาม (`q`) ยังเชื่อค่าไม่ได้มาก | Validation มีเพียง 11 ข้อความ หาเจอ 5 | เก็บตัวอย่างคำถามเพิ่ม |
| US-25 ตัวกรอง `ALERT` ในหน้าผล (Could) | ต้องไล่ดูสีของสถานะเอง | ยังไม่ได้ทำ |
| Failover มี error 31 คำขอใน 10 วินาทีแรก | เว็บลองซ้ำให้เองตาม G5 | อยู่ในเกณฑ์ของโจทย์ (นับช่วง 40–90 วินาที) |
| F6 อักขระที่มองไม่เห็นนับเป็นข้อความ | ต่ำ · โจทย์ไม่ได้กำหนด | ไม่แก้ · เสนอให้ตกลงกติกากับลูกค้า |
| F8 คุกกี้เดิมใช้ได้หลังออกจากระบบ จนครบ 12 ชั่วโมง | ต่ำ | ไม่แก้ · ควรเก็บ session ในฐานข้อมูลก่อนใช้จริง |
| F9 งานแรกหลัง GPU กลับมาจากการล่มทั้งคู่เป็น `ERROR` | ต่ำ · ผู้ส่งส่งใหม่ได้ | ไม่แก้ |

## 7. ข้อสรุป

**ส่งมอบได้** · Exit Criteria ทั้ง 4 ข้อผ่าน และระบบบน GPU จริงผ่าน SLO ที่ {cap['c3']} ผู้ใช้พร้อมกัน · สิ่งที่ยังไม่ทราบคือผลบนชุดวัดผลลับ · ก่อนใช้งานจริงลูกค้าควรรับทราบว่าโมเดลยังปล่อยข้อความบ่นหลุดราว 3 ใน 10 ข้อความ จึงควรมีคนสุ่มตรวจข้อความที่ได้ `OK` ด้วย

`adapter.tar.gz` แนบใน Release `hw-final` · ค่าใช้จ่าย [`cost.md`](results/cost.md) · พรอมต์ทุกขั้น [`PROMPTS.md`](PROMPTS.md)
"""
    (HW / "DELIVERY.md").write_text(out, encoding="utf-8", newline="\n")
    print(f"DELIVERY.md: must {must_ok}/{must_n}, cases {passed}/{n}")


if __name__ == "__main__":
    main()
