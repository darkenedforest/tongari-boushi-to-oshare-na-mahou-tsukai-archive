"""Browser regression for the DS room planner. Start the archive locally, then run:

    python -m pip install playwright
    python scripts/test_save_room_gestures.py --url http://127.0.0.1:4321/tongari-boushi-to-oshare-na-mahou-tsukai-archive/save-files/

Uses a generated single-player fixture and an installed Chromium browser. Optionally
set --chrome to its executable. All capture requests are fulfilled inside the test.
"""
import argparse
import struct
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


def room_fixture():
    """One wardrobe at (1,1) in an otherwise empty, valid DS room."""
    data = bytearray(0x80000)
    data[:16] = 'とんがり　２．５'.encode('utf-16le')
    bank = 0x100
    struct.pack_into('<H', data, bank + 2, 0x161)
    data[bank + 6] = 1
    room = bank + 0x9ab0 + 5 * 0x124
    struct.pack_into('<H3xBB2x', data, room, 3222, 1, 1)
    for offset, size in [(0, 20), (20, 0x1cddc), (0x1cdf0, 0x22f8)]:
        start = bank + offset
        total = sum(x[0] for x in struct.iter_unpack('<H', data[start + 2:start + size]))
        while total > 0xffff:
            total = (total & 0xffff) + (total >> 16)
        struct.pack_into('<H', data, start, (~total) & 0xffff)
    return bytes(data)


def run(url, executable):
    origin = urlsplit(url)
    if origin.scheme != 'http' or origin.hostname not in ('localhost', '127.0.0.1'):
        raise ValueError('Run this test against a loopback archive server.')

    def intercept(route):
        req = route.request
        dest = urlsplit(req.url)
        if req.method in ('GET', 'HEAD') and dest.netloc == origin.netloc:
            return route.continue_()
        if req.method == 'POST' and dest.path == '/api/uploads':
            return route.fulfill(json={'uploadUrl': f'http://{origin.netloc}/test-capture',
                                       'object': 'test-only', 'publicUrl': None, 'headers': {}},
                                 headers={'Access-Control-Allow-Origin': '*'})
        if req.method in ('POST', 'PUT', 'OPTIONS'):
            return route.fulfill(status=204, headers={'Access-Control-Allow-Origin': '*'})
        return route.fulfill(status=200, body='')

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=executable)
        try:
            ctx = browser.new_context(viewport={'width': 1440, 'height': 960}, service_workers='block')
            ctx.route('**/*', intercept)
            page = ctx.new_page()
            page.goto(url, wait_until='domcontentloaded')
            # Astro renders the file input before the React change handler is installed.
            page.wait_for_function("() => {const i=document.querySelector('.save-desk')?.closest('astro-island');return i && !i.hasAttribute('ssr')}")
            page.get_by_label('Open Nintendo DS save').set_input_files(
                {'name': 'room-gesture.sav', 'mimeType': 'application/octet-stream', 'buffer': room_fixture()})
            page.get_by_role('navigation', name='Save sections').get_by_role('button', name='Rooms').click()
            catalog = page.get_by_role('complementary', name='Room catalog')
            board = page.locator('.desk-floor')
            wall = page.locator('.desk-back-wall')
            undo = page.get_by_role('button', name='Undo', exact=True)

            def cell(x, y):
                return page.locator(f'[data-desk-target="cell:{x}:{y}"]')

            def drag(source, target=None, border=False):
                # Keep the board and its side-by-side catalog on screen during the gesture.
                board.evaluate("e => e.scrollIntoView({block:'center',behavior:'instant'})")
                source.scroll_into_view_if_needed()
                a = source.bounding_box()
                b = (board if border else target).bounding_box()
                sx, sy = a['x'] + a['width'] / 2, a['y'] + a['height'] / 2
                tx = b['x'] + (1 if border else b['width'] / 2)
                ty = b['y'] + b['height'] / 2
                page.mouse.move(sx, sy)
                page.mouse.down()
                page.mouse.move(sx + 9, sy, steps=3)
                page.mouse.move(tx, ty, steps=12)
                page.mouse.up()

            for category, swatch in [('Walls', 'wallpaper-swatch'), ('Floors', 'flooring')]:
                catalog.get_by_role('button', name=category, exact=True).click()
                current = page.locator(f'[data-desk-target="{swatch}"]')
                old = current.inner_text().strip().splitlines()[-1]
                choices = catalog.locator('[data-desk-source]')
                expect(choices.first).to_be_visible()
                source = next(choice for choice in choices.all() if choice.get_attribute('data-desk-source') != old)
                name = source.get_attribute('data-desk-source')
                for target in [cell(4, 4), cell(1, 1), wall, None]:
                    drag(source, target, border=target is None)
                    expect(current).to_contain_text(name)
                    undo.click()
                    expect(current).to_contain_text(old)

            catalog.get_by_role('button', name='Furniture', exact=True).click()
            catalog.get_by_role('searchbox').fill('60s Bed')
            bed = catalog.locator('[data-desk-source="60s Bed"]').first
            drag(bed, cell(3, 4))
            expect(cell(4, 4)).to_have_attribute('data-desk-source', '60s Bed')
            cell(2, 6).click()
            cell(3, 4).click()
            expect(page.get_by_role('button', name='Move', exact=True)).to_have_count(0)
            cell(5, 6).click()
            expect(cell(6, 6)).to_have_attribute('data-desk-source', '60s Bed')
            undo.click()
            expect(cell(3, 4)).to_have_attribute('data-desk-source', '60s Bed')
            cell(3, 4).focus()
            page.keyboard.press('Space')
            cell(3, 6).focus()
            page.keyboard.press('Enter')
            expect(cell(4, 6)).to_have_attribute('data-desk-source', '60s Bed')
            undo.click()
            expect(cell(3, 4)).to_have_attribute('data-desk-source', '60s Bed')
        finally:
            browser.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', required=True)
    parser.add_argument('--chrome', default=None, help='Installed Chromium/Chrome executable')
    options = parser.parse_args()
    run(options.url, options.chrome)
