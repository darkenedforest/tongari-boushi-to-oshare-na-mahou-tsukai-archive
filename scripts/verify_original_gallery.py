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


def check_sprite(page,site,collection,source,entry,dimensions,png_sha,native_sha):
    query = urlencode(dict(collection=collection,view='all',source=source,q=entry,asset=entry))
    page.goto(site+'/assets/?'+query,wait_until='domcontentloaded')
    page.locator('dialog[open]').wait_for(timeout=120000)
    page.wait_for_function("document.querySelector('dialog .asset-media img')?.naturalWidth > 0")
    image = page.locator('dialog .asset-media img')
    assert image.evaluate('img => [img.naturalWidth,img.naturalHeight]') == dimensions
    preview = image.evaluate("""async image => {
      const data = await (await fetch(image.src)).arrayBuffer();
      return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data)),
        byte => byte.toString(16).padStart(2,'0')).join('');
    }""")
    assert preview == png_sha, 'Unexpected preview bytes'
    with page.expect_download() as download:
        page.get_by_role('button',name='Download original',exact=True).click()
    assert hashlib.sha256(download.value.path().read_bytes()).hexdigest() == native_sha


# These are direct archive PNGs described by remote model/animation metadata.
# The other smoke cases exercise packed Cloud Storage media.
DIRECT_PREVIEWS = [
    ('Townsfolk', 'npc1000', 'npc/npc1000__4c6fc955.png', False),
    ('Townsfolk', 'npc1001', 'npc/npc1001__ab7f99e7.png', False),
    ('Title', 'title_camu', 'title/title_camu__60ae52ca.png', False),
    ('Title', 'title_camd', 'title/title_camd__b9834e32.png', False),
    ('Statues and visitors', 'umt00_001', 'uma/uma000__4f2cc838.png', True),
    ('Statues and visitors', 'umt00_004', 'uma/uma000__4f2cc838.png', True),
]


def select_tile(page, site, category, name):
    page.goto(site+'/assets/', wait_until='domcontentloaded')
    page.get_by_label('Category',exact=True).wait_for(timeout=120000)
    page.get_by_label('Collection',exact=True).select_option('media')
    page.get_by_label('Category',exact=True).select_option(category)
    tile = page.locator('.asset-tile').filter(has=page.get_by_text(name,exact=True)).first
    tile.scroll_into_view_if_needed(timeout=120000)
    return tile


def decoded_preview(page, container, expected):
    page.wait_for_function("""node => {
      const img = node.querySelector('img');
      return (img?.complete && img.naturalWidth > 0) || node.textContent.includes('Preview unavailable');
    }""", arg=container.element_handle(), timeout=60000)
    assert 'Preview unavailable' not in container.inner_text(), f'Preview unavailable for {expected}'
    src, width, height = container.locator('img').evaluate('img=>[img.currentSrc,img.naturalWidth,img.naturalHeight]')
    assert src.split('?',1)[0] == expected and [width,height] == [192,192], (src,width,height,expected)


def rendered_model(page, clip=None):
    modal = page.locator('.viewer-modal')
    modal.wait_for(timeout=90000)
    page.wait_for_function("""() => {
      const viewer = document.querySelector('.viewer-modal');
      const source = viewer?.querySelector('canvas');
      if (!source) return false;
      const c = document.createElement('canvas'); c.width=128; c.height=96;
      const g=c.getContext('2d'); g.drawImage(source,0,0,128,96);
      const pixels=g.getImageData(0,0,128,96).data; let visible=0;
      for (let i=0;i<pixels.length;i+=4) {
        if (pixels[i+3] && Math.max(Math.abs(pixels[i]-255),Math.abs(pixels[i+1]-248),Math.abs(pixels[i+2]-238))>9) visible++;
      }
      return visible>30;
    }""",timeout=90000)
    assert modal.locator('.viewer-error').count() == 0
    if clip:
        modal.get_by_role('button',name='Pause animation',exact=True).wait_for(timeout=60000)
        assert modal.locator('select[title="Clip"] option:checked').inner_text() == clip
        modal.get_by_role('button',name='Pause animation',exact=True).click()
        modal.get_by_role('button',name='Play animation',exact=True).click()


