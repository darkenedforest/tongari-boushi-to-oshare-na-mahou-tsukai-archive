"""Exercise the Player editor in a local Chromium session with a disposable DS save.

Example: python scripts/verify_player_controls.py LOCAL_SAVE_FILES_URL PRIVATE_TEST_SAVE
The save must have a player with an equipped license title and wand. All requests
other than GET/HEAD to the specified loopback origin are intercepted and aborted.
"""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def origin(url):
    parsed = urlsplit(url)
    return parsed.scheme, parsed.hostname, parsed.port or (443 if parsed.scheme == 'https' else 80)


def local_context(browser, url, **options):
    allowed = origin(url)
    if allowed[0] not in ('http', 'https') or allowed[1] not in ('127.0.0.1', 'localhost', '::1'):
        raise ValueError('This verifier accepts only a loopback preview URL.')
    ctx = browser.new_context(service_workers='block', **options)
    blocked, leaks = [], []

    def intercept(route):
        request = route.request
        if origin(request.url) == allowed and request.method in ('GET', 'HEAD'):
            route.continue_()
        else:
            blocked.append(request.method)
            route.abort()

    def audit(response):
        if response.url.startswith(('http://', 'https://')) and (
                origin(response.url) != allowed or response.request.method not in ('GET', 'HEAD')):
            leaks.append(response.status)

    ctx.route('**/*', intercept)
    ctx.on('response', audit)
    return ctx, blocked, leaks


def open_save(ctx, url, save):
    page = ctx.new_page()
    page.goto(url, wait_until='domcontentloaded')
    page.locator('input[type=file]').first.set_input_files(str(save))
    panel = page.locator('.desk-player')
    expect(panel).to_be_visible(timeout=30000)
    return page, panel


def press(page, name):
    return page.get_by_role('button', name=name, exact=True)


def drag_mouse(page, source, dest):
    dest.evaluate('e=>e.scrollIntoView({block:"center"})')
    box, target = source.bounding_box(), dest.bounding_box()
    x, y = box['x']+box['width']/2, box['y']+box['height']/2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x+12, y, steps=4)
    page.mouse.move(target['x']+target['width']/2, target['y']+target['height']/2, steps=12)
    page.mouse.up()


def drag_touch(page, ctx, source, dest):
    dest.evaluate('e=>e.scrollIntoView({block:"center"})')
    box, target = source.bounding_box(), dest.bounding_box()
    x, y = box['x']+box['width']/2, box['y']+box['height']/2
    to_x, to_y = target['x']+target['width']/2, target['y']+target['height']/2
    cdp = ctx.new_cdp_session(page)
    def touch(kind, points):
        cdp.send('Input.dispatchTouchEvent', {'type':kind, 'touchPoints':points})
    def point(a, b):
        return {'x':a,'y':b,'id':1,'radiusX':5,'radiusY':5}
    touch('touchStart', [point(x,y)])
    page.wait_for_timeout(350)
    for i in range(1,13):
        touch('touchMove', [point(x+(to_x-x)*i/12,y+(to_y-y)*i/12)])
        page.wait_for_timeout(16)
    touch('touchEnd', [])
    cdp.detach()


