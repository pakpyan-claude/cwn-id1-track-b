"""All test cases of test/TEST-PLAN.md. Each function takes a Ctx (lib.py) and raises Fail on a mismatch.

Every text here was written for the tests: nothing comes from the hidden set, the dataset or a customer.
"""
from __future__ import annotations

import calendar
import json
import os
import re
import subprocess
import time
from collections import Counter
from pathlib import Path

from lib import APP_DIR, BASE, COMPOSE, LOG_DIR, NGINX, TEST_KEY, Ctx, Fail, compose, expect

CASES: dict[str, tuple[str, callable]] = {}
ROW = "[data-testid=result-row]"


def case(tc: str, title: str):
    def deco(fn):
        CASES[tc] = (title, fn)
        return fn
    return deco


def start(c: Ctx, user: str = "staff1", paused: bool | None = None) -> None:
    c.login(user)
    c.page.goto(f"{BASE}/results" if user != "admin1" else f"{BASE}/telemetry")
    c.reset()
    if paused is not None:
        c.pause(paused)


# ---------------------------------------------------------------- R1-R4 · G7 · mock
STATUS = [
    ("TC-R1-1", "[[neg:79]] ส่งช้า", "WARN"), ("TC-R1-2", "[[neg:80]] ส่งช้า", "ALERT"), ("TC-R1-3", "[[neg:81]] ส่งช้า", "ALERT"),
    ("TC-R2-1", "[[q:10]] มีสีดำไหม", "WARN"), ("TC-R2-2", "[[q:99]] มีสีดำไหม", "WARN"),
    ("TC-R3-1", "[[pos:49]] ใช้ได้", "WARN"), ("TC-R3-2", "[[pos:50]] ใช้ได้", "OK"), ("TC-R3-3", "[[pos:51]] ใช้ได้", "OK"),
    ("TC-R3-4", "[[neu:49]] ใช้ได้", "WARN"), ("TC-R3-5", "[[neu:50]] ใช้ได้", "OK"), ("TC-R3-6", "[[neu:51]] ใช้ได้", "OK"),
    ("TC-R4-1", "ดี", "INVALID"), ("TC-R4-2", "ดีๆ", "OK"), ("TC-R4-3", "ดีนะ", "OK"), ("TC-R4-4", "[[xx:90]] ส่งช้า", "INVALID"),
    ("TC-R4-5", "[[NEG:85]] ส่งช้า", "ALERT"),
    ("TC-PRI-1", "[[neg:95]] แย", "INVALID"), ("TC-PRI-2", "[[q:30]] ไง", "INVALID"), ("TC-PRI-3", "[[neg:45]] ส่งช้า", "WARN"),
    ("TC-MOCK-1", "สินค้าถึงแล้ว", "OK"), ("TC-MOCK-2", "[[pos:100]] ดีมาก", "OK"), ("TC-MOCK-3", "[[neg:0]] แย่มาก", "WARN"),
]


def _status_case(text: str, expected: str):
    def run(c: Ctx) -> None:
        start(c)
        kind, msg = c.submit_ui([text])
        expect(kind == "success", f"submit {text}: {kind} {msg}")
        r = c.wait_results(1)[0]
        c.highlight(ROW)
        c.note(f"{text} -> {r['status']} ({r['label']} {r['conf']} · attempts {r['attempts']})")
        expect(r["status"] == expected, f"{text}: status {r['status']}, expected {expected}")
    return run


for _tc, _text, _exp in STATUS:
    case(_tc, f"`{_text}` → {_exp}")(_status_case(_text, _exp))


# ---------------------------------------------------------------- G1 · G2 · G3
def texts(n: int, word: str = "ข้อความที่", prefix: str = "[[pos:90]] ") -> list[str]:
    return [f"{prefix}{word} {i}" for i in range(1, n + 1)]


def _accept(c: Ctx, lines, n: int | None = None, urgent: bool = False, final: bool = False, timeout: float = 60) -> list[dict]:
    n = len(lines) if n is None else n
    kind, msg = c.submit_ui(lines, urgent)
    expect(kind == "success", f"expected success, got {kind}: {msg}")
    rows = c.wait_results(n, timeout=timeout, final=final)
    c.page.wait_for_timeout(600)
    expect(len(rows) == n, f"rows {len(rows)}, expected {n}")
    expect(sorted(int(r["item"]) for r in rows) == list(range(1, n + 1)), f"data-item {[r['item'] for r in rows]}")
    return rows


def _psql(sql: str) -> str:
    r = compose("exec", "-T", "db", "psql", "-U", "voc", "-At", "-c", sql)
    if r.returncode:
        raise Fail(f"psql: {r.stderr[-200:]}")
    return r.stdout.strip()


def _no_rows(c: Ctx) -> None:
    c.page.goto(f"{BASE}/results")
    c.page.wait_for_timeout(1500)
    n = len(c.rows())
    expect(n == 0, f"rejected batch still created {n} rows")


def _reject(c: Ctx, lines, urgent: bool = False, want: str = "") -> None:
    kind, msg = c.submit_ui(lines, urgent)
    c.note(f"{kind}: {msg}")
    expect(kind == "error", "expected submit-error, but the batch was accepted")
    expect(want in msg, f"message '{msg}' does not mention '{want}'")
    _no_rows(c)


@case("TC-G1-1", "29 บรรทัด → รับ 29 แถว")
def g1_1(c):
    start(c); _accept(c, texts(29))


@case("TC-G1-2", "30 บรรทัด → รับ · สถานะสุดท้ายครบใน 60 วินาที")
def g1_2(c):
    start(c)
    t0 = time.time()
    _accept(c, texts(30), final=True, timeout=60)
    c.note(f"30 final in {time.time() - t0:.1f}s")


@case("TC-G1-3", "31 บรรทัด → ปฏิเสธทั้งชุด")
def g1_3(c):
    start(c); _reject(c, texts(31), want="30")


@case("TC-G1-4", "ช่องว่างเปล่า → ปฏิเสธ")
def g1_4(c):
    start(c); _reject(c, "")


@case("TC-G1-5", "1 บรรทัด → รับ")
def g1_5(c):
    start(c); _accept(c, ["สินค้าถึงแล้ว"])


@case("TC-G1-6", "30 บรรทัด + ขึ้นบรรทัดใหม่ท้ายสุด 1 ครั้ง → รับ 30 แถว")
def g1_6(c):
    start(c); _accept(c, "\n".join(texts(30)) + "\n", n=30)


@case("TC-G1-7", "2 บรรทัด → รับ 2 แถว (R-02)")
def g1_7(c):
    start(c); _accept(c, texts(2))


@case("TC-G1-8", "3 บรรทัดแบบ CRLF → รับ 3 แถว · ไม่มี \\r ในข้อความ (R-07)")
def g1_8(c):
    start(c)
    want = ["ส่งช้า", "ใช้ได้", "มีสีดำไหม"]
    r = c.submit_api("\r\n".join(want))
    expect(r["status"] == 201, f"HTTP {r['status']}")
    c.wait_results(3)
    out = _psql("SELECT string_agg(encode(convert_to(text_raw, 'UTF8'), 'hex'), ',' ORDER BY item_no) FROM items")
    got = [bytes.fromhex(x).decode("utf-8") for x in out.split(",")]
    c.note(f"stored {got}")
    expect(got == want, f"stored {got}")


@case("TC-G2-1", "499 ตัวอักษร → รับ")
def g2_1(c):
    start(c); _accept(c, ["ก" * 499])


@case("TC-G2-2", "500 ตัวอักษร → รับ")
def g2_2(c):
    start(c); _accept(c, ["ก" * 500])


@case("TC-G2-3", "501 ตัวอักษร + ข้อความปกติ → ปฏิเสธทั้งชุด")
def g2_3(c):
    start(c); _reject(c, ["ก" * 501, "สินค้าถึงแล้ว"], want="1")


@case("TC-G2-4", "ส่วนนำ + 500 ตัวอักษร → รับ")
def g2_4(c):
    start(c)
    r = _accept(c, ["[[neg:85]] " + "ก" * 500], final=True)[0]
    expect(r["status"] == "ALERT", f"status {r['status']}")


