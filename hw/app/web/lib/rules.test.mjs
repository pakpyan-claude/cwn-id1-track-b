// Unit test ของ web/lib/rules.ts · ตาม hw/docs/TEST-DATA.md หัวข้อ 1 · 2 · 10 (+ G4 · G6 · G8 · G9 · G11 · G12)
// รัน: node --test web/lib/rules.test.mjs   (Node ≥ 22.18 · ไม่ต้องติดตั้งแพ็กเกจ)
import { test, describe, beforeEach, afterEach } from "node:test";
import assert from "node:assert/strict";
import * as R from "./rules.ts";

const savedEnv = { BUG_MODE: process.env.BUG_MODE, AI_MODE: process.env.AI_MODE };
function setBug(v) {
  if (v === undefined) delete process.env.BUG_MODE;
  else process.env.BUG_MODE = v;
}
beforeEach(() => {
  setBug("0");
  process.env.AI_MODE = "mock";
});
afterEach(() => {
  setBug(savedEnv.BUG_MODE);
  if (savedEnv.AI_MODE === undefined) delete process.env.AI_MODE;
  else process.env.AI_MODE = savedEnv.AI_MODE;
});

// ── mock-ai จำลองตาม DESIGN §5: อ่านส่วนนำ · ไม่มี = neu 90 · logprob = ln((conf + 0.5) / 100) · conf 100 → 0
function mockCompletion(line) {
  const p = R.parseMockPrefix(R.modelTextOf(line)) ?? { ...R.MOCK_DEFAULT_ANSWER };
  const conf = p.conf_pct;
  const lp = conf >= 100 ? 0 : Math.log((conf + 0.5) / 100);
  const content = `{"label": "${p.label}"}`;
  return {
    choices: [{
      message: { role: "assistant", content },
      logprobs: { content: [
        { token: '{"', logprob: -0.0001 },
        { token: "label", logprob: 0 },
        { token: '":', logprob: 0 },
        { token: ' "', logprob: -0.0002 },
        { token: p.label, logprob: lp },
        { token: '"}', logprob: 0 },
      ] },
      finish_reason: "stop",
    }],
    usage: { completion_tokens: 6 },
  };
}

/** บรรทัด → (mock) → parseCompletion → statusOf(answer, L) */
function endToEnd(line) {
  const r = R.parseCompletion(mockCompletion(line));
  assert.ok(r.ok, `แปลงคำตอบไม่ได้: ${line}`);
  const L = R.lengthL(line);
  return { answer: r.answer, L, status: R.statusOf(r.answer, L) };
}

// ───────────── หัวข้อ 1 · R1–R4 และ G7 ─────────────
const SECTION1 = [
  ["TC-R1-1", "[[neg:79]] ส่งช้า", "neg", 79, 6, "WARN"],
  ["TC-R1-2", "[[neg:80]] ส่งช้า", "neg", 80, 6, "ALERT"],
  ["TC-R1-3", "[[neg:81]] ส่งช้า", "neg", 81, 6, "ALERT"],
  ["TC-R2-1", "[[q:10]] มีสีดำไหม", "q", 10, 9, "WARN"],
  ["TC-R2-2", "[[q:99]] มีสีดำไหม", "q", 99, 9, "WARN"],
  ["TC-R3-1", "[[pos:49]] ใช้ได้", "pos", 49, 6, "WARN"],
  ["TC-R3-2", "[[pos:50]] ใช้ได้", "pos", 50, 6, "OK"],
  ["TC-R3-3", "[[pos:51]] ใช้ได้", "pos", 51, 6, "OK"],
  ["TC-R3-4", "[[neu:49]] ใช้ได้", "neu", 49, 6, "WARN"],
  ["TC-R3-5", "[[neu:50]] ใช้ได้", "neu", 50, 6, "OK"],
  ["TC-R3-6", "[[neu:51]] ใช้ได้", "neu", 51, 6, "OK"],
  ["TC-R4-1", "ดี", "neu", 90, 2, "INVALID"],
  ["TC-R4-2", "ดีๆ", "neu", 90, 3, "OK"],
  ["TC-R4-3", "ดีนะ", "neu", 90, 4, "OK"],
  ["TC-R4-4", "[[xx:90]] ส่งช้า", "xx", 90, 6, "INVALID"],
  ["TC-R4-5", "[[NEG:85]] ส่งช้า", "neg", 85, 6, "ALERT"],
  ["TC-PRI-1", "[[neg:95]] แย", "neg", 95, 2, "INVALID"],
  ["TC-PRI-2", "[[q:30]] ไง", "q", 30, 2, "INVALID"],
  ["TC-PRI-3", "[[neg:45]] ส่งช้า", "neg", 45, 6, "WARN"],
  ["TC-MOCK-1", "สินค้าถึงแล้ว", "neu", 90, 13, "OK"],
  ["TC-MOCK-2", "[[pos:100]] ดีมาก", "pos", 100, 5, "OK"],
  ["TC-MOCK-3", "[[neg:0]] แย่มาก", "neg", 0, 6, "WARN"],
];

