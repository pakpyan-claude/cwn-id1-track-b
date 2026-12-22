"""Build test/TEST-REPORT.md from test/e2e/results.json (written by run.py)."""
from __future__ import annotations

import json
from pathlib import Path

HW = Path(__file__).resolve().parents[2]
from plan import MIN17  # noqa: E402
CLASS = {"FAIL": "เว็บผิด (ผลไม่ตรงกับที่คาด) · ต้องตรวจซ้ำว่าเป็นแผนผิดหรือไม่", "ERROR": "สคริปต์ผิด (ชุดทดสอบเองล้ม)"}

# Problems found while building the suite (before the recorded run). Kept here so the report shows them.
FOUND = [
    ("เว็บผิด (สูง)", "`fail2` ได้ `ERROR` แทนที่จะสำเร็จครั้งที่ 3 (F3)", "NGINX โหมดจำลองนับ HTTP 500 เป็นเซิร์ฟเวอร์ล่ม จึงตัด upstream ทั้งคู่", "เอา `http_500` ออกจาก `proxy_next_upstream`"),
    ("เว็บผิด (สูง)", "หน้า `/results` ไม่อยู่ใน git (F7)", "`hw/app/.gitignore` มี `results/` ที่ตรงกับทุกโฟลเดอร์ย่อย", "เปลี่ยนเป็น `/results/` และ commit ไฟล์ · commit e6be52c"),
    ("เว็บผิด (สูง)", "TC-AUTH-1 ล้มในรอบลอง: ออกจากระบบแล้วไปหน้าที่เปิดไม่ได้ (F10)", "ใน container `req.url` เป็น `http://0.0.0.0:3000`", "ส่ง path สัมพัทธ์"),
    ("เว็บผิด", "กดส่ง 3 ครั้งติดกันได้ 3 ชุด (F1)", "ปุ่มถูกปิดหลัง React วาดใหม่เท่านั้น", "ล็อกด้วย `useRef`"),
    ("เว็บผิด", "อักขระ NUL ได้ HTTP 500 (F2)", "PostgreSQL เก็บ U+0000 ไม่ได้", "ตอบ 400"),
    ("เว็บผิด", "แถว upstream ชื่อ `mock_ai` (F4) · `commit unknown` (F5)", "นับชื่อกลุ่มของ NGINX เป็นเซิร์ฟเวอร์ · ไม่มีค่า commit ใน container", "รับเฉพาะ `host:port` · อ่าน HEAD จาก `.git`"),
    ("เว็บผิด", "โลโก้โหลดไม่ขึ้น (F11) · พบตอนดู GIF ของรอบเต็มรอบแรก (ผ่าน 108 / 108) จึงแก้แล้วรันบันทึกใหม่ทั้งชุด", "`Dockerfile` ไม่ได้คัดลอก `public`", "เพิ่ม `COPY public` · TC-STAMP-1 ตรวจรูปทุกหน้า"),
    ("สคริปต์ผิด", "TC-GPU-1 ไม่ผ่านในรอบลอง 1 ครั้ง", "เทียบ system prompt โดยไม่ต่อข้อความที่โค้ดแบ่งเป็นหลายบรรทัด", "ต่อข้อความก่อนเทียบ"),
]