@case("TC-G2-5", "บรรทัดว่างตรงกลาง → ปฏิเสธทั้งชุด")
def g2_5(c):
    start(c); _reject(c, ["ส่งช้า", "", "ใช้ได้"], want="2")


@case("TC-G2-6", "บรรทัดที่มีแต่ช่องว่าง → ปฏิเสธทั้งชุด")
def g2_6(c):
    start(c); _reject(c, ["ส่งช้า", "   ", "ใช้ได้"], want="2")


@case("TC-G2-7", "สระและวรรณยุกต์นับตัวละ 1: 501 → ปฏิเสธ · 500 → รับ")
def g2_7(c):
    s500 = "ค่ะ" * 166 + "ค่"
    expect(len(s500) == 500, "test data is wrong")
    start(c)
    _reject(c, [s500 + "ะ"])
    _accept(c, [s500])


@case("TC-G2-8", "1 ตัวอักษร → รับเข้าคิว แล้วได้ INVALID")
def g2_8(c):
    start(c)
    r = _accept(c, ["ก"], final=True)[0]
    c.highlight(ROW)
    expect(r["status"] == "INVALID", f"status {r['status']}")


@case("TC-G2-10", "2 ตัวอักษร → รับเข้าคิว แล้วได้ INVALID (R-03)")
def g2_10(c):
    start(c)
    r = _accept(c, ["ดี"], final=True)[0]
    c.highlight(ROW)
    expect(r["status"] == "INVALID", f"status {r['status']}")


@case("TC-G2-9", "อักขระ NUL → HTTP 400 ไม่ใช่ 500 · ไม่มีแถว (F2)")
def g2_9(c):
    start(c)
    r = c.submit_api(["ส่ง\u0000ช้า", "ใช้ได้"])
    _, res, _ = c.api("GET", "/api/results")
    n = len(res["items"])
    c.show_check("TC-G2-9", "ข้อความที่มี U+0000", [("POST /api/batches", f"HTTP {r['status']} {r['body']}", r["status"] == 400),
                                                   ("จำนวนแถวหลังส่ง", str(n), n == 0)])
    expect(r["status"] == 400 and n == 0, f"HTTP {r['status']} rows {n}")


def _urgent(c: Ctx, n: int) -> None:
    start(c)
    rows = _accept(c, texts(n, "ด่วน"), urgent=True)
    c.highlight(ROW)
    expect(all(r["urgent"] == "true" for r in rows), "not all rows urgent")


@case("TC-G3-1", "ด่วน 4 บรรทัด → รับ · data-urgent=true")
def g3_1(c):
    _urgent(c, 4)


@case("TC-G3-2", "ด่วน 5 บรรทัด → รับ · data-urgent=true")
def g3_2(c):
    _urgent(c, 5)


@case("TC-G3-3", "ด่วน 6 บรรทัด → ปฏิเสธทั้งชุด")
def g3_3(c):
    start(c); _reject(c, texts(6, "ด่วน"), urgent=True, want="5")


# ---------------------------------------------------------------- G4
def _g4(c: Ctx, plan: list[tuple[str, int]], want: str) -> None:
    start(c, paused=True)
    k = {"N": 0, "U": 0}
    for kind, n in plan:
        batch = []
        for _ in range(n):
            k[kind] += 1
            batch.append(f"[[pos:90]] {'ปกติ' if kind == 'N' else 'ด่วน'} {k[kind]:02d}")
        r = c.submit_api(batch, urgent=(kind == "U"))
        expect(r["status"] == 201, f"submit {kind}{n}: HTTP {r['status']} {r['body']}")
    c.page.goto(f"{BASE}/results"); c.page.wait_for_timeout(1000)
    c.pause(False)
    total = sum(n for _, n in plan)
    rows = sorted(c.wait_results(total, timeout=90), key=lambda r: int(r["seq"] or 0))
    c.page.wait_for_timeout(1200)
    got = "".join("U" if r["urgent"] == "true" else "N" for r in rows)
    c.note(f"seq order {got} (expected {want})")
    expect([int(r["seq"]) for r in rows] == list(range(1, total + 1)), f"data-seq {[r['seq'] for r in rows]}")
    expect(got == want, f"order {got}, expected {want}")
    for u in ("true", "false"):  # inside a group, first received first served
        seen = [r["text"] for r in rows if r["urgent"] == u]
        expect(seen == sorted(seen), f"group urgent={u} not FIFO: {seen}")


@case("TC-G4-1", "ส่งปกติ 10 · ด่วน 5 · ด่วน 5 (รวม 20) → seq: ด่วน 1–4 · ปกติ 5 · ด่วน 6–9 · ปกติ 10 · ด่วน 11–12 · ปกติ 13–20")
def g4_1(c):
    _g4(c, [("N", 10), ("U", 5), ("U", 5)], "UUUUNUUUUNUUNNNNNNNN")


@case("TC-G4-2", "ส่งด่วน 5 · ด่วน 5 ไม่มีปกติ → ด่วน seq 1–10 ติดกัน")
def g4_2(c):
    _g4(c, [("U", 5), ("U", 5)], "U" * 10)


@case("TC-G4-3", "ส่งปกติ 3 · ด่วน 3 → seq: ด่วน 1–3 · ปกติ 4–6")
def g4_3(c):
    _g4(c, [("N", 3), ("U", 3)], "UUUNNN")


@case("TC-G4-4", "ส่งปกติ 2 · ด่วน 5 · ด่วน 5 → seq: ด่วน 1–4 · ปกติ 5 · ด่วน 6–9 · ปกติ 10 · ด่วน 11–12")
def g4_4(c):
    _g4(c, [("N", 2), ("U", 5), ("U", 5)], "UUUUNUUUUNUU")


# ---------------------------------------------------------------- G5
FAIL2, POISON, ASK, PLAIN = "[[neg:85]] fail2 ส่งช้ามาก", "[[pos:90]] poison ดีมาก", "[[q:70]] มีสีดำไหม", "สินค้าถึงแล้ว"


def _g5(c: Ctx, pick: list[str]) -> dict:
    start(c)
    _accept(c, [FAIL2, POISON, ASK, PLAIN])
    by = {r["text"]: r for r in c.wait_results(4, timeout=60)}
    for t in pick:
        c.highlight(f"{ROW}[data-item='{by[t]['item']}']")
    c.note(" · ".join(f"{k}={v['status']}/{v['attempts']}" for k, v in by.items()))
    return by


@case("TC-G5-1", "fail2 → ALERT · attempts 3 (อยู่ชุดเดียวกับ poison)")
def g5_1(c):
    r = _g5(c, [FAIL2])[FAIL2]
    expect(r["status"] == "ALERT" and r["attempts"] == "3", f"fail2: {r['status']} attempts {r['attempts']}")


@case("TC-G5-2", "poison → ERROR · attempts 3 · mock ถูกเรียก 3 ครั้งพอดี")
def g5_2(c):
    log = LOG_DIR / "nginx_access.log"
    before = log.stat().st_size if log.exists() else 0
    r = _g5(c, [POISON])[POISON]
    expect(r["status"] == "ERROR" and r["attempts"] == "3", f"poison: {r['status']} attempts {r['attempts']}")
    c.page.wait_for_timeout(1500)
    with log.open("rb") as f:
        f.seek(before)
        lines = f.read().decode("utf-8", "replace").splitlines()
    bad = sum(ln.split("|")[5] == "500" for ln in lines if ln.count("|") >= 8)
    c.note(f"HTTP 500 lines in nginx_access.log: {bad} (poison 3 + fail2 2)")
    expect(bad == 5, f"{bad} HTTP 500 lines, expected 5: a fourth attempt or a hidden NGINX retry")


@case("TC-G5-3", "รายการอื่นในชุดเดียวกัน → WARN · OK · attempts 1")
def g5_3(c):
    by = _g5(c, [ASK, PLAIN])
    a, b = by[ASK], by[PLAIN]
    expect(a["status"] == "WARN" and a["attempts"] == "1", f"question: {a['status']}/{a['attempts']}")
    expect(b["status"] == "OK" and b["attempts"] == "1", f"plain: {b['status']}/{b['attempts']}")


