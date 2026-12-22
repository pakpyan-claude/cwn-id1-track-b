"""Run the VoiceOfCustomer Playwright suite (mock mode).

    python test/e2e/run.py                 # all test cases
    python test/e2e/run.py TC-R1 TC-G6-3   # ids or prefixes
    python test/e2e/run.py --out test/evidence/bughunt/results.json --gif-dir test/evidence/bughunt/gif

Writes one JSON record per test case to --out (merged by id) and evidence/gif/TC-<id>.gif.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from playwright.sync_api import sync_playwright  # noqa: E402

from cases import CASES  # noqa: E402
from lib import Ctx, Fail, rmtree, video_to_gif  # noqa: E402

HW = Path(__file__).resolve().parents[2]


def main() -> int:
    for stream in (sys.stdout, sys.stderr):  # Thai details must not crash a redirected console (cp1252)
        stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser()
    p.add_argument("only", nargs="*")
    p.add_argument("--out", type=Path, default=HW / "test" / "e2e" / "results.json")
    p.add_argument("--gif-dir", type=Path, default=HW / "evidence" / "gif")
    p.add_argument("--no-gif", action="store_true")
    a = p.parse_args()
    ids = [t for t in CASES if not a.only or any(t == o or t.startswith(o) for o in a.only)]
    results = json.loads(a.out.read_text(encoding="utf-8")) if a.out.exists() else {}
    tmp = Path(tempfile.mkdtemp(prefix="hw-e2e-"))
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, channel="chromium")
        for tc in ids:
            title, fn = CASES[tc]
            c = Ctx(browser, tmp / tc)
            t0 = time.time()
            verdict, detail = "PASS", ""
            try:
                c.open()
                fn(c)
            except Fail as e:
                verdict, detail = "FAIL", str(e)
            except Exception as e:  # the script itself broke
                verdict, detail = "ERROR", f"{type(e).__name__}: {e}".splitlines()[0][:400]
                traceback.print_exc(limit=3)
            video = c.close()
            rec = {"id": tc, "title": title, "verdict": verdict, "detail": detail, "notes": c.notes,
                   "seconds": round(time.time() - t0, 1), "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            if video and video.exists() and not a.no_gif:
                gif = a.gif_dir / f"{tc}.gif"
                rec["gif"] = (str(gif.relative_to(HW)) if gif.is_relative_to(HW) else str(gif)).replace("\\", "/")
                rec.update(video_to_gif(video, gif))
            results[tc] = rec
            a.out.parent.mkdir(parents=True, exist_ok=True)
            a.out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"{verdict:5s} {tc:12s} {rec['seconds']:6.1f}s  {detail[:110]}", flush=True)
        browser.close()
    rmtree(tmp)
    n: dict[str, int] = {}
    for r in (results[t] for t in ids):
        n[r["verdict"]] = n.get(r["verdict"], 0) + 1
    print("summary", n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