def desktop(browser, url, save):
    ctx, blocked, leaks = local_context(browser,url,viewport={'width':1200,'height':940},accept_downloads=True)
    page, panel = open_save(ctx,url,save)
    assert not panel.get_by_role('spinbutton').count() and not panel.locator('select').count()
    press(page,'Edit names').click()
    expect(page.get_by_label('School name',exact=True)).to_be_visible()
    press(page,'Cancel').click()
    balances = [int(v.replace(',','')) for v in panel.locator('.player-accounts b').all_inner_texts()]
    delta = 100 if balances[0] <= 999899 else -100
    sign, prep = ('Add','to') if delta > 0 else ('Remove','from')
    press(page,sign).click()
    press(page,f'{sign} 100 Ritch {prep} wallet').click()
    bank = 222222 if balances[1] != 222222 else 111111
    panel.locator('.player-accounts button').nth(1).click()
    press(page,'Set exact amount').click()
    page.get_by_label('Exact bank balance').fill(str(bank))
    press(page,'Set amount').click()
    press(page,'Apply balances').click()
    expect(page.get_by_text('1 change',exact=True)).to_be_visible()
    press(page,'Wizard license').click()
    previous = panel.locator('.player-license .player-stepper strong').inner_text()
    stars = 3 if previous!='23' else 4
    press(page,'Wizard badge tier 2').click()
    press(page,f'{stars} wizard stars').click()
    press(page,'Choose rank').click()
    press(page,'Forgetful Wizard').click()
    press(page,'Apply license').click()
    expect(page.get_by_text('Edit wizard license applied.',exact=True)).to_be_visible()

    wand = panel.locator('[data-desk-target="wand"]')
    title = panel.locator('[data-desk-target="title"]')
    assert wand.is_enabled() and title.is_enabled(), 'A save with equipped gear is required.'
    wand.click()
    source = press(page,'Equip Skull Staff')
    original_title = title.inner_text()
    drag_mouse(page,source,title)
    assert title.inner_text() == original_title and source.is_visible()
    drag_mouse(page,source,wand)
    expect(wand).to_contain_text('Skull Staff')
    title.click()
    press(page,'Equip 2-Star Magus').focus()
    page.keyboard.press('Space')
    title.focus()
    page.keyboard.press('Enter')
    expect(title).to_contain_text('2-Star Magus')
    wand.click()
    source = press(page,'Equip Pretty Cane')
    source.focus()
    page.keyboard.press('Space')
    page.keyboard.press('Escape')
    expect(wand).to_contain_text('Skull Staff')
    source.click()
    expect(wand).to_contain_text('Pretty Cane')

    press(page,'Shop & fashion').click()
    press(page,'Set Meister level 30, Three-Star Meister').click()
    press(page,'Increase meister level').click()
    press(page,'Four-Star Style Leader').click()
    apply = press(page,'Apply progress')
    if apply.is_visible():
        apply.click()
    with TemporaryDirectory() as temp:
        with page.expect_download() as dl:
            press(page,'Download edited save').click()
        output = Path(temp)/'checked.sav'
        dl.value.save_as(str(output))
        data = output.read_bytes()
    raw = save.read_bytes()
    idx = raw[0x10] >> 6
    record = (0x40000 if raw[0x10] & (4<<idx) else 0x100) + 0x1cdf0 + idx*0x22f8
    world = 0x40000 if raw[0x10] & 2 else 0x100
    def read(data, offset, size): return int.from_bytes(data[offset:offset+size], 'little')
    assert read(data,record+0x1e0,4)==balances[0]+delta and read(data,record+0x1e4,4)==bank
    assert data[record+0x1fda:record+0x1fdc] == bytes([20+stars,18])
    assert read(data,record+0x1112+35,2)==5752
    wand_at=record+0x1112+(30 if raw[record+0x20f7]&0x40 else 40)
    old_wand=read(raw,wand_at,2)
    assert read(data,wand_at,2)==old_wand + (0xeb97-old_wand)%12 - 2
    assert data[world+0x1cc3a+idx]==31 and data[world+0x1cde8+idx]==4
    assert all(data[record+0x117b+31*i]==4 for i in range(12))
    assert not leaks
    ctx.close()
    return len(blocked)


def mobile(browser,url,save):
    ctx, blocked, leaks = local_context(browser,url,viewport={'width':375,'height':812},is_mobile=True,has_touch=True)
    page,panel = open_save(ctx,url,save)
    for width in [320,375,768]:
        page.set_viewport_size({'width':width,'height':812})
        for name in ['Profile','Wizard license','Shop & fashion']:
            press(page,name).tap()
            assert panel.evaluate('el=>el.scrollWidth<=el.clientWidth+1')
    page.set_viewport_size({'width':375,'height':812})
    press(page,'Wizard license').tap()
    press(page,'Wizard badge tier 2').tap()
    press(page,'4 wizard stars').tap()
    press(page,'Clear stars').tap()
    expect(panel.locator('.player-license .player-stepper strong')).to_have_text('20')
    title=panel.locator('[data-desk-target="title"]')
    title.tap()
    drag_touch(page,ctx,press(page,'Equip 1-Star Magus'),title)
    expect(title).to_contain_text('1-Star Magus')
    title.tap()
    press(page,'Equip Grand Magus').tap()
    expect(title).to_contain_text('Grand Magus')
    assert not leaks
    ctx.close()
    return len(blocked)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('url')
    parser.add_argument('save', type=Path)
    parser.add_argument('--channel',default='chrome')
    args=parser.parse_args()
    with sync_playwright() as ap:
        browser=ap.chromium.launch(channel=args.channel,headless=True)
        assert args.save.exists()
        count=desktop(browser,args.url,args.save)+mobile(browser,args.url,args.save)
        browser.close()
    print(f'Player byte, drag and viewport checks passed. Blocked {count} requests; zero external responses.')