@case("TC-G5-4", "ส่ง poison ซ้ำ → รายการใหม่ ERROR · รายการเดิมไม่เปลี่ยน")
def g5_4(c):
    start(c)
    first = _accept(c, [POISON], final=True)[0]
    kind, msg = c.submit_ui([POISON])
    expect(kind == "success", f"resubmit: {kind} {msg}")
    rows = c.wait_results(2)
    c.page.wait_for_timeout(1000)
    old = [r for r in rows if r["id"] == first["id"]][0]
    new = [r for r in rows if r["id"] != first["id"]][0]
    c.note(f"old {old['status']}/{old['attempts']} · new {new['status']}/{new['attempts']}")
    expect(new["status"] == "ERROR" and old == first, f"new {new['status']} · old changed {old != first}")


def _mock_delay(ms: int) -> None:
    r = subprocess.run(["docker", "compose", *COMPOSE, "up", "-d", "mock-ai-0", "mock-ai-1"], cwd=APP_DIR,
                       env=dict(os.environ, MOCK_DELAY_MS=str(ms)), capture_output=True, text=True)
    if r.returncode:
        raise Fail(f"compose up MOCK_DELAY_MS={ms}: {r.stderr[-200:]}")
    time.sleep(6)


def _g5_time(c: Ctx, seconds: int, want: str, attempts: str, timeout: float) -> None:
    start(c)
    _mock_delay(seconds * 1000)
    try:
        t0 = time.time()
        _accept(c, [f"ตอบใน {seconds} วินาที"])
        r = c.wait_results(1, timeout=timeout)[0]
        c.highlight(ROW)
        c.note(f"mock delay {seconds}s → {r['status']} attempts {r['attempts']} after {time.time() - t0:.0f}s")
        expect(r["status"] == want and r["attempts"] == attempts, f"{seconds}s: {r['status']} attempts {r['attempts']}")
    finally:
        _mock_delay(200)


@case("TC-G5-5", "ตอบใน 59 วินาที → สำเร็จครั้งแรก")
def g5_5(c):
    _g5_time(c, 59, "OK", "1", 120)


@case("TC-G5-6", "ตอบใน 61 วินาที → timeout ทุกครั้ง → ERROR · attempts 3")
def g5_6(c):
    _g5_time(c, 61, "ERROR", "3", 260)


@case("TC-G5-7", "ตอบใน 60 วินาที → สำเร็จครั้งแรก (R-04)")
def g5_7(c):
    _g5_time(c, 60, "OK", "1", 120)


@case("TC-G5-8", "คำตอบ HTTP 200 ที่ไม่ใช่ JSON → ลอง 3 ครั้ง → ERROR (R-10)")
def g5_8(c):
    start(c)
    _accept(c, ["[[neg:90]] badjson ส่งช้า", PLAIN])
    rows = {r["item"]: r for r in c.wait_results(2)}
    c.highlight(f"{ROW}[data-item='1']")
    err = _psql("SELECT last_error FROM items WHERE item_no = 1")
    c.note(f"{rows['1']['status']}/{rows['1']['attempts']} · {err} · plain {rows['2']['status']}/{rows['2']['attempts']}")
    expect(rows["1"]["status"] == "ERROR" and rows["1"]["attempts"] == "3" and "แปลงคำตอบไม่ได้" in err, f"{rows['1']['status']}/{rows['1']['attempts']} {err}")
    expect(rows["2"]["status"] == "OK" and rows["2"]["attempts"] == "1", "the plain item changed")


# ---------------------------------------------------------------- G6
def _fill(c: Ctx, p: int) -> None:
    i = 0
    while i < p:
        n = min(30, p - i)
        r = c.submit_api([f"รอคิว {i + j + 1}" for j in range(n)])
        expect(r["status"] == 201, f"fill to {p}: HTTP {r['status']} at {i}")
        i += n


def _pending(c: Ctx) -> int:
    c.login("admin1")
    c.page.goto(f"{BASE}/telemetry")
    c.page.wait_for_selector("[data-testid=telemetry-pending]")
    c.page.wait_for_timeout(1200)
    c.highlight("[data-testid=telemetry-pending]")
    return int(c.page.get_attribute("[data-testid=telemetry-pending]", "data-value"))


def _submit_seen(c: Ctx, lines, urgent=False):
    with c.page.expect_response(lambda r: "/api/batches" in r.url and r.request.method == "POST") as resp:
        kind, msg = c.submit_ui(lines, urgent)
    r = resp.value
    return kind, msg, r.status, r.headers.get("retry-after")


def _count(c: Ctx) -> int:
    return len(c.api("GET", "/api/results")[1]["items"])


@case("TC-G6-1", "P = 199 → รับทุกชุด · telemetry-pending 199")
def g6_1(c):
    start(c, paused=True); _fill(c, 199)
    p = _pending(c)
    c.note(f"pending {p}")
    expect(p == 199, f"telemetry-pending {p}, expected 199")


@case("TC-G6-2", "P + n = 200 → รับ · pending 200")
def g6_2(c):
    start(c, paused=True); _fill(c, 199)
    kind, msg, st, _ = _submit_seen(c, ["รายการที่ 200"])
    expect(kind == "success", f"P+n=200 rejected: HTTP {st} {msg}")
    p = _pending(c)
    c.note(f"{kind} HTTP {st} · pending {p}")
    expect(p == 200, f"telemetry-pending {p}, expected 200")


@case("TC-G6-3", "P + n = 201 → 429 · Retry-After 60 · ไม่มีแถวใหม่")
def g6_3(c):
    start(c, paused=True); _fill(c, 200)
    kind, msg, st, ra = _submit_seen(c, ["รายการที่ 201"])
    n = _count(c)
    c.note(f"{kind} HTTP {st} Retry-After {ra} rows {n}: {msg}")
    expect(st == 429 and kind == "error", f"HTTP {st} {kind}")
    expect(ra == "60" and n == 200, f"Retry-After {ra}, rows {n}")


@case("TC-G6-4", "ที่ P = 200 ส่งด่วน 5 → รับ")
def g6_4(c):
    start(c, paused=True); _fill(c, 200)
    kind, msg, st, _ = _submit_seen(c, texts(5, "ด่วน"), urgent=True)
    c.note(f"{kind} HTTP {st}")
    expect(kind == "success", f"urgent batch rejected at P=200: HTTP {st} {msg}")


def _g6_retry(c: Ctx, tc: str, n: int, want: str, formula: str) -> None:
    start(c, paused=True); _fill(c, 192)
    r = c.submit_api(texts(n, "เกินเพดาน"))
    c.show_check(tc, f"P = 192 · n = {n} · P + n = {192 + n}", [
        (f"POST /api/batches {n} บรรทัด (ปกติ)", f"HTTP {r['status']}", r["status"] == 429),
        (f"Retry-After = {formula} = {want}", f"{r['retryAfter']}", r["retryAfter"] == want)])
    expect(r["status"] == 429 and r["retryAfter"] == want, f"HTTP {r['status']} Retry-After {r['retryAfter']}")


@case("TC-G6-5", "P + n = 209 → 429 · Retry-After 120")
def g6_5(c):
    _g6_retry(c, "TC-G6-5", 17, "120", "max(60, ⌈9 ÷ 8⌉ × 60)")


@case("TC-G6-6", "P + n = 208 → 429 · Retry-After 60")
def g6_6(c):
    _g6_retry(c, "TC-G6-6", 16, "60", "max(60, ⌈8 ÷ 8⌉ × 60)")


# ---------------------------------------------------------------- G8
def _one(c: Ctx, text: str = PLAIN) -> dict:
    start(c)
    return _accept(c, [text], final=True)[0]


def _override_ui(c: Ctx, item_id: str, status: str, reason: str) -> tuple[bool, str]:
    p = c.page
    p.goto(f"{BASE}/results")
    p.locator(f"{ROW}[data-id='{item_id}'] [data-testid=override-open]").click()
    p.wait_for_selector("[data-testid=override-dialog]")
    p.select_option("[data-testid=override-status]", status)
    p.fill("[data-testid=override-reason]", reason)
    p.wait_for_timeout(500)
    p.click("[data-testid=override-submit]")
    p.wait_for_timeout(1300)
    if p.locator("[data-testid=override-error]").count():
        return False, p.inner_text("[data-testid=override-error]").strip()
    return True, ""


