"""Write test/TEST-PLAN.md from cases.py, so the plan and the code cannot list different cases."""
from __future__ import annotations

import re
from pathlib import Path

from cases import CASES

HW = Path(__file__).resolve().parents[2]
MIN17 = [f"TC-R1-{i}" for i in (1, 2, 3)] + ["TC-R2-1", "TC-R2-2"] + [f"TC-R3-{i}" for i in range(1, 7)] + \
        [f"TC-R4-{i}" for i in range(1, 5)] + ["TC-PRI-1", "TC-MOCK-1"]
GROUPS = [
    ("R1–R4 · G7 · ข้อความจำลอง", ("TC-R1-", "TC-R2-", "TC-R3-", "TC-R4-", "TC-PRI-", "TC-MOCK-"),
     "`staff1` ส่งชุดละ 1 บรรทัดที่ `/submit` แล้วรอสถานะสุดท้ายบน `/results`"),
    ("G1 · G2 · G3 การรับชุด", ("TC-G1-", "TC-G2-", "TC-G3-"),
     "`staff1` วางข้อความที่ `/submit` · ข้อที่รับตรวจจำนวนแถวและ `data-item` 1…n · ข้อที่ปฏิเสธตรวจ `submit-error` และตรวจว่าไม่มีแถวใหม่"),
    ("G4 ลำดับ 4 : 1", ("TC-G4-",), "พัก Dispatcher → ส่งตามลำดับ → เปิด → ตรวจ `data-seq` 1…n ลำดับด่วน/ปกติ และการเรียงตามเวลารับในกลุ่มเดียวกัน"),
    ("G5 ลองซ้ำ", ("TC-G5-",), "ส่งชุดเดียวที่มี `fail2` · `poison` · คำถาม · ข้อความปกติ · ข้อเรื่องเวลาเปลี่ยน `MOCK_DELAY_MS`"),
    ("G6 เพดาน 429", ("TC-G6-",), "พัก Dispatcher → สร้าง P ผ่าน API → ส่งชุดสุดท้าย → ตรวจ HTTP · `Retry-After` · จำนวนแถว · `telemetry-pending`"),
    ("G8 การแก้ผล", ("TC-G8-",), "`staff1` ส่ง 1 ข้อความ → แก้ผ่านกล่องแก้ผลหรือเรียก API ตรง"),
    ("G9 · G10 · G11 รายงาน", ("TC-G9-", "TC-G11-", "TC-REP-"), "`staff1` ส่งข้อความให้ได้สถานะตามจำนวน → `reviewer1` เปิด `/report`"),
    ("G12 สิทธิ์ · การเข้าสู่ระบบ", ("TC-G12-", "TC-AUTH-"), "เปิด URL ตรงและเรียก API ด้วยบัญชีที่ไม่มีสิทธิ์"),
    ("ระบบ · ความทนทาน · ความปลอดภัย", ("TC-FILE-", "TC-OUTBOX-", "TC-DISP-", "TC-UP-", "TC-KEY-", "TC-STAMP-", "TC-TEL-", "TC-API-", "TC-HEALTH-", "TC-RES-", "TC-XSS-", "TC-DUP-", "TC-GIT-", "TC-SEC-", "TC-GPU-"),
     "ดูชื่อของแต่ละข้อ"),
]
API_ONLY = {"TC-FILE-1", "TC-G1-8", "TC-G2-9", "TC-G6-5", "TC-G6-6", "TC-G8-5", "TC-G8-6", "TC-G9-9", "TC-G12-2", "TC-G12-4", "TC-G12-7", "TC-KEY-1", "TC-API-1",
            "TC-API-2", "TC-HEALTH-1", "TC-GIT-1", "TC-SEC-1", "TC-GPU-1"}