describe("หัวข้อ 1 · R1–R4 · G7 (BUG_MODE=0)", () => {
  for (const [tc, line, label, conf, L, status] of SECTION1) {
    test(`${tc} ${line} → ${status}`, () => {
      const got = endToEnd(line);
      assert.equal(got.L, L, "L");
      assert.deepEqual(got.answer, { label, conf_pct: conf }, "answer");
      assert.equal(got.status, status, "status");
      // statusOf ตรงก็ให้ผลเดียวกัน
      assert.equal(R.statusOf({ label, conf_pct: conf }, L), status);
    });
  }
  test("statusOf(null) → ERROR · label ตัวพิมพ์ใหญ่/ช่องว่าง → ทำให้เป็นมาตรฐาน", () => {
    assert.equal(R.statusOf(null, 10), "ERROR");
    assert.equal(R.statusOf({ label: " NEG ", conf_pct: 85 }, 6), "ALERT");
    assert.equal(R.statusOf({ label: "spam", conf_pct: 99 }, 6), "INVALID");
  });
  test("โหมด GPU ไม่ตัดส่วนนำ (L นับทั้งบรรทัด)", () => {
    process.env.AI_MODE = "gpu";
    assert.equal(R.lengthL("[[neg:95]] แย"), 13);
    assert.equal(R.lengthL("  ดี  "), 2);
  });
  test("G7 mostSevere", () => {
    assert.equal(R.mostSevere(["OK", "WARN", "ALERT", "INVALID"]), "INVALID");
    assert.equal(R.mostSevere(["WARN", "ALERT"]), "ALERT");
    assert.equal(R.mostSevere(["OK", "WARN"]), "WARN");
    assert.equal(R.mostSevere([]), "OK");
  });
});

// ───────────── หัวข้อ 2 · G1 · G2 · G3 ─────────────
const nLines = (n, f = (i) => `[[pos:90]] ข้อความที่ ${i}`) =>
  Array.from({ length: n }, (_, i) => f(i + 1)).join("\n");
const KA = (n) => "ก".repeat(n);
const KHA500 = "ค่ะ".repeat(166) + "ค่";

const SECTION2 = [
  ["TC-G1-1", nLines(29), false, 29],
  ["TC-G1-2", nLines(30), false, 30],
  ["TC-G1-3", nLines(31), false, "G1"],
  ["TC-G1-4", "", false, "G1"],
  ["TC-G1-5", "สินค้าถึงแล้ว", false, 1],
  ["TC-G1-6", nLines(30) + "\n", false, 30],
  ["TC-G2-1", KA(499), false, 1],
  ["TC-G2-2", KA(500), false, 1],
  ["TC-G2-3", KA(501) + "\nสินค้าถึงแล้ว", false, "G2"],
  ["TC-G2-4", "[[neg:85]] " + KA(500), false, 1],
  ["TC-G2-5", "ส่งช้า\n\nใช้ได้", false, "G2"],
  ["TC-G2-6", "ส่งช้า\n   \nใช้ได้", false, "G2"],
  ["TC-G2-7a", KHA500, false, 1],
  ["TC-G2-7b", KHA500 + "ะ", false, "G2"],
  ["TC-G2-8", "ก", false, 1],
  ["TC-G3-1", nLines(4), true, 4],
  ["TC-G3-2", nLines(5), true, 5],
  ["TC-G3-3", nLines(6), true, "G3"],
];