def _row(c: Ctx, item_id: str) -> dict:
    c.page.goto(f"{BASE}/results"); c.page.wait_for_timeout(1000)
    c.highlight(f"{ROW}[data-id='{item_id}']")
    return [x for x in c.rows() if x["id"] == item_id][0]


def _g8(c: Ctx, reason: str, length: int, accept: bool) -> dict:
    expect(len(reason.strip()) == length, "test data is wrong")
    it = _one(c)
    c.login("reviewer1")
    ok, err = _override_ui(c, it["id"], "WARN", reason)
    r = _row(c, it["id"])
    c.note(f"reason {length} code points · accepted {ok} {err} · status {r['status']} original {r['original']}")
    if accept:
        expect(ok and r["status"] == "WARN" and r["original"] == "OK", f"not accepted: {err} · {r['status']}/{r['original']}")
    else:
        expect(not ok and r["status"] == "OK", f"accepted a {length}-character reason (status {r['status']})")
    return it


@case("TC-G8-1", "เหตุผล 9 ตัวอักษร → ปฏิเสธ")
def g8_1(c):
    _g8(c, "ลูกค้าประ", 9, False)


@case("TC-G8-2", "เหตุผล 10 ตัวอักษร → รับ · เก็บสถานะเดิม ผู้แก้ และเวลา")
def g8_2(c):
    it = _g8(c, "ลูกค้าประช", 10, True)
    st, body, _ = c.api("GET", f"/api/results/{it['id']}")
    h = ((body.get("overrides") or body.get("history") or [{}]) if isinstance(body, dict) else [{}])[0]
    flat = json.dumps(h, ensure_ascii=False)
    at = next((str(v) for v in h.values() if re.match(r"\d{4}-\d\d-\d\dT", str(v))), "")
    age = time.time() - calendar.timegm(time.strptime(at[:19], "%Y-%m-%dT%H:%M:%S")) if at else 1e9
    checks = [("ผู้แก้", flat[:200], "reviewer1" in flat), ("เวลาที่แก้ (UTC)", at, -5 <= age < 300),
              ("สถานะเดิม → ใหม่", "OK → WARN", '"OK"' in flat and '"WARN"' in flat)]
    c.show_check("TC-G8-2", f"GET /api/results/{it['id']} · ประวัติการแก้", checks)
    c.note(f"history {flat[:200]}")
    expect(st == 200 and all(x[2] for x in checks), f"history HTTP {st}: {flat[:200]}")


@case("TC-G8-3", "เหตุผล 11 ตัวอักษร → รับ")
def g8_3(c):
    _g8(c, "ลูกค้าประชด", 11, True)


@case("TC-G8-4", "เหตุผล 8 ตัวอักษร + ช่องว่างหัวท้าย → ปฏิเสธ")
def g8_4(c):
    _g8(c, "   ประชดค่ะ   ", 8, False)


@case("TC-G8-5", "staff1 → ไม่มีปุ่มแก้ผล · API 403")
def g8_5(c):
    it = _one(c)
    n = c.page.locator("[data-testid=override-open]").count()
    st, _, _ = c.api("POST", f"/api/results/{it['id']}/override", data={"status": "WARN", "reason": "ผู้ส่งงานลองแก้เอง"})
    c.show_check("TC-G8-5", "staff1 แก้ผล", [("ปุ่ม override-open บน /results", f"{n} ปุ่ม", n == 0),
                                             ("POST /api/results/<id>/override", f"HTTP {st}", st == 403)])
    expect(n == 0 and st == 403, f"buttons {n}, HTTP {st}")


@case("TC-G8-6", "admin1 → API แก้ผล 403")
def g8_6(c):
    it = _one(c)
    c.login("admin1")
    st, _, _ = c.api("POST", f"/api/results/{it['id']}/override", data={"status": "WARN", "reason": "ผู้ดูแลลองแก้เอง"})
    c.show_check("TC-G8-6", "admin1 แก้ผล", [("POST /api/results/<id>/override", f"HTTP {st}", st == 403)])
    expect(st == 403, f"HTTP {st}")


@case("TC-G8-7", "กล่องแก้ผลแสดงผลเดิม ALERT · neg · 85")
def g8_7(c):
    it = _one(c, "[[neg:85]] ส่งช้า")
    c.login("reviewer1")
    c.page.goto(f"{BASE}/results")
    c.page.locator(f"{ROW}[data-id='{it['id']}'] [data-testid=override-open]").click()
    got = [c.page.inner_text(f"[data-testid=override-original-{k}]") for k in ("status", "label", "conf")]
    c.highlight("[data-testid=override-original]")
    c.note(f"dialog {got}")
    expect(got == ["ALERT", "neg", "85"], f"dialog shows {got}")


@case("TC-G8-8", "แก้ซ้ำ 2 ครั้ง → สถานะเดิมยังเป็นผลแรกของระบบ")
def g8_8(c):
    it = _one(c)
    c.login("reviewer1")
    for status in ("ALERT", "WARN"):
        ok, err = _override_ui(c, it["id"], status, f"แก้เป็น {status} ตามที่ตรวจ")
        expect(ok, f"override {status}: {err}")
    r = _row(c, it["id"])
    c.note(f"status {r['status']} original {r['original']}")
    expect(r["status"] == "WARN" and r["original"] == "OK", f"{r['status']}/{r['original']}")


# ---------------------------------------------------------------- G9 · G10 · G11
KIND = {"OK": "[[pos:90]] ดีมาก {}", "WARN": "[[q:90]] มีสีดำไหม {}", "ALERT": "[[neg:90]] แย่มาก {}", "INVALID": "ดี", "ERROR": "[[pos:90]] poison {}"}


def _seed(c: Ctx, counts: dict[str, int], user: str = "staff1") -> list[dict]:
    start(c, user)
    lines = [KIND[k].format(i) for k, n in counts.items() for i in range(1, n + 1)]
    for i in range(0, len(lines), 30):
        r = c.submit_api(lines[i:i + 30])
        expect(r["status"] == 201, f"seed: HTTP {r['status']}")
    rows = c.wait_results(len(lines), timeout=120)
    got = Counter(r["status"] for r in rows)
    expect(got == Counter({k: n for k, n in counts.items() if n}), f"seed statuses {dict(got)}")
    return rows


def _report_row(c: Ctx, unit: str = "U1") -> dict:
    c.login("reviewer1")
    c.page.goto(f"{BASE}/report")
    sel = f"[data-testid=report-row][data-unit='{unit}']"
    c.page.wait_for_selector(sel)
    c.page.wait_for_timeout(600)
    c.highlight(sel)
    return c.page.eval_on_selector(sel, "e => ({rate: e.dataset.okRate, alert: e.dataset.alert, total: e.dataset.total, date: e.dataset.date, "
                                        "n: [e.dataset.nOk, e.dataset.nWarn, e.dataset.nAlert, e.dataset.nInvalid, e.dataset.nError].map(Number)})")


def _g9(c: Ctx, counts: dict[str, int], rate: str, alert: str) -> None:
    _seed(c, counts)
    r = _report_row(c)
    c.note(f"U1 ok_rate {r['rate']} · alert {r['alert']} · total {r['total']} · {r['n']}")
    expect(r["rate"] == rate and r["alert"] == alert, f"ok_rate {r['rate']} {r['alert']}, expected {rate} {alert}")
    expect(r["total"] == str(sum(counts.values())), f"data-total {r['total']}")
    expect(r["n"] == [counts.get(k, 0) for k in KIND], f"counts {r['n']}")


for _tc, _counts, _rate, _alert in [
    ("TC-G9-1", {"OK": 3, "WARN": 2}, "60.0", "none"), ("TC-G9-2", {"OK": 82, "WARN": 55}, "59.9", "red"),
    ("TC-G9-3", {"OK": 83, "WARN": 55}, "60.1", "none"), ("TC-G9-4", {"OK": 1, "WARN": 15}, "6.3", "red"),
    ("TC-G9-5", {"INVALID": 2, "ERROR": 1}, "NA", "none"),
    ("TC-G9-6", {"OK": 3, "WARN": 1, "ALERT": 1, "INVALID": 4, "ERROR": 1}, "60.0", "none"),
]:
    case(_tc, " · ".join(f"{k} {n}" for k, n in _counts.items()) + f" → {_rate} · {_alert}")(
        lambda c, a=_counts, b=_rate, d=_alert: _g9(c, a, b, d))