# requirement -> test cases (a trailing * takes every case with that prefix)
TRACE = {
    "BR-G1": "TC-G1-*", "BR-G2": "TC-G2-*", "BR-G3": "TC-G3-*", "BR-G4": "TC-G4-*", "BR-G5": "TC-G5-*", "BR-G6": "TC-G6-*",
    "BR-G7": "TC-PRI-*", "BR-G8": "TC-G8-*", "BR-G9": "TC-G9-*", "BR-G10": "TC-G9-1 TC-G9-2 TC-G9-3 TC-G9-8", "BR-G11": "TC-G11-1",
    "BR-G12": "TC-G12-* TC-G8-5 TC-G8-6", "BR-R1": "TC-R1-* TC-R4-5 TC-PRI-3 TC-MOCK-3", "BR-R2": "TC-R2-*", "BR-R3": "TC-R3-* TC-MOCK-2", "BR-R4": "TC-R4-* TC-G2-8",
    "FR-01": "TC-AUTH-*", "FR-02": "TC-G1-* TC-G3-* TC-DUP-1 TC-FILE-1", "FR-03": "TC-G1-6 TC-G1-8 TC-G2-*", "FR-04": "TC-G1-1 TC-TEL-1 TC-OUTBOX-1", "FR-05": "TC-G4-* TC-DISP-1",
    "FR-06": "TC-GPU-1 TC-UP-1", "FR-07": "TC-G5-*", "FR-08": "TC-R1-* TC-R2-* TC-R3-* TC-R4-* TC-PRI-*", "FR-09": "TC-RES-* TC-XSS-1", "FR-10": "TC-G8-*",
    "FR-11": "TC-G9-* TC-REP-1", "FR-12": "TC-G11-1", "FR-13": "TC-TEL-1 TC-UP-* TC-G12-3", "FR-14": "TC-STAMP-1", "FR-15": "TC-MOCK-* TC-G5-1 TC-G5-2",
    "FR-16": "TC-API-*", "FR-17": "TC-R1-* TC-R2-* TC-R3-* TC-R4-* TC-G3-* TC-G4-* TC-G5-1 TC-G5-2 TC-G6-*", "FR-18": "TC-HEALTH-1 TC-GIT-1", "FR-19": "TC-GPU-1", "FR-20": "TC-G12-2 TC-G12-4 TC-G12-6 TC-G12-7",
    "NFR-06": "TC-G12-1 TC-G12-3", "NFR-07": "TC-KEY-1 TC-SEC-1", "NFR-08": "TC-UP-2 TC-UP-3", "NFR-10": "TC-G1-2", "NFR-11": "TC-RES-2",
}


def expand(spec: str) -> list[str]:
    out = []
    for s in spec.split():
        hit = [t for t in CASES if (t.startswith(s[:-1]) if s.endswith("*") else t == s)]
        assert hit, s
        out += hit
    return out