def check_direct_previews(page,site):
    for category,name,filename,animation in DIRECT_PREVIEWS:
        expected = site+'/images/3d/'+filename
        tile = select_tile(page,site,category,name)
        decoded_preview(page,tile.locator('.asset-thumbnail'),expected)
        tile.click()
        detail=page.locator('dialog[open]')
        decoded_preview(page,detail.locator('.asset-media'),expected)
        link=detail.get_by_role('link',name='Open preview file',exact=True)
        assert link.evaluate('a=>a.href.split("?")[0]') == expected
        with page.expect_popup() as opened:
            link.click()
        image_page=opened.value
        try:
            image_page.wait_for_load_state('domcontentloaded')
            image_page.wait_for_function("document.images[0]?.complete && document.images[0]?.naturalWidth===192")
            assert image_page.url.split('?',1)[0] == expected
            response=image_page.request.get(image_page.url)
            assert response.ok, (name,response.status,response.url)
            source=Path(__file__).resolve().parents[1]/'public/images/3d'/filename
            assert hashlib.sha256(response.body()).digest() == hashlib.sha256(source.read_bytes()).digest()
            response.dispose()
        finally:
            image_page.close()
        if animation:
            detail.get_by_role('button',name='Play on model',exact=True).click()
        else:
            detail.get_by_role('link',name='Open 3D viewer',exact=True).click()
        rendered_model(page, name if animation else None)
        print(f'{category} / {name}: grid image, detail image, direct PNG and 3D verified.',flush=True)

    # A transient image failure must be recoverable from the open dialog.
    category,name,filename,_=DIRECT_PREVIEWS[2]
    expected=site+'/images/3d/'+filename
    block=True
    def transient(route):
        route.abort() if block else route.continue_()
    retry_context=page.context.browser.new_context(viewport={'width':1024,'height':800})
    retry_page=retry_context.new_page()
    try:
        retry_page.route(expected+'*',transient)
        tile=select_tile(retry_page,site,category,name)
        tile.get_by_text('Preview unavailable',exact=True).wait_for(timeout=60000)
        tile.click()
        detail=retry_page.locator('dialog[open]')
        retry=detail.get_by_role('button',name='Retry',exact=True)
        retry.wait_for(timeout=60000)
        block=False
        retry.click()
        decoded_preview(retry_page,detail.locator('.asset-media'),expected)
        print('Direct PNG recovered after a simulated failed request and Retry.',flush=True)
    finally:
        retry_context.close()


def verify(site, chrome=None, wifi=False, direct_only=False):
    url = site.rstrip('/')
    with sync_playwright() as engine:
        with engine.chromium.launch(executable_path=chrome, headless=True,
                                    args=['--enable-unsafe-swiftshader']) as browser:
            page = browser.new_page(viewport={'width': 1024, 'height': 800})
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            check_direct_previews(page,url)
            if direct_only:
                assert not errors, errors
                return
            check_sprite(page,url,'2d',SOURCE,IMAGE_ID,[16,16],PNG,ORIGINAL)
            print('Original 16 × 16 sprite and source bytes verified.')
            if wifi:
                check_sprite(page,url,'wifi','dwc/utility.bin/char/jb2Menu.nsc.l','dwc/utility.bin#203/layer/j',
                             [256,192],'7164bbb7fb5fedc667870075aedd2ccdb47a804835205c32eaf648c576762d5d',
                             '07ede3de13913ea6d4323be21c543b77c25723b34372d82344cb627822ef1857')
                print('Original Japanese Wi-Fi menu layer and source bytes verified.')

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
    parser.add_argument('--wifi',action='store_true',help='Also check the Nintendo Wi-Fi setup collection.')
    parser.add_argument('--direct-only',action='store_true',help='Check the site-hosted model and animation previews only.')
    args=parser.parse_args()
    chrome=args.chrome or shutil.which('chromium') or shutil.which('google-chrome')
    windows_chrome=Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Google/Chrome/Application/chrome.exe'
    if not chrome and windows_chrome.is_file():
        chrome=str(windows_chrome)
    verify(args.site,chrome,args.wifi,args.direct_only)
