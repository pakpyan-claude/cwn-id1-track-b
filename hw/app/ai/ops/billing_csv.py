"""Teardown step 5: vast_billing.csv — Billing page -> Transaction History -> Export All.

Run 1-24 h after destroying the instance (Vast.ai bills late).
    python ai/ops/billing_csv.py --state <vast_state.json> --out vast_billing.csv
The storage state never leaves this machine.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--state", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, channel="chromium")
        ctx = browser.new_context(storage_state=str(a.state), viewport={"width": 1440, "height": 900},
                                  accept_downloads=True)
        page = ctx.new_page()
        page.goto("https://cloud.vast.ai/billing/", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_selector("text=Transaction History", timeout=60000)
        page.wait_for_timeout(3000)
        # the first "Export All" belongs to Transaction History (the second one to Invoices)
        button = page.locator("text=Transaction History").locator(
            "xpath=following::button[normalize-space()='Export All'][1]")
        button.scroll_into_view_if_needed()
        button.click()  # opens a menu: Export CSV · Export PDF
        item = page.get_by_text("Export CSV", exact=True).first
        item.wait_for(state="visible", timeout=15000)
        with page.expect_download(timeout=60000) as dl:
            item.click()
        a.out.parent.mkdir(parents=True, exist_ok=True)
        dl.value.save_as(str(a.out))
        print(f"wrote {a.out} ({a.out.stat().st_size} bytes, suggested name {dl.value.suggested_filename})")
        ctx.close(); browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