def main() -> None:
    n = len(CASES)
    by_case: dict[str, list[str]] = {t: [] for t in CASES}
    for req, spec in TRACE.items():
        for t in expand(spec):
            by_case[t].append(req)
    req_text = (HW / "docs" / "REQUIREMENTS.md").read_text(encoding="utf-8")
    need = set(re.findall(r"^\| ((?:FR|BR)-[A-Z0-9]+) \|", req_text, re.M))
    assert need and need <= set(TRACE), need - set(TRACE)
    assert not [t for t in CASES if not by_case[t]], [t for t in CASES if not by_case[t]]
    assert set(MIN17) <= set(CASES)
    o = [f"# Test Plan · VoiceOfCustomer (`hw-1b-m8nn37`)", "",
         "ผู้เขียน: Claude Code (Opus 5.6) · ผู้ตรวจไขว้: ดู [PLAN-REVIEW.md](PLAN-REVIEW.md) · ตาราง Test Case สร้างจาก [`e2e/cases.py`](e2e/cases.py) ด้วย [`e2e/plan.py`](e2e/plan.py) รายการในแผนกับในโค้ดจึงตรงกันเสมอ", "",
         "## 1. ขอบเขต", "", "| ทดสอบ | ไม่ทดสอบในแผนนี้ |", "|---|---|",
         "| เว็บโหมดจำลอง (`AI_MODE=mock`) ทุกหน้า: `/login` · `/submit` · `/results` · `/report` · `/telemetry` | คุณภาพโมเดลและความจุ GPU (NFR-01 ถึง NFR-05 · NFR-12) วัดในระยะ C ([COMPARE.md](../results/train/COMPARE.md) · [SERVING.md](../results/serving/SERVING.md)) |",
         "| G1–G12 และ R1–R4 ที่ค่าขอบทุกจุดใน [TEST-DATA.md](../docs/TEST-DATA.md) | รูปแบบคำตอบผิดแบบอื่นของ `parseAnswer` (นอกจาก TC-G5-8) ครอบคลุมด้วย unit test `hw/app/web/lib/rules.test.mjs` |",
         "| Outbox · Dispatcher · ลองซ้ำ · NGINX 2 upstream · API key · ความครบของไฟล์ใน git | การเปิดจาก clone ใหม่ใน 600 วินาที (NFR-09) ตรวจแยกใน [TEST-REPORT.md](TEST-REPORT.md) |", "",
         "## 2. สภาพแวดล้อมและข้อมูล", "",
         "- `hw/app`: `cp .env.example .env` · `docker compose up -d --build` · `BUG_MODE=0` · `MOCK_DELAY_MS=200` · เว็บ `http://127.0.0.1:3430`",
         "- บัญชี `staff1` (U1) · `staff2` (U2) · `reviewer1` · `admin1` · Python Playwright (Chromium headless)",
         "- ข้อความทดสอบแต่งขึ้นเองทั้งหมด **ไม่ใช้ชุดวัดผลลับ Dataset หรือข้อความลูกค้าจริง**",
         "- ทุก Test Case เริ่มด้วย `POST /api/test/reset` ในหน้าต่างเบราว์เซอร์ใหม่ จึงไม่ขึ้นกับลำดับการรัน · TC-G6-1 ถึง TC-G6-6 สร้าง P ที่ต้องการใหม่ผ่าน API ทุกข้อ (คำว่า \"ต่อจาก\" ใน TEST-DATA หมายถึงสภาพข้อมูล ไม่ใช่ลำดับการรัน)",
         "- รันขนานได้ด้วย [`e2e/suite.py`](e2e/suite.py) ซึ่งเปิดระบบจำลองแยกฐานข้อมูลและพอร์ตต่อกลุ่ม",
         "- ทุกข้ออัดเป็น `evidence/gif/<รหัส>.gif` (10 fps · กว้าง 960 px · ≤ 20 วินาที · ≤ 3 MB)", "",
         f"## 3. Test Case ({n} ข้อ)", "",
         "ช่องวิธี — UI: ทำและตรวจผ่านหน้าเว็บ (บางข้อสร้างสภาพผ่าน API) · API: ตรวจที่ HTTP หรือไฟล์ แล้วแสดงผลบนหน้าผลตรวจของชุดทดสอบ · ★ = Test Case ขั้นต่ำของโจทย์", ""]
    seen = []
    for k, (title, prefixes, how) in enumerate(GROUPS, 1):
        ids = [t for t in CASES if t.startswith(prefixes)]
        seen += ids
        o += [f"### 3.{k} {title}", "", f"วิธี: {how}", "", "| รหัส | ข้อมูล → ผลที่คาด | อ้างอิง | วิธี |", "|---|---|---|---|"]
        o += [f"| {t}{' ★' if t in MIN17 else ''} | {CASES[t][0].replace('|', '/')} | {' · '.join(by_case[t])} | {'API' if t in API_ONLY else 'UI'} |" for t in ids] + [""]
    assert sorted(seen) == sorted(CASES)
    o += ["## 4. Traceability", "", "| ข้อกำหนด | จำนวน | Test Case |", "|---|---:|---|"]
    o += [f"| {r} | {len(expand(s))} | {' · '.join(x.replace('*', '…') for x in s.split())} |" for r, s in TRACE.items()]
    o += ["", f"FR {sum(r.startswith('FR') for r in need)} ข้อ และ BR {sum(r.startswith('BR') for r in need)} ข้อใน [REQUIREMENTS.md](../docs/REQUIREMENTS.md) มี Test Case ครบ · FR-17 ตรวจด้วยการรันซ้ำที่ `BUG_MODE=1` ([BUG-HUNT.md](BUG-HUNT.md))", "",
          "## 5. Entry Criteria", "", "- `/api/health` ตอบ 200 · `build-stamp` แสดง commit ที่ทดสอบ · unit test ใน `hw/app/web/lib` ผ่านทั้งหมด · ผลตรวจไขว้ที่รุนแรงสูงถูกแก้ครบ", "",
          "## 6. Exit Criteria (ส่งมอบได้เมื่อครบทุกข้อ)", "",
          f"1. รันครบ **{n} / {n} ข้อ (100%)** และทุกข้อมี GIF",
          f"2. ผ่าน **≥ 95%** ของทั้งหมด (≥ {-(-n * 95 // 100)} ข้อ) และผ่าน **100%** ของขั้นต่ำ {len(MIN17)} ข้อ และของ G1–G12 · R1–R4",
          "3. ข้อที่ไม่ผ่านจัดสาเหตุครบ **100%** และข้อ \"เว็บผิด\" ที่รุนแรงสูงค้างอยู่ **0 ข้อ**",
          "4. ชุด 30 ข้อความได้สถานะสุดท้ายครบภายใน **60 วินาที** (TC-G1-2)", "",
          "## 7. ความเสี่ยง", "", "| ความเสี่ยง | ผลกระทบ | การรับมือ |", "|---|---|---|",
          "| เส้น timeout 60 วินาทีพอดี | ผลขึ้นกับจังหวะเครือข่าย | ตัดสินเป็นวินาทีเต็ม (60.x ยังสำเร็จ · 61 ตัดทิ้ง) · ทดสอบ 59 · 60 · 61 วินาที |",
          "| วันของรายการที่เส้น 17:00 UTC | สร้างผ่านหน้าเว็บไม่ได้ถ้าไม่เปลี่ยนเวลาเครื่อง | TC-G9-9 เรียกฟังก์ชัน `dayOf` ของเว็บโดยตรง |",
          "| กลุ่มทดสอบ 2 กลุ่มใช้ฐานข้อมูลเดียวกัน | reset ลบข้อมูลของอีกกลุ่ม | `suite.py` แยกระบบต่อกลุ่ม |",
          "| mock ง่ายกว่าโมเดลจริง | ไม่พบปัญหาเฉพาะ GPU | TC-GPU-1 ตรวจหลักฐานจากเครื่องเช่า และการทดสอบ E2E ใน [`E2E.md`](../results/deploy/E2E.md) |", ""]
    (HW / "test" / "TEST-PLAN.md").write_text("\n".join(o), encoding="utf-8", newline="\n")
    print(f"TEST-PLAN.md: {n} cases, {len(need)} FR/BR covered, minimum {len(MIN17)}")


if __name__ == "__main__":
    main()