describe("หัวข้อ 2 · G1 · G2 · G3 (BUG_MODE=0)", () => {
  for (const [tc, text, urgent, expect] of SECTION2) {
    test(`${tc} → ${typeof expect === "number" ? `รับ ${expect} แถว` : `ปฏิเสธ (${expect})`}`, () => {
      const r = R.validateBatch(text, urgent);
      if (typeof expect === "number") {
        assert.ok(r.ok, r.ok ? "" : r.error);
        assert.equal(r.items.length, expect);
        assert.deepEqual(r.items.map((x) => x.item_no), Array.from({ length: expect }, (_, i) => i + 1));
        assert.equal(r.urgent, urgent);
      } else {
        assert.equal(r.ok, false);
        assert.equal(r.rule, expect);
        assert.equal(r.http, 400);
        assert.ok(r.error.length > 0);
      }
    });
  }
  test("TC-G1-3 ข้อความบอกให้แบ่งส่ง", () => {
    const r = R.validateBatch(nLines(31), false);
    assert.match(r.error, /แบ่งส่ง/);
  });
  test("TC-G2-4 ส่วนนำไม่นับในเพดาน แต่ text_model คงส่วนนำไว้ให้ mock", () => {
    const r = R.validateBatch("[[neg:85]] " + KA(500), false);
    assert.equal(r.items[0].length_l, 500);
    assert.equal(r.items[0].text_model, "[[neg:85]] " + KA(500));
  });
  test("TC-G2-5/6 ระบุเลขบรรทัด 2", () => {
    assert.deepEqual(R.validateBatch("ส่งช้า\n\nใช้ได้", false).lines, [2]);
    assert.deepEqual(R.validateBatch("ส่งช้า\n   \nใช้ได้", false).lines, [2]);
  });
  test("TC-G2-7 นับสระและวรรณยุกต์ตัวละ 1 (500 / 501 code point)", () => {
    assert.equal(R.codePointLength(KHA500), 500);
    assert.equal(R.codePointLength(KHA500 + "ะ"), 501);
  });
  test("TC-G2-8 ก 1 ตัวอักษร รับเข้าคิวแล้วเป็น INVALID ตาม R4", () => {
    const r = R.validateBatch("ก", false);
    assert.ok(r.ok);
    assert.equal(endToEnd(r.items[0].text_model).status, "INVALID");
  });
  test("splitLines: \\r\\n · ขึ้นบรรทัดท้ายสุดตัด 1 ครั้งเท่านั้น", () => {
    assert.deepEqual(R.splitLines("a\r\nb\r\n"), ["a", "b"]);
    assert.deepEqual(R.splitLines("a\n"), ["a"]);
    assert.deepEqual(R.splitLines("a\n\n"), ["a", ""]);
    assert.deepEqual(R.splitLines(""), []);
    assert.deepEqual(R.splitLines("\n"), [""]);
    assert.equal(R.validateBatch("a\n\n", false).rule, "G2");
  });
  test("รับ string[] ได้เหมือน string", () => {
    const r = R.validateBatch(["สินค้าถึงแล้ว\r", "[[pos:90]] ดีมาก"], false);
    assert.ok(r.ok);
    assert.deepEqual(r.items.map((x) => x.length_l), [13, 5]);
  });
});

// ───────────── หัวข้อ 10 · parseAnswer ─────────────
function toks(text, valueTokens) {
  // ประกอบ token ให้ต่อกันได้ text พอดี: ส่วนหน้า · token ของค่า · ส่วนท้าย (logprob 0)
  const joined = valueTokens.map((t) => t.token).join("");
  const at = text.indexOf(joined, text.indexOf(":"));
  return [
    { token: text.slice(0, at), logprob: 0 },
    ...valueTokens,
    { token: text.slice(at + joined.length), logprob: 0 },
  ];
}

