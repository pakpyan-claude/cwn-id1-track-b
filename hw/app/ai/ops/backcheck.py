"""Teardown step 4: vast_backcheck.mp4 — one continuous Playwright video.

Billing page (Credit Usage + Transaction History row of the instance: date, ID, amount)
-> Instances page (empty). A corner box shows a live UTC clock, the nonce and the tag.

Privacy: the e-mail, the header "Credit: $x" and the Credit Balance card are blurred by a
MutationObserver installed at document start, before any page script runs (observer
callbacks run before the browser paints the change). The instance's charge and the usage
chart stay readable.

    python ai/ops/backcheck.py --state <vast_state.json> --out vast_backcheck.mp4
Needs Playwright (chromium) and ffmpeg. The storage state never leaves this machine.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

NONCE = "m8nn372aosg5"
TAG = "hw-1b-m8nn37"

BLUR_FN = r"""
window.__hwBlur = function () {
  const B = el => { if (el && el.style && el.style.filter !== 'blur(9px)') el.style.filter = 'blur(9px)'; };
  const email = /[^\s@]+@[^\s@]+\.[^\s@]+|[^\s@]+@[^\s@]{2,}\.\.\./;
  const key = /api[ _-]?key|\b[0-9a-f]{40,}\b/i;
  const root = document.body; if (!root) return;
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = w.nextNode())) {
    const t = (n.textContent || '').trim(); const p = n.parentElement;
    if (!t || !p || p.closest('#__hw_clock')) continue;
    if (email.test(t) || /@/.test(t) || key.test(t)) B(p);
    if (/^Credit:/.test(t)) { B(p); B(p.parentElement); }
    if (t === 'Credit Balance') {       // blur the whole card that holds the balance figure
      let c = p;
      for (let i = 0; i < 6 && c; i++) { if (/\$\s?\d/.test(c.innerText || '')) { B(c); break; } c = c.parentElement; }
    }
  }
  for (const el of document.querySelectorAll('input[type=password], [class*=avatar], [class*=Avatar]')) B(el);
};
"""

INIT_JS = BLUR_FN + r"""
(() => {
  // requestAnimationFrame callbacks run before every paint, so each painted frame is blurred
  const frame = () => { try { window.__hwBlur(); } catch (e) {} requestAnimationFrame(frame); };
  requestAnimationFrame(frame);
  try {
    new MutationObserver(() => { try { window.__hwBlur(); } catch (e) {} }).observe(document,
      {subtree: true, childList: true, characterData: true});
  } catch (e) {}
  const clock = () => {
    let box = document.getElementById('__hw_clock');
    if (!box) {
      box = document.createElement('div'); box.id = '__hw_clock';
      box.style.cssText = 'position:fixed;right:12px;bottom:12px;z-index:2147483647;background:#111;color:#fff;' +
        'font:600 15px/1.35 Consolas,monospace;padding:8px 12px;border-radius:6px;opacity:.92;pointer-events:none';
      document.documentElement.appendChild(box);
    }
    box.textContent = new Date().toISOString().replace('T', ' ').slice(0, 19) + ' UTC · nonce NONCE · TAG';
  };
  setInterval(clock, 250); document.addEventListener('DOMContentLoaded', clock);
})();
""".replace("NONCE", NONCE).replace("TAG", TAG)

SCROLL_JS = "y => { const s = document.querySelector('.vast-page-scroll-area'); if (s) s.scrollTop = y; }"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--state", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="backcheck-"))
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, channel="chromium")
        ctx = browser.new_context(storage_state=str(a.state), viewport={"width": 1440, "height": 900},
                                  record_video_dir=str(tmp), record_video_size={"width": 1440, "height": 900})
        ctx.add_init_script(INIT_JS)
        page = ctx.new_page()
        page.goto("https://cloud.vast.ai/billing/", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_selector("text=Transaction History", timeout=60000)
        page.wait_for_timeout(5000)                         # Credit Usage: Instance $x
        for y in range(0, 1100, 110):                       # scroll down to Transaction History
            page.evaluate(SCROLL_JS, y); page.wait_for_timeout(400)
        page.wait_for_timeout(6000)                         # the instance row: date · ID · amount
        page.get_by_text("Instances", exact=True).first.click()
        page.wait_for_selector("text=Instances (0)", timeout=60000)
        page.wait_for_timeout(6000)                         # empty Instances page
        video = page.video.path()
        ctx.close(); browser.close()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-c:v", "libx264", "-crf", "26",
                    "-pix_fmt", "yuv420p", "-vf", "scale=1440:-2", str(a.out)], check=True)
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"wrote {a.out} ({a.out.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
