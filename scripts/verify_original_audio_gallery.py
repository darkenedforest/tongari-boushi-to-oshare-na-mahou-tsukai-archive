"""Check exact Unicode titles, real audio playback and native downloads in Chromium."""

import argparse
import hashlib
from pathlib import Path
import os
import shutil
from urllib.parse import urlencode
from playwright.sync_api import sync_playwright

LIVE_SITE = (
    "https://darkenedforest.github.io/tongari-boushi-to-oshare-na-mahou-tsukai-archive"
)
CASES = [
    (
        "audio",
        "Wave samples",
        "sound_data.sdat",
        "audio:WAVE:1:0",
        "WAVE NL BGM \u00b7 sample 0",
        "09f8718777a4b834b154ca396752ecafa912ee7b7e81a5e8895b2cceac00059c",
        "c537ee3725909f1e6797036d76c09677a6bcbb7a7dafd081467b511fbab51dc0",
    ),
    (
        "wifi-audio",
        "Nintendo Wi-Fi setup sounds",
        "dwc/utility.bin",
        "audio:wifi:CUE:0:7",
        "Wi-Fi setup cue 7",
        "41f9ec5f6e5df04bfae14cf200a3720b8e5c5a74888b8f0c3af01355c9caa0c9",
        "699dc67d71ed2e364ef6f7d28f21627017b736b00f838f042ebd0b2993bba97b",
    ),
]


def verify(site, chrome=None):
    with sync_playwright() as engine:
        with engine.chromium.launch(
            executable_path=chrome,
            headless=True,
            args=["--autoplay-policy=no-user-gesture-required", "--mute-audio"],
        ) as browser:
            page = browser.new_page(viewport={"width": 1024, "height": 800})
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            for (
                collection,
                category,
                source,
                asset,
                title,
                preview_hash,
                native_hash,
            ) in CASES:
                params = urlencode(
                    dict(
                        collection=collection,
                        category=category,
                        source=source,
                        q=asset,
                        asset=asset,
                        view="all",
                    )
                )
                page.goto(
                    site.rstrip("/") + "/assets/?" + params,
                    wait_until="domcontentloaded",
                )
                dialog = page.locator("dialog[open]")
                dialog.wait_for(timeout=120000)
                heading = dialog.get_by_role("heading", name=title, exact=True)
                assert heading.inner_text(timeout=30000) == title
                audio = dialog.locator("audio")
                audio.wait_for(timeout=30000)
                page.wait_for_function(
                    "document.querySelector('dialog audio')?.readyState >= 1",
                    timeout=30000,
                )
                preview = audio.evaluate("""async el => {
                  const b=await (await fetch(el.src)).arrayBuffer();
                  const sha=await crypto.subtle.digest('SHA-256',b);
                  el.muted=true; await el.play();
                  return Array.from(new Uint8Array(sha),n=>n.toString(16).padStart(2,'0')).join('');
                }""")
                assert preview == preview_hash, asset
                page.wait_for_function(
                    "document.querySelector('dialog audio').currentTime>0.02",
                    timeout=10000,
                )
                with page.expect_download(timeout=30000) as download:
                    dialog.get_by_role(
                        "button", name="Download original", exact=True
                    ).click()
                assert (
                    hashlib.sha256(download.value.path().read_bytes()).hexdigest()
                    == native_hash
                )
                print(f"Verified {title} title, playback and original bytes.")
            if errors:
                raise RuntimeError(errors)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", nargs="?", default=LIVE_SITE)
    parser.add_argument("--chrome", default=os.environ.get("CHROME_EXE"))
    args = parser.parse_args()
    chrome = args.chrome or shutil.which("chromium") or shutil.which("google-chrome")
    if not chrome:
        path = (
            Path(os.environ.get("ProgramFiles", "C:/Program Files"))
            / "Google/Chrome/Application/chrome.exe"
        )
        if path.exists():
            chrome = str(path)
    verify(args.site, chrome)