@case("TC-G9-7", "แก้ OK 1 รายการเป็น WARN → 40.0 · แดง")
def g9_7(c):
    rows = _seed(c, {"OK": 3, "WARN": 2})
    c.login("reviewer1")
    ok, err = _override_ui(c, next(r["id"] for r in rows if r["status"] == "OK"), "WARN", "อ่านแล้วเป็นคำถามมากกว่า")
    expect(ok, f"override failed: {err}")
    r = _report_row(c)
    c.note(f"after override U1 ok_rate {r['rate']} · alert {r['alert']}")
    expect(r["rate"] == "40.0" and r["alert"] == "red", f"ok_rate {r['rate']} alert {r['alert']}")


@case("TC-G9-8", "U2 ไม่ส่ง → total 0 · NA · ไม่แดง")
def g9_8(c):
    start(c, "reviewer1")
    r = _report_row(c, "U2")
    c.note(f"U2 {r}")
    expect(r["total"] == "0" and r["rate"] == "NA" and r["alert"] == "none", f"U2 {r}")


@case("TC-G9-9", "วันของรายการตามเวลาไทย: 16:59:59Z · 17:00:00Z · 17:00:01Z")
def g9_9(c):
    js = ("import {dayOf} from './lib/rules.ts'; console.log(JSON.stringify(['2026-12-19T16:59:59Z','2026-12-19T17:00:00Z',"
          "'2026-12-19T17:00:01Z'].map(x => String(dayOf(new Date(x))))))")
    r = subprocess.run(["node", "--input-type=module", "-e", js], cwd=APP_DIR / "web", capture_output=True, text=True)
    got = json.loads(r.stdout or "[]")
    want = ["2026-12-19", "2026-12-20", "2026-12-20"]
    c.show_check("TC-G9-9", "dayOf() ในโค้ดของเว็บ", [(a, str(b), b == w) for a, b, w in zip(
        ("2026-12-19T16:59:59Z", "2026-12-19T17:00:00Z", "2026-12-19T17:00:01Z"), got or ["-"] * 3, want)])
    expect(got == want, f"{got} {r.stderr[-200:]}")


@case("TC-G11-1", "ดาวน์โหลด CSV → หัวคอลัมน์และแถว U1 ตรงกับรายงาน")
def g11_1(c):
    _seed(c, {"OK": 3, "WARN": 1, "ALERT": 1, "INVALID": 4, "ERROR": 1})
    r = _report_row(c)
    with c.page.expect_download() as dl:
        c.page.click("[data-testid=report-export-csv]")
    lines = [x.strip() for x in open(dl.value.path(), encoding="utf-8-sig").read().strip().splitlines()]
    head, want = "date,unit,total,ok,warn,alert,invalid,error,ok_rate", f"{r['date']},U1,10,3,1,1,4,1,60.0"
    c.show_check("TC-G11-1", dl.value.suggested_filename, [("บรรทัดหัว", lines[0], lines[0] == head),
                 (f"แถว U1 = {want}", next((x for x in lines if ",U1," in x), "(ไม่มี)"), want in lines)])
    expect(lines[0] == head and want in lines, f"csv {lines}")


@case("TC-REP-1", "เลือกวันอื่น → ไม่มีรายการของวันนี้ · วันที่ผิดรูปแบบ → 400")
def rep_1(c):
    _seed(c, {"OK": 1})
    r = _report_row(c)
    today = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 7 * 3600))
    c.page.fill("[data-testid=report-date]", "2026-01-01")
    c.page.wait_for_timeout(1500)
    other = c.page.get_attribute("[data-testid=report-row][data-unit='U1']", "data-total")
    codes = {d: c.api("GET", f"/api/report?date={d}")[0] for d in ("2026-02-30", "abc")}
    c.note(f"default {r['date']} total {r['total']} · 2026-01-01 total {other} · {codes}")
    expect(r["date"] == today and r["total"] == "1", f"default date {r['date']} total {r['total']}")
    expect(other == "0" and set(codes.values()) == {400}, f"other day {other} · {codes}")


# ---------------------------------------------------------------- G12 · login
def _blocked(c: Ctx, path: str) -> tuple[str, str, bool]:
    resp = c.page.goto(f"{BASE}{path}")
    c.page.wait_for_timeout(600)
    st = resp.status if resp else 0
    return f"เปิด {path}", f"HTTP {st} · {c.page.url.replace(BASE, '')}", st == 403 or not c.page.url.rstrip("/").endswith(path)


def _api_denied(c: Ctx, path: str) -> tuple[str, str, bool]:
    st = c.api("GET", path)[0]
    return f"GET {path}", f"HTTP {st}", st in (401, 403)


def _acl(c: Ctx, tc: str, title: str, checks: list[tuple[str, str, bool]]) -> None:
    c.show_check(tc, title, checks)
    c.note(" · ".join(f"{a}: {b}" for a, b, _ in checks))
    expect(all(ok for *_, ok in checks), f"{[x[:2] for x in checks if not x[2]]}")


@case("TC-G12-1", "staff2 ไม่เห็นผลของ U1 ทั้งในหน้าและ API รายการเดี่ยว")
def g12_1(c):
    it = _one(c, "[[pos:90]] ทีมหนึ่ง")
    c.login("staff2")
    c.page.goto(f"{BASE}/results"); c.page.wait_for_timeout(1500)
    n = len(c.rows())
    st = c.api("GET", f"/api/results/{it['id']}")[0]
    c.note(f"staff2 rows {n} · GET U1 item HTTP {st}")
    expect(n == 0 and st in (403, 404), f"rows {n}, HTTP {st}")


@case("TC-G12-2", "admin1 เปิด /submit และเรียก API ส่งชุด → ถูกกัน")
def g12_2(c):
    start(c, "admin1")
    b = _blocked(c, "/submit")
    st = c.submit_api(["ส่งโดยผู้ดูแล"])["status"]
    _acl(c, "TC-G12-2", "admin1 ส่งงาน", [b, ("POST /api/batches", f"HTTP {st}", st in (401, 403))])


@case("TC-G12-3", "admin1 เห็น /telemetry · ไม่มีข้อความลูกค้า")
def g12_3(c):
    secret = "ข้อความลับของทีมหนึ่ง"
    _one(c, f"[[pos:90]] {secret}")
    c.login("admin1")
    c.page.goto(f"{BASE}/telemetry"); c.page.wait_for_timeout(1500)
    c.highlight("[data-testid=upstream-row]")
    n = c.page.locator("[data-testid=upstream-row]").count()
    page_leak, api_leak = secret in c.page.content(), secret in json.dumps(c.api("GET", "/api/telemetry")[1], ensure_ascii=False)
    c.note(f"upstream rows {n} · text in page {page_leak} · in API {api_leak}")
    expect(n >= 1 and not page_leak and not api_leak, f"rows {n} leak {page_leak}/{api_leak}")


@case("TC-G12-4", "staff1 เปิด /telemetry และ /report → ถูกกัน")
def g12_4(c):
    start(c)
    _acl(c, "TC-G12-4", "staff1 เปิดหน้าที่ไม่มีสิทธิ์", [_blocked(c, "/telemetry"), _blocked(c, "/report"),
         _api_denied(c, "/api/telemetry"), _api_denied(c, "/api/report"), _api_denied(c, "/api/report/csv")])


@case("TC-G12-5", "reviewer1 เห็นทั้ง U1 และ U2 · ส่งงานไม่ได้")
def g12_5(c):
    start(c)
    c.submit_api(["[[pos:90]] ทีมหนึ่ง"])
    c.login("staff2"); c.submit_api(["[[pos:90]] ทีมสอง"])
    c.login("reviewer1")
    units = sorted({r["unit"] for r in c.wait_results(2)})
    c.page.wait_for_timeout(1000)
    st = c.submit_api(["ส่งโดยผู้ตรวจทาน"])["status"]
    c.note(f"units {units} · POST /api/batches HTTP {st}")
    expect(units == ["U1", "U2"] and st == 403, f"units {units}, HTTP {st}")