describe("หัวข้อ 10 · parseAnswer", () => {
  test('{"label": "neg"} · neg −0.0712 → neg 93', () => {
    const text = '{"label": "neg"}';
    const r = R.parseAnswer(text, [
      { token: '{"', logprob: -0.0001 }, { token: "label", logprob: 0 }, { token: '":', logprob: 0 },
      { token: ' "', logprob: -0.0002 }, { token: "neg", logprob: -0.0712 }, { token: '"}', logprob: 0 },
    ]);
    assert.ok(r.ok);
    assert.deepEqual(r.answer, { label: "neg", conf_pct: 93 });
    assert.deepEqual(r.logprobs, [{ token: "neg", logprob: -0.0712 }]);
  });
  test('{"label": "pos"} · p −0.10 · os −0.05 → pos 86', () => {
    const text = '{"label": "pos"}';
    const r = R.parseAnswer(text, toks(text, [{ token: "p", logprob: -0.1 }, { token: "os", logprob: -0.05 }]));
    assert.ok(r.ok);
    assert.deepEqual(r.answer, { label: "pos", conf_pct: 86 });
    assert.equal(r.logprobs.length, 2);
  });
  test('{"label": " Q "} · " Q" −0.20 → q 81', () => {
    const text = '{"label": " Q "}';
    const r = R.parseAnswer(text, [
      { token: '{"', logprob: 0 }, { token: "label", logprob: 0 }, { token: '":', logprob: 0 },
      { token: ' "', logprob: 0 }, { token: " Q", logprob: -0.2 }, { token: ' "}', logprob: 0 },
    ]);
    assert.ok(r.ok);
    assert.deepEqual(r.answer, { label: "q", conf_pct: 81 });
    assert.equal(R.statusOf(r.answer, 9), "WARN");
  });
  test('{"label": "spam"} · spam −0.01 → spam 99 → INVALID', () => {
    const text = '{"label": "spam"}';
    const r = R.parseAnswer(text, toks(text, [{ token: "spam", logprob: -0.01 }]));
    assert.ok(r.ok);
    assert.deepEqual(r.answer, { label: "spam", conf_pct: 99 });
    assert.equal(R.statusOf(r.answer, 6), "INVALID");
  });
  test("label: neg → แปลงไม่ได้ (attempt ล้มเหลว)", () => {
    const r = R.parseAnswer("label: neg", [{ token: "label: neg", logprob: 0 }]);
    assert.equal(r.ok, false);
  });
  test("กรณีล้มเหลวอื่น: label ไม่ใช่ string · ไม่ใช่ object · ไม่มี logprobs", () => {
    assert.equal(R.parseAnswer('{"label": 1}', [{ token: "x", logprob: 0 }]).ok, false);
    assert.equal(R.parseAnswer("[]", [{ token: "[]", logprob: 0 }]).ok, false);
    assert.equal(R.parseAnswer('{"label": "neg"}', null).ok, false);
    assert.equal(R.parseCompletion({ choices: [] }).ok, false);
  });
  test("mock: conf 0–100 แปลงกลับได้ค่าเดิมพอดีทุกค่า", () => {
    for (let c = 0; c <= 100; c++) {
      const r = R.parseCompletion(mockCompletion(`[[pos:${c}]] ใช้ได้`));
      assert.ok(r.ok);
      assert.equal(r.answer.conf_pct, c, `conf ${c}`);
      assert.equal(r.raw.completion_tokens, 6);
    }
  });
});

// ───────────── BUG_MODE ─────────────
function runAll() {
  const out = new Map();
  for (const [tc, line] of SECTION1) out.set(tc, endToEnd(line).status);
  for (const [tc, text, urgent] of SECTION2) {
    const r = R.validateBatch(text, urgent);
    out.set(tc, r.ok ? `รับ ${r.items.length}` : `ปฏิเสธ ${r.rule}`);
  }
  return out;
}

