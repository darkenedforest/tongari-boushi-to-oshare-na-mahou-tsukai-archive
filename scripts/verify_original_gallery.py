"""Check a published archive's real image, native download and animated model in Chrome."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
from urllib.parse import urlencode

from playwright.sync_api import sync_playwright

LIVE_SITE = 'https://darkenedforest.github.io/tongari-boushi-to-oshare-na-mahou-tsukai-archive'
SOURCE = 'item/itemslot.lzs'
IMAGE_ID = 'view:item/itemslot.lzs#8:item/itemslot.lzs#3:item/itemslot.lzs#7:0'
ORIGINAL = '5ce055e7ced42fa1f5f38a22581b6d0c37346d6b1d80bc074354a76560f28c66'
PNG = '6800647890a603623e173ee18803a324712b0dc8438427a9611b0144317cd3af'
ANIMATED_MODEL = '1091item562__0b70f876'


def verify(site, chrome=None):
    url = site.rstrip('/')
    original = urlencode(dict(collection='2d', view='all', source=SOURCE, q=IMAGE_ID, asset=IMAGE_ID))
    with sync_playwright() as engine:
        with engine.chromium.launch(executable_path=chrome, headless=True,
                                    args=['--enable-unsafe-swiftshader']) as browser:
            page = browser.new_page(viewport={'width': 1024, 'height': 800})
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(url+'/assets/?'+original, wait_until='domcontentloaded')
            page.locator('dialog[open]').wait_for(timeout=120000)
            page.wait_for_function("document.querySelector('dialog .asset-media img')?.naturalWidth === 16")
            preview = page.locator('dialog .asset-media img').evaluate("""async image => {
              const data = await (await fetch(image.src)).arrayBuffer();
              return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data)),
                byte => byte.toString(16).padStart(2,'0')).join('');
            }""")
            assert preview == PNG, 'Unexpected native palette/cell preview'
            with page.expect_download() as download:
                page.get_by_role('button', name='Download original', exact=True).click()
            assert hashlib.sha256(download.value.path().read_bytes()).hexdigest() == ORIGINAL
            print('Original 16 × 16 sprite and source bytes verified.')

            page.goto(url+'/3d-models/?model='+ANIMATED_MODEL, wait_until='domcontentloaded')
            modal = page.locator('.viewer-modal')
            modal.wait_for(timeout=120000)
            play = modal.get_by_role('button',name='Play animation',exact=True)
            play.wait_for(timeout=60000)
            visible = modal.locator('canvas').evaluate("""source => {
              const small = document.createElement('canvas');
              small.width = 128; small.height = 96;
              const c = small.getContext('2d'); c.drawImage(source,0,0,128,96);
              const rgba = c.getImageData(0,0,128,96).data;
              let count=0;
              for(let i=0;i<rgba.length;i+=4) {
                if(Math.max(Math.abs(rgba[i]-255),Math.abs(rgba[i+1]-248),Math.abs(rgba[i+2]-238))>9) count++;
              }
              return count;
            }""")
            assert visible > 30, f'The native frame is nearly empty ({visible} samples)'
            play.click()
            modal.get_by_role('button',name='Pause animation',exact=True).click()
            assert not errors, errors
            print(f'Native animation frame, playback and pause verified ({visible} visible samples).')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site',default=LIVE_SITE)
    parser.add_argument('--chrome',default=os.environ.get('CHROME_EXE'))
    args=parser.parse_args()
    chrome=args.chrome or shutil.which('chromium') or shutil.which('google-chrome')
    windows_chrome=Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Google/Chrome/Application/chrome.exe'
    if not chrome and windows_chrome.is_file():
        chrome=str(windows_chrome)
    verify(args.site,chrome)