@case("TC-G12-6", "ไม่ล็อกอิน เปิด /results → /login · API 401")
def g12_6(c):
    c.page.goto(f"{BASE}/results"); c.page.wait_for_timeout(1200)
    url, st = c.page.url, c.api("GET", "/api/results")[0]
    c.note(f"url {url} · API HTTP {st}")
    expect("/login" in url and st == 401, f"url {url}, HTTP {st}")


@case("TC-G12-7", "admin1 เปิด /results และ /report → ถูกกัน")
def g12_7(c):
    start(c, "admin1")
    _acl(c, "TC-G12-7", "admin1 เปิดหน้าที่มีข้อความลูกค้า", [_blocked(c, "/results"), _blocked(c, "/report"),
         _api_denied(c, "/api/results"), _api_denied(c, "/api/report")])


HOME = {"staff1": "/submit", "staff2": "/submit", "reviewer1": "/results", "admin1": "/telemetry"}


@case("TC-AUTH-1", "ล็อกอิน 4 บัญชี → หน้าแรกตามบทบาท · ออกจากระบบได้")
def auth_1(c):
    seen = []
    for u, home in HOME.items():
        c.login(u, via_ui=True)
        who, path = c.page.inner_text("[data-testid=current-user]"), c.page.url.replace(BASE, "")
        seen.append(f"{u} → {path} ({who})")
        expect(path.startswith(home) and u in who, f"{u}: landed {path}, current-user {who}")
        c.page.wait_for_timeout(500)
        c.page.click("[data-testid=logout]")
        c.page.wait_for_url("**/login**", timeout=10000)
        c.user = None
    c.note(" · ".join(seen))


@case("TC-AUTH-2", "รหัสผ่านผิด → login-error · ไม่มี session")
def auth_2(c):
    c.page.goto(f"{BASE}/login")
    c.page.fill("[data-testid=login-username]", "staff1")
    c.page.fill("[data-testid=login-password]", "wrong-password")
    c.page.click("[data-testid=login-submit]")
    c.page.wait_for_selector("[data-testid=login-error]", timeout=10000)
    c.page.wait_for_timeout(1000)
    has = any(k["name"] == "voc_session" for k in c.context.cookies())
    st = c.api("GET", "/api/auth/me")[0]
    c.note(f"url {c.page.url} · session cookie {has} · /api/auth/me HTTP {st}")
    expect("/login" in c.page.url and not has and st == 401, f"cookie {has}, /api/auth/me {st}")


# ---------------------------------------------------------------- system
def _upstreams(c: Ctx) -> list[dict]:
    c.login("admin1")
    c.page.goto(f"{BASE}/telemetry")
    c.page.wait_for_timeout(2000)
    c.highlight("[data-testid=upstream-row]")
    return c.page.eval_on_selector_all("[data-testid=upstream-row]",
                                       "els => els.map(e => ({up: e.dataset.upstream, state: e.dataset.state, count: +e.dataset.count}))")


@case("TC-UP-1", "30 บรรทัด → ทั้ง 2 upstream รับงาน")
def up_1(c):
    log = LOG_DIR / "nginx_access.log"
    before = log.stat().st_size if log.exists() else 0
    start(c)
    _accept(c, texts(30), final=True)
    ups = _upstreams(c)
    with log.open("rb") as f:
        f.seek(before)
        addrs = Counter(ln.split("|")[2] for ln in f.read().decode("utf-8", "replace").splitlines() if "/v1/chat/completions" in ln)
    c.note(f"upstream rows {ups} · nginx_access.log {dict(addrs)}")
    expect(len(ups) == 2 and all(u["count"] > 0 for u in ups) and sum(u["count"] for u in ups) == 30, f"upstream rows {ups}")
    expect({u["up"]: u["count"] for u in ups} == dict(addrs), f"log {dict(addrs)} vs telemetry {ups}")


@case("TC-UP-2", "หยุด mock-ai-1 → 20 รายการไม่ ERROR · upstream-row down 1 แถว")
def up_2(c):
    start(c)
    _accept(c, texts(10, "ก่อนหยุด"), final=True)
    stop = compose("stop", "-t", "1", "mock-ai-1")
    try:
        expect(stop.returncode == 0, f"compose stop: {stop.stderr[-200:]}")
        c.page.wait_for_timeout(10000)
        kind, msg = c.submit_ui(texts(20, "หลังหยุด"))
        expect(kind == "success", msg)
        bad = [r for r in c.wait_results(30, timeout=120) if r["status"] == "ERROR"]
        ups = _upstreams(c)
        c.note(f"ERROR {len(bad)} / 30 · upstreams {ups}")
        expect(not bad, f"{len(bad)} ERROR items")
        expect(sorted(u["state"] for u in ups) == ["down", "up"], f"upstreams {ups}")
    finally:
        compose("start", "mock-ai-1")
        time.sleep(11)


@case("TC-UP-3", "upstream ล่มทั้งคู่แล้วกลับมา → ERROR ครั้งที่ 3 · งานใหม่สำเร็จ · ไม่มีแถวชื่อกลุ่ม (F4)")
def up_3(c):
    start(c)
    stop = compose("stop", "-t", "1", "mock-ai-0", "mock-ai-1")
    try:
        expect(stop.returncode == 0, f"compose stop: {stop.stderr[-200:]}")
        r = _accept(c, ["ส่งตอนล่ม"], final=True, timeout=90)[0]
        c.note(f"all down: {r['status']} attempts {r['attempts']}")
        expect(r["status"] == "ERROR" and r["attempts"] == "3", f"all down: {r['status']}/{r['attempts']}")
    finally:
        compose("start", "mock-ai-0", "mock-ai-1")
    time.sleep(12)  # NGINX keeps a failed server out for fail_timeout=10s
    kind, msg = c.submit_ui(texts(6, "กลับมาแล้ว"))
    expect(kind == "success", msg)
    rows = c.wait_results(7)
    ups = _upstreams(c)
    c.note(f"after restart {dict(Counter(r['status'] for r in rows))} · {ups}")
    expect(sum(r["status"] == "OK" for r in rows) == 6, f"after restart: {[r['status'] for r in rows]}")
    expect(len(ups) == 2 and all(re.fullmatch(r"[^\s:]+:\d+", u["up"]) and u["state"] == "up" for u in ups), f"{ups}")


@case("TC-KEY-1", "NGINX ไม่มี Authorization หรือ key ผิด → 401")
def key_1(c):
    body = {"model": "voc", "messages": [{"role": "user", "content": "ทดสอบ"}]}
    a = c.context.request.post(f"{NGINX}/v1/chat/completions", data=body).status
    b = c.context.request.post(f"{NGINX}/v1/chat/completions", data=body, headers={"Authorization": "Bearer wrong-key"}).status
    _acl(c, "TC-KEY-1", "NGINX API key", [("ไม่มี Authorization", f"HTTP {a}", a == 401), ("key ผิด", f"HTTP {b}", b == 401)])


@case("TC-STAMP-1", "build-stamp ครบทุกหน้า · รูปบนหน้าโหลดได้ทุกรูป (F11)")
def stamp_1(c):
    pages = {"": ["/login"], "staff1": ["/submit", "/results"], "reviewer1": ["/report"], "admin1": ["/telemetry"]}
    for u, paths in pages.items():
        if u:
            c.login(u)
        for p in paths:
            c.page.goto(f"{BASE}{p}")
            c.highlight("[data-testid=build-stamp]")
            s = c.page.inner_text("[data-testid=build-stamp]")
            commit = c.page.get_attribute("[data-testid=build-stamp]", "data-commit") or ""
            c.note(f"{p}: {s}")
            expect("hw-1b-m8nn37" in s and "AI_MODE=mock" in s and re.search(r"\d\d:\d\d:\d\dZ", s) is not None
                   and re.fullmatch(r"[0-9a-f]{7}", commit) is not None and f"commit {commit}" in s, f"{p}: build-stamp '{s}'")
            broken = c.page.eval_on_selector_all("img", "els => els.filter(e => !e.naturalWidth).map(e => e.src)")
            expect(not broken, f"{p}: broken images {broken}")


@case("TC-TEL-1", "พัก Dispatcher มีปกติ 7 + ด่วน 2 → telemetry-pending 7")
def tel_1(c):
    start(c, paused=True)
    c.submit_api(texts(7)); c.submit_api(texts(2, "ด่วน"), urgent=True)
    p = _pending(c)
    paused = c.page.get_attribute("[data-testid=telemetry-dispatcher]", "data-paused")
    c.note(f"pending {p} · paused {paused}")
    expect(p == 7 and paused == "true", f"telemetry-pending {p} paused {paused}")