describe("BUG_MODE", () => {
  test("BUG_MODE=0 / ไม่ตั้ง / ค่าอื่น → ถูกทุกแถว (ผลเหมือนกัน)", () => {
    setBug("0");
    const ref = runAll();
    for (const v of [undefined, "", "true", "yes", " 1"]) {
      setBug(v);
      assert.deepEqual(runAll(), ref, `BUG_MODE=${JSON.stringify(v)}`);
    }
  });
  test("BUG_MODE=1 ผิดตรง 3 ข้อ (BUG-1 R1 · BUG-2 R3 · BUG-3 G3) ที่ค่าขอบเท่านั้น", () => {
    setBug("0");
    const good = runAll();
    setBug("1");
    const bad = runAll();
    const diff = [...good.keys()].filter((k) => good.get(k) !== bad.get(k)).sort();
    assert.deepEqual(diff, ["TC-G3-2", "TC-R1-2", "TC-R3-2", "TC-R3-5"]);
    assert.equal(bad.get("TC-R1-2"), "WARN"); // BUG-1
    assert.equal(bad.get("TC-R3-2"), "WARN"); // BUG-2
    assert.equal(bad.get("TC-R3-5"), "WARN"); // BUG-2
    assert.equal(bad.get("TC-G3-2"), "ปฏิเสธ G3"); // BUG-3
    // ค่าข้างเคียงยังถูก
    for (const tc of ["TC-R1-1", "TC-R1-3", "TC-R3-1", "TC-R3-3", "TC-R3-4", "TC-R3-6", "TC-G3-1", "TC-G3-3"]) {
      assert.equal(bad.get(tc), good.get(tc), tc);
    }
  });
  test("BUG_MODE=1 ไม่กระทบกติกาอื่น (G4 · G6 · G8 · G9)", () => {
    setBug("1");
    assert.equal(R.checkPendingCap(150, 50, false).ok, true);
    assert.equal(R.validateOverride({ role: "reviewer", oldStatus: "OK", newStatus: "WARN", reason: "ลูกค้าประช" }).ok, true);
    assert.equal(R.formatOkRate(R.okRateTenths(3, 2, 0)), "60.0");
  });
});

// ───────────── G4 · G5 · G6 · G8 · G9–G12 ─────────────
function simulateG4(queue) {
  // queue: [{id, urgent}] ตามลำดับเวลาที่รับ · คืนลำดับ id ที่หยิบ
  const q = queue.slice();
  let streak = 0;
  const order = [];
  for (;;) {
    const d = R.pickNextGroup({
      hasUrgent: q.some((x) => x.urgent), hasNormal: q.some((x) => !x.urgent), urgentStreak: streak,
    });
    if (!d.group) break;
    assert.ok(d.urgentStreak >= 0 && d.urgentStreak <= 4, "CHECK urgent_streak 0–4");
    streak = d.urgentStreak;
    const i = q.findIndex((x) => x.urgent === (d.group === "urgent"));
    order.push(q.splice(i, 1)[0]);
  }
  return order.map((x) => (x.urgent ? "U" : "N")).join("");
}
const items = (n, urgent) => Array.from({ length: n }, () => ({ urgent }));

describe("G4 · G5 · G6", () => {
  test("TC-G4-1 ปกติ 10 · ด่วน 5 + 5", () => {
    assert.equal(simulateG4([...items(10, false), ...items(10, true)]), "UUUUNUUUUNUUNNNNNNNN");
  });
  test("TC-G4-2 ด่วน 10 ไม่มีปกติ → ติดกันได้", () => {
    assert.equal(simulateG4(items(10, true)), "U".repeat(10));
  });
  test("TC-G4-3 ปกติ 3 · ด่วน 3", () => {
    assert.equal(simulateG4([...items(3, false), ...items(3, true)]), "UUUNNN");
  });
  test("TC-G4-4 ปกติ 2 · ด่วน 5 + 5", () => {
    assert.equal(simulateG4([...items(2, false), ...items(10, true)]), "UUUUNUUUUNUU");
  });
  test("G5 ไม่มีครั้งที่ 4 · timeout 60 วินาที", () => {
    assert.equal(R.canRetry(1), true);
    assert.equal(R.canRetry(2), true);
    assert.equal(R.canRetry(3), false);
    assert.equal(R.isTimeout(59_000), false);
    assert.equal(R.isTimeout(60_000), false);
    assert.equal(R.isTimeout(61_000), true);
  });
  test("TC-G6 เพดาน 200 · Retry-After", () => {
    assert.equal(R.checkPendingCap(199, 0, false).ok, true);
    assert.equal(R.checkPendingCap(199, 1, false).ok, true);
    const r = R.checkPendingCap(200, 1, false);
    assert.equal(r.ok, false);
    assert.equal(r.http, 429);
    assert.equal(r.retryAfter, 60);
    assert.equal(R.checkPendingCap(200, 5, true).ok, true); // TC-G6-4
    assert.equal(R.retryAfterSeconds(192, 16), 60); // 208
    assert.equal(R.checkPendingCap(192, 17, false).retryAfter, 120); // TC-G6-5 · 209
  });
});

