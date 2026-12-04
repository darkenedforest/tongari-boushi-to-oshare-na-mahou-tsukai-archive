"""Exercise File details against a running archive. Local saves never leave the browser.

Usage: python scripts/verify_file_details.py <save-editor-url> <disposable .sav/.dsv>
The supplied Game 3 save should have an enrolled player and a readable world.
"""
import argparse
import hashlib
from pathlib import Path

from playwright.sync_api import sync_playwright


def verify(browser, url, data, filename, *, editable=False, corrupt_note=False):
    context = browser.new_context(accept_downloads=True)
    page = context.new_page()
    page.set_default_timeout(12000)
    armed = False
    detail_requests = []
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def intercept(route):
        request = route.request
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            route.fulfill(status=200, content_type="application/json", body="{}")
        elif armed and "SaveResearch." in request.url and ".js" in request.url:
            detail_requests.append(request.url)
            route.fulfill(status=503, body="Unavailable")
        else:
            route.continue_()

    context.route("**/*", intercept)
    try:
        page.goto(url, wait_until="domcontentloaded")
        if corrupt_note:
            key = "tongari-saveinspect-notes-" + hashlib.sha256(data[:0x80000]).hexdigest()
            page.evaluate("(key) => localStorage.setItem(key, JSON.stringify({wrapper: {body: {oldFormat: true}}}))", key)
        page.locator("input[type=file]").set_input_files({
            "name": filename, "mimeType": "application/octet-stream", "buffer": data,
        })
        if editable:
            page.get_by_role("button", name="Edit names", exact=True).click()
            school = page.get_by_label("School name", exact=True)
            marker = "星の町" if school.input_value() != "星の町" else "青い町"
            school.fill(marker)
            page.get_by_role("button", name="Apply names", exact=True).click()
            page.get_by_text("1 change", exact=True).wait_for()
            page.locator("input[type=file]").set_input_files({
                "name": "incomplete.sav", "mimeType": "application/octet-stream", "buffer": data[:256],
            })
            page.get_by_text("Unrecognised save size", exact=False).wait_for()
            page.get_by_text("1 change", exact=True).wait_for()
        armed = True
        page.get_by_role("button", name="File details", exact=True).click()
        heading = page.get_by_role("heading", name="File details", exact=True)
        heading.wait_for()
        regions = page.get_by_label("Inspect region")
        copies = page.get_by_role("button", name="Copy A", exact=True).count()
        checked = 0
        for label in (["Copy A", "Copy B"] if copies else [None]):
            if label:
                page.get_by_role("button", name=label, exact=True).click()
            keys = regions.locator("option").evaluate_all("(els) => els.map(el => el.value)")
            for key in keys:
                regions.select_option(key)
                assert heading.is_visible() and regions.is_visible(), key
                checked += 1
        if editable:
            page.get_by_role("button", name="Player", exact=True).click()
            page.get_by_role("button", name="Edit names", exact=True).click()
            assert page.get_by_label("School name", exact=True).input_value() == marker
            page.get_by_role("button", name="File details", exact=True).click()
            heading.wait_for()
            page.get_by_role("button", name="Undo", exact=True).click()
            page.get_by_text("No changes", exact=True).wait_for()
        assert not detail_requests, "Opening the tab still depends on a separate module request"
        assert not errors, errors
        return checked
    finally:
        context.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("save", type=Path)
    parser.add_argument("--chromium", help="Path to an installed Chromium browser")
    args = parser.parse_args()
    full = args.save.read_bytes()
    raw = full[:0x80000]
    assert len(raw) == 0x80000
    footer = full[0x80000:] or bytes(106) + b"|-DESMUME SAVE-|"
    assert len(footer) == 122 and footer.endswith(b"|-DESMUME SAVE-|")
    partial = bytearray(raw)
    partial[0x11] ^= 1
    erased = raw[:0x40000] + bytes([255]) * 0x40000
    game1 = bytes.fromhex("0dceab8906593da2") + bytes(0x80000 - 8)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=args.chromium, headless=True)
        try:
            for label, data, editable in [
                ("生徒.sav", raw, True), ("saved.dsv", raw + footer, True),
                ("partial.sav", bytes(partial), False), ("erased-backup.sav", erased, False),
                ("older-game.sav", game1, False), ("unrecognised.sav", bytes(0x80000), False),
            ]:
                count = verify(browser, args.url, data, label, editable=editable, corrupt_note=True)
                print(f"{label}: {count} diagnostic region/copy combinations passed.")
        finally:
            browser.close()