@case("TC-API-1", "POST /api/test/reset และ /api/test/dispatcher ไม่มี key หรือ key ผิด → 403 ทั้ง 4 แบบ · ข้อมูลไม่ถูกลบ · ไม่ถูกพัก")
def api_1(c):
    _one(c)
    bad = {"X-Test-Key": "wrong-key"}
    codes = [("reset ไม่มี key", c.api("POST", "/api/test/reset")[0]), ("reset key ผิด", c.api("POST", "/api/test/reset", headers=bad)[0]),
             ("dispatcher ไม่มี key", c.api("POST", "/api/test/dispatcher", data={"paused": True})[0]),
             ("dispatcher key ผิด", c.api("POST", "/api/test/dispatcher", data={"paused": True}, headers=bad)[0])]
    n = _count(c)
    d = c.api("GET", "/api/test/dispatcher", headers={"X-Test-Key": TEST_KEY})[1]
    _acl(c, "TC-API-1", "API ทดสอบ", [(a, f"HTTP {s}", s == 403) for a, s in codes] + [
        ("รายการยังอยู่", f"{n} แถว", n == 1), ("Dispatcher ยังไม่ถูกพัก", f"paused={d.get('paused')}", d.get("paused") is False)])


@case("TC-API-2", "reset 20 ครั้งระหว่างประมวลผล → 200 ทุกครั้ง (deadlock)")
def api_2(c):
    start(c)
    codes = []
    for _ in range(20):
        c.submit_api(texts(30))
        codes.append(c.api("POST", "/api/test/reset", headers={"X-Test-Key": TEST_KEY})[0])
    c.show_check("TC-API-2", "POST /api/test/reset ระหว่างมีงาน", [("20 ครั้ง", str(dict(Counter(codes))), set(codes) == {200})])
    expect(set(codes) == {200}, f"{Counter(codes)}")


@case("TC-HEALTH-1", "GET /api/health → 200 {\"status\":\"ok\"}")
def health_1(c):
    st, body, _ = c.api("GET", "/api/health")
    c.show_check("TC-HEALTH-1", "/api/health", [("GET /api/health", f"HTTP {st} {body}", st == 200 and body == {"status": "ok"})])
    expect(st == 200 and body == {"status": "ok"}, f"HTTP {st} {body}")


@case("TC-FILE-1", "หน้า /submit ไม่มีช่องไฟล์ · POST ไฟล์แบบ multipart → 400 ไม่มีแถว (R-06)")
def file_1(c):
    start(c)
    c.page.goto(f"{BASE}/submit")
    inputs = c.page.locator("input[type=file]").count()
    f = {"name": "a.txt", "mimeType": "text/plain", "buffer": "ส่งช้า\nใช้ได้".encode("utf-8")}
    codes = {k: c.context.request.post(f"{BASE}/api/batches", multipart={k: f}).status for k in ("file", "text")}
    n = _count(c)
    _acl(c, "TC-FILE-1", "ระบบรับเฉพาะข้อความ", [("input[type=file] ใน /submit", str(inputs), inputs == 0)] +
         [(f"POST ไฟล์ในช่อง {k}", f"HTTP {s}", s == 400) for k, s in codes.items()] + [("แถวใหม่", str(n), n == 0)])


@case("TC-OUTBOX-1", "พัก Dispatcher → ส่ง 3 → ใน PostgreSQL เป็น QUEUED ลำดับ 1–3 · เริ่มเว็บใหม่แล้วยังครบ · เปิดแล้วเสร็จ (R-08)")
def outbox_1(c):
    q = "SELECT string_agg(item_no || ':' || state || ':' || attempts, ',' ORDER BY item_no) FROM items"
    want = "1:QUEUED:0,2:QUEUED:0,3:QUEUED:0"
    start(c, paused=True)
    _accept(c, texts(3))
    before = _psql(q)
    r = compose("restart", "-t", "2", "web")
    expect(r.returncode == 0, f"restart: {r.stderr[-200:]}")
    for _ in range(40):
        try:
            if c.api("GET", "/api/health")[0] == 200:
                break
        except Exception:
            pass
        time.sleep(1)
    after = _psql(q)
    c.login("staff1")
    c.pause(False)
    rows = c.wait_results(3)
    c.page.wait_for_timeout(800)
    c.note(f"before restart {before} · after {after} · then {[r['status'] for r in rows]}")
    expect(before == want and after == want, f"outbox {before} / {after}")
    expect([r["status"] for r in rows] == ["OK"] * 3 and {r["attempts"] for r in rows} == {"1"}, "items not finished once")