describe("G8 · G9 · G10 · G11 · G12", () => {
  const ov = (reason, role = "reviewer") => R.validateOverride({ role, oldStatus: "ALERT", newStatus: "WARN", reason });
  test("TC-G8 เหตุผล 9 / 10 / 11 / 8 · สิทธิ์", () => {
    assert.equal(ov("ลูกค้าประ").ok, false);
    assert.equal(ov("ลูกค้าประช").ok, true);
    assert.equal(ov("ลูกค้าประชด").ok, true);
    assert.equal(ov("ประชดค่ะ").ok, false);
    assert.equal(ov("ลูกค้าประชด", "staff").http, 403);
    assert.equal(ov("ลูกค้าประชด", "admin").http, 403);
    assert.equal(R.validateOverride({ role: "reviewer", oldStatus: "ERROR", newStatus: "OK", reason: "ลูกค้าประชด" }).ok, false);
  });
  test("TC-G9 อัตราปกติ · สีแดง", () => {
    const cases = [
      [3, 2, 0, "60.0", "none"], [82, 55, 0, "59.9", "red"], [83, 55, 0, "60.1", "none"],
      [1, 15, 0, "6.3", "red"], [0, 0, 0, "NA", "none"], [3, 1, 1, "60.0", "none"], [2, 3, 0, "40.0", "red"],
      [2, 1, 0, "66.7", "none"],
    ];
    for (const [ok, warn, alert, rate, color] of cases) {
      const t = R.okRateTenths(ok, warn, alert);
      assert.equal(R.formatOkRate(t), rate, `${ok}/${ok + warn + alert}`);
      assert.equal(R.alertOf(t), color);
    }
  });
  test("dayOf ตามเวลา Asia/Bangkok", () => {
    assert.equal(R.dayOf("2026-12-19T16:59:59Z"), "2026-12-19");
    assert.equal(R.dayOf("2026-12-19T17:00:00Z"), "2026-12-20");
    assert.equal(R.dayOf("2026-12-19T17:00:01Z"), "2026-12-20");
  });
  test("TC-G9-6 · TC-G11-1 แถวรายงานและ CSV", () => {
    const c = R.countStatuses([
      "OK", "OK", "OK", "WARN", "ALERT", "INVALID", "INVALID", "INVALID", "INVALID", "ERROR", null,
    ]);
    const row = R.reportRow("2026-12-19", "U1", c);
    assert.equal(row.total, 10);
    assert.equal(row.ok_rate, "60.0");
    assert.equal(R.reportCsv([row]), "date,unit,total,ok,warn,alert,invalid,error,ok_rate\n2026-12-19,U1,10,3,1,1,4,1,60.0\n");
    const empty = R.reportRow("2026-12-19", "U2", R.countStatuses([]));
    assert.equal(empty.total, 0);
    assert.equal(empty.ok_rate, "NA");
  });
  test("G12 สิทธิ์", () => {
    assert.equal(R.can("staff", "page:/submit"), true);
    assert.equal(R.can("staff", "page:/telemetry"), false);
    assert.equal(R.can("staff", "page:/report"), false);
    assert.equal(R.can("admin", "page:/submit"), false);
    assert.equal(R.can("admin", "api:submit"), false);
    assert.equal(R.can("admin", "api:override"), false);
    assert.equal(R.can("admin", "page:/telemetry"), true);
    assert.equal(R.can("reviewer", "page:/results"), true);
    assert.equal(R.can("reviewer", "api:override"), true);
    assert.equal(R.can(undefined, "page:/results"), false);
    assert.deepEqual(R.visibleUnits("staff", "U2"), ["U2"]);
    assert.equal(R.visibleUnits("reviewer", null), null);
    assert.deepEqual(R.visibleUnits("admin", null), []);
  });
});