def main() -> None:
    res = json.loads((HW / "test" / "e2e" / "results.json").read_text(encoding="utf-8"))
    rows = list(res.values())
    n = len(rows)
    passed = sum(r["verdict"] == "PASS" for r in rows)
    min_ok = all(res.get(t, {}).get("verdict") == "PASS" for t in MIN17)
    rule_ids = [t for t in res if t.startswith(("TC-R", "TC-PRI", "TC-G"))]
    rule_ok = all(res[t]["verdict"] == "PASS" for t in rule_ids)
    g12 = res.get("TC-G1-2", {}).get("notes", [""])
    commit = "807684b"  # the web build that the recorded run used
    first = min(r["at_utc"] for r in rows)
    last = max(r["at_utc"] for r in rows)
    big = max(r.get("bytes", 0) for r in rows)
    longest = max(r.get("video_s", 0) for r in rows)
    with_gif = sum(1 for r in rows if r.get("gif") and (HW / r["gif"]).exists())

    out = [f"# Test Report · VoiceOfCustomer (`hw-1b-m8nn37`)", "",
           f"แผน: [TEST-PLAN.md](TEST-PLAN.md) (แก้ตามผลตรวจไขว้ [PLAN-REVIEW.md](PLAN-REVIEW.md)) · ชุดทดสอบ: [`e2e/`](e2e/) (`python test/e2e/suite.py`) · ผลดิบ: [`e2e/results.json`](e2e/results.json)", "",
           "| รายการ | ค่า |", "|---|---|",
           f"| รอบที่บันทึก | {first} → {last} (UTC) |",
           f"| เว็บ | `AI_MODE=mock` · `BUG_MODE=0` · `MOCK_DELAY_MS=200` · commit `{commit}` (เห็นใน `build-stamp` ของหน้าเว็บ) |",
           f"| เบราว์เซอร์ | Chromium headless (Python Playwright) · viewport 1280×720 |",
           f"| ผล | **ผ่าน {passed} / {n}** · ไม่ผ่าน {sum(r['verdict'] == 'FAIL' for r in rows)} · สคริปต์ล้ม {sum(r['verdict'] == 'ERROR' for r in rows)} |",
           f"| GIF | {with_gif} / {n} ไฟล์ใน `evidence/gif/TC-*.gif` · ใหญ่สุด {big / 1e6:.2f} MB · รวมทุก GIF ใน `evidence/gif/` + `test/evidence/bughunt/gif/` {sum(f.stat().st_size for d in ("evidence/gif", "test/evidence/bughunt/gif") for f in (HW / d).glob("*.gif")) / 1e6:.1f} MB (เพดาน 90 MB) · วิดีโอยาวสุด {longest:.1f} วินาที · 10 fps · กว้าง 960 px |",
           "", "## Exit Criteria", "",
           "| เกณฑ์ | ผล | ผ่าน |", "|---|---|---|",
           f"| รันครบ 100% และมี GIF ทุกข้อ | {n} / {n} รัน · GIF {with_gif} / {n} | {'✅' if with_gif == n else '❌'} |",
           f"| ผ่าน ≥ 95% · ผ่าน 100% ของขั้นต่ำ 17 ข้อและของกติกา G/R | {passed / n * 100:.1f}% · ขั้นต่ำ {'ครบ' if min_ok else 'ไม่ครบ'} · กติกา {sum(res[t]['verdict'] == 'PASS' for t in rule_ids)} / {len(rule_ids)} | {'✅' if passed / n >= 0.95 and min_ok and rule_ok else '❌'} |",
           f"| ข้อไม่ผ่านจัดสาเหตุครบ · เว็บผิดรุนแรงสูงค้าง 0 | ไม่ผ่านในรอบนี้ {n - passed} ข้อ · ปัญหาที่พบระหว่างสร้างชุดทดสอบจัดสาเหตุครบและแก้แล้ว (ข้อด้านล่าง) | {'✅' if passed == n else '❌'} |",
           f"| TC-G1-2 สถานะสุดท้ายครบ 30 รายการ ≤ 60 วินาที | {' '.join(g12)} | {'✅' if res.get('TC-G1-2', {}).get('verdict') == 'PASS' else '❌'} |",
           "", "## ผลราย Test Case", "",
           "| รหัส | สิ่งที่ทดสอบ | ผล | เวลา (s) | สิ่งที่เห็น | GIF |", "|---|---|---|---|---|---|"]
    for r in rows:
        mark = {"PASS": "✅ ผ่าน", "FAIL": "❌ ไม่ผ่าน", "ERROR": "⚠️ สคริปต์ล้ม"}[r["verdict"]]
        seen = " · ".join(r["notes"])[:220].replace("|", "/") or "—"
        if r["detail"]:
            seen = f"{r['detail'][:200]} · {seen}".replace("|", "/")
        gif = f"[GIF](../{r['gif']})" if r.get("gif") else "—"
        out.append(f"| {r['id']} | {r['title'].replace('|', '/')} | {mark} | {r['seconds']} | {seen} | {gif} |")

    fails = [r for r in rows if r["verdict"] != "PASS"]
    out += ["", "## ข้อที่ไม่ผ่านในรอบที่บันทึก", ""]
    if fails:
        out += ["| รหัส | สาเหตุ | รายละเอียด |", "|---|---|---|"]
        out += [f"| {r['id']} | {CLASS[r['verdict']]} | {r['detail'][:300]} |" for r in fails]
    else:
        out.append("ไม่มี (ผ่านทุกข้อ)")
    out += ["", "## ปัญหาที่พบระหว่างสร้างและรันชุดทดสอบ (ก่อนรอบที่บันทึก)", "",
            "| สาเหตุ | อาการ | ต้นเหตุ | การแก้ |", "|---|---|---|---|"]
    out += [f"| {a} | {b} | {c} | {d} |" for a, b, c, d in FOUND]
    out += ["", "## เปิดระบบจาก clone ใหม่ (NFR-09 · ≤ 600 วินาที)", "",
            "| ขั้น | ผล |", "|---|---|",
            "| `git clone --depth 1` จาก GitHub (commit `c97d6ae`) | 31 วินาที |",
            "| `cp .env.example .env` · `docker compose build --no-cache` · `up -d` จน `/api/health` ตอบ `{\"status\":\"ok\"}` | **77 วินาที** ✅ |",
            "| เงื่อนไข | วัด 2026-12-22 บนเครื่องผู้สอบ · ใช้ชื่อ project และพอร์ตแยกเพราะมีระบบเดิมเปิดอยู่ · image ฐาน (`node` · `python` · `postgres` · `nginx`) มีอยู่ในเครื่องแล้ว เครื่องใหม่ต้องดาวน์โหลดเพิ่ม |"]
    out += ["", "## ข้อจำกัด", "",
            "- การแปลงคำตอบผิดรูปแบบทดสอบผ่านเว็บแบบเดียว (TC-G5-8) แบบอื่นตรวจด้วย unit test",
            "- GIF ของข้อที่ใช้เวลานานถูกเร่งให้ไม่เกิน 20 วินาที (ช่อง `speed` ใน results.json)",
            "- ข้อที่ตรวจผ่าน HTTP หรือไฟล์ แสดงคำขอและผลบนหน้าผลตรวจของชุดทดสอบใน GIF (ช่องวิธี = API ในแผน)", ""]
    (HW / "test" / "TEST-REPORT.md").write_text("\n".join(out), encoding="utf-8", newline="\n")
    print(f"TEST-REPORT.md: {passed}/{n} pass, gifs {with_gif}")


if __name__ == "__main__":
    main()