@case("TC-DISP-1", "Dispatcher 2 ตัวทำงานพร้อมกัน 150 รายการ → ไม่ซ้ำ ไม่ตกหล่น · seq 1–150 (R-09)")
def disp_1(c):
    start(c, paused=True)
    for b in range(5):
        r = c.submit_api(texts(30, f"ชุด {b} ข้อ"))
        expect(r["status"] == 201, f"batch {b}: HTTP {r['status']}")
    log = LOG_DIR / "nginx_access.log"
    second = compose("run", "-d", "--no-deps", "web")
    expect(second.returncode == 0, f"second dispatcher: {second.stderr[-200:]}")
    cid = second.stdout.strip().splitlines()[-1]
    try:
        for _ in range(40):
            if int(_psql("SELECT count(DISTINCT client_addr) FROM pg_stat_activity WHERE datname = 'voc' AND client_addr IS NOT NULL AND application_name NOT LIKE 'psql%'")) >= 2:
                break
            time.sleep(0.5)
        time.sleep(3)
        before = log.stat().st_size if log.exists() else 0
        c.page.goto(f"{BASE}/results")
        sql = "SELECT count(*) FROM items WHERE state = 'PROCESSING'; SELECT pg_sleep(0.05);" * 60
        probe = subprocess.Popen(["docker", "compose", *COMPOSE, "exec", "-T", "db", "psql", "-U", "voc", "-At", "-c", sql],
                                 cwd=APP_DIR, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        time.sleep(0.7)
        c.pause(False)
        c.wait_results(150, timeout=60)
        busy = max(int(x) for x in probe.communicate(timeout=30)[0].split() if x.isdigit())
    finally:
        subprocess.run(["docker", "rm", "-f", cid], capture_output=True)
    time.sleep(1.5)
    with log.open("rb") as f:
        f.seek(before)
        calls = sum("/v1/chat/completions" in ln for ln in f.read().decode("utf-8", "replace").splitlines())
    seqs = _psql("SELECT count(DISTINCT seq) || ',' || min(seq) || ',' || max(seq) || ',' || max(attempts) || ',' || count(*) FILTER (WHERE status = 'OK') FROM items")
    c.note(f"distinct seq,min,max,max attempts,OK = {seqs} · most items in progress {busy} (one dispatcher: 8) · NGINX requests {calls}")
    expect(seqs == "150,1,150,1,150", seqs)
    expect(calls == 150, f"{calls} requests for 150 items")
    expect(busy > 8, f"at most {busy} in progress: the second dispatcher did not take work")


@case("TC-RES-1", "ทุกแถวมีข้อมูลครบ · รายการใหม่อยู่บน")
def res_1(c):
    start(c)
    c.submit_api(["[[pos:90]] ดีมาก", "[[q:90]] มีสีดำไหม"])
    c.submit_api(["[[neg:90]] แย่มาก", "ดี"])
    rows = c.wait_results(4)
    c.page.wait_for_timeout(1200)
    c.highlight("[data-testid=results-summary]")
    batches = [int(r["batch"]) for r in rows]
    c.note(f"{[(r['batch'], r['item'], r['status'], r['label'], r['conf']) for r in rows]}")
    expect(batches == sorted(batches, reverse=True), f"batch order {batches}")
    expect(Counter(r["status"] for r in rows) == Counter(["OK", "WARN", "ALERT", "INVALID"]), "statuses")
    expect(all(r["requestId"] and r["upstream"] and r["seq"] and r["original"] for r in rows), "a row misses request_id, upstream, seq or original")
    ids = {r["requestId"] for r in rows}
    log = (LOG_DIR / "nginx_access.log").read_text(encoding="utf-8", errors="replace")
    expect(len(ids) == 4 and all(i in log for i in ids), "request_id not in nginx_access.log")


@case("TC-RES-2", "300 รายการแสดงครบในหน้าเดียว")
def res_2(c):
    start(c)
    for b in range(10):
        r = c.submit_api(texts(30, f"ชุด {b}"))
        expect(r["status"] == 201, f"batch {b}: HTTP {r['status']}")
        if b >= 4:  # stay under the G6 cap of 200 queued items
            c.wait_results(30 * (b + 1) - 90, timeout=60, final=False)
            end = time.time() + 60
            while time.time() < end and sum(x["status"] not in ("OK",) for x in c.rows()) > 100:
                c.page.wait_for_timeout(300)
    c.wait_results(300, timeout=60)
    c.page.goto(f"{BASE}/results"); c.page.wait_for_timeout(1500)
    n = len(c.rows())
    c.page.evaluate("window.scrollTo(0, document.body.scrollHeight)"); c.page.wait_for_timeout(1200)
    c.note(f"rows on one page {n}")
    expect(n == 300, f"rows {n}")


@case("TC-XSS-1", "ข้อความที่เป็น HTML → แสดงเป็นข้อความ ไม่รัน")
def xss_1(c):
    start(c)
    dialogs = []
    c.page.on("dialog", lambda d: (dialogs.append(d.message), d.dismiss()))
    evil = ["<script>alert(1)</script>", "<img src=x onerror=alert(2)>"]
    rows = _accept(c, evil, final=True)
    c.page.wait_for_timeout(1200)
    tags = c.page.locator("table script, table img").count()
    c.note(f"dialogs {dialogs} · tags in table {tags} · {[r['text'] for r in rows]}")
    expect(not dialogs and tags == 0 and sorted(r["text"] for r in rows) == sorted(evil), f"dialogs {dialogs} tags {tags}")


@case("TC-DUP-1", "กดส่ง 3 ครั้งติดกัน → ได้ 1 ชุด (F1)")
def dup_1(c):
    start(c)
    p = c.page
    p.goto(f"{BASE}/submit")
    p.fill("[data-testid=submit-text]", "กดส่งซ้ำ")
    p.evaluate("() => { const b = document.querySelector('[data-testid=submit-send]'); b.click(); b.click(); b.click(); }")
    p.wait_for_url("**/results", timeout=15000)
    p.wait_for_timeout(2500)
    n = len(c.rows())
    c.note(f"rows {n}")
    expect(n == 1, f"{n} rows after 3 quick clicks")


# ---------------------------------------------------------------- repository and GPU evidence
REPO = APP_DIR.parents[1]


def _git(*args: str, text: bool = True):
    return subprocess.run(["git", *args], cwd=REPO, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=text,
                          encoding="utf-8" if text else None).stdout


@case("TC-GIT-1", "ไฟล์โค้ดของเว็บทุกไฟล์อยู่ใน git (F7)")
def git_1(c):
    lost = [x for x in _git("ls-files", "-o", "-i", "--exclude-standard", "hw/app").splitlines()
            if re.search(r"\.(tsx?|mjs|js|py|sql|css|conf|ya?ml|json|sh)$", x) and "node_modules" not in x and ".next" not in x]
    need = ["hw/app/.env.example", "hw/app/docker-compose.yml", "hw/app/web/app/results/page.tsx", "hw/app/web/app/api/results/route.ts"]
    have = set(_git("ls-files", "hw/app").splitlines())
    miss = [x for x in need if x not in have]
    _acl(c, "TC-GIT-1", "ไฟล์ที่ .gitignore ตัดออก", [("ไฟล์โค้ดใน hw/app ที่ถูก ignore", str(lost or "ไม่มี"), not lost),
                                                    ("ไฟล์ที่เว็บต้องใช้แต่ไม่อยู่ใน git", str(miss or "ไม่มี"), not miss)])


def _secret_values() -> dict[str, str]:
    """Secret values that must never be in git: read locally, never printed."""
    out = {}
    for f in (Path(r"D:/AI Coding/cwn-id1-kit/track-b/ai_api_key.env"), Path(r"D:/AI Coding/Teaching_CWN2026/03_week03/01_VastAi_Skill/.env")):
        for line in f.read_text(encoding="utf-8", errors="ignore").splitlines() if f.exists() else []:
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                v = v.strip().strip('"').strip("'")
                if len(v) >= 16:
                    out[k.strip()] = v
    return out


@case("TC-SEC-1", "ไม่มี API key / token ใน git ทุก branch ทุก commit (NFR-07)")
def sec_1(c):
    _git("fetch", "-q", "origin")
    refs = _git("for-each-ref", "--format=%(refname:short)", "refs/heads", "refs/remotes").split()
    log = _git("log", "--all", "-p", "--no-color", "--no-ext-diff", "--text", text=False)
    secrets = _secret_values()
    hits = {k: log.count(v.encode()) for k, v in secrets.items()}
    _acl(c, "TC-SEC-1", "git log --all -p (ไม่แสดงค่า key)", [
        (f"ค้น {len(secrets)} ค่า ใน {_git('rev-list', '--all', '--count').strip()} commit", ", ".join(refs)[:160], bool(secrets))]
        + [(k, f"พบ {n} ครั้ง", n == 0) for k, n in sorted(hits.items())])


@case("TC-GPU-1", "หลักฐานโหมด GPU: 200 คำขอ · 2 replica พอร์ต 8001/8002 + LoRA · request_id ตรงกับ NGINX · ค่าคำขอตาม FR-06 (R-11)")
def gpu_1(c):
    q = APP_DIR.parent / "results"
    pred = [json.loads(x) for x in (q / "quality" / "predictions.jsonl").read_text(encoding="utf-8").splitlines()]
    log = {}
    for x in (q / "serving" / "nginx_access.log").read_text(encoding="utf-8").splitlines():
        a = x.split("|", 3)
        log[a[0]] = a[2]
    ups = Counter(r["x_upstream"] for r in pred)
    conf = (q / "serving" / "nginx.conf").read_text(encoding="utf-8")
    same = sum(log.get(r["request_id"]) == r["x_upstream"] for r in pred)
    args = [re.search(r"non-default args: (.*)", (q / "serving" / f"vllm_gpu{g}.log").read_text(encoding="utf-8", errors="replace"))[1] for g in (0, 1)]
    lora = [f"'port': {8001 + g}" in a and "LoRAModulePath(name='voc'" in a and "'model': 'Qwen/Qwen3-4B-Instruct-2507'" in a for g, a in enumerate(args)]
    src = (APP_DIR / "web" / "lib" / "dispatcher.ts").read_text(encoding="utf-8")
    prompt = (q / "train" / "prompt.md").read_text(encoding="utf-8").strip()
    used = "".join(m[1] for m in re.findall(r"(['\"])(.*?)\1(?= \+|;)", src.split("DEFAULT_SYSTEM_PROMPT =", 1)[1].split(";\n", 1)[0] + ";"))
    body = [k for k in ("temperature: 0,", "max_tokens: 16,", "logprobs: true,", "top_logprobs: 1,") if k in src]
    _acl(c, "TC-GPU-1", "ไฟล์จากเครื่องเช่าใน hw/results", [
        ("คำขอใน predictions.jsonl", str(len(pred)), len(pred) == 200),
        ("แบ่งงานต่อ replica (≥ 20%)", str(dict(ups)), len(ups) == 2 and min(ups.values()) >= 40),
        ("request_id และ upstream ตรงกับ nginx_access.log", f"{same} / 200", same == 200),
        ("nginx.conf", "least_conn · proxy_buffering off · X-Upstream", all(k in conf for k in ("least_conn", "proxy_buffering off", "X-Upstream", "server 127.0.0.1:8001", "server 127.0.0.1:8002"))),
        ("vllm_gpu0.log · vllm_gpu1.log", "Qwen3-4B-Instruct-2507 + LoRA voc · พอร์ต 8001 · 8002", all(lora)),
        ("ค่าคำขอใน dispatcher.ts", " ".join(body), len(body) == 4),
        ("system prompt = results/train/prompt.md", f"{len(prompt)} ตัวอักษร", prompt == used)])
