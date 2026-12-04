"""Browser test for a held garden plant crossing a section boundary.

Start the archive on localhost. Pass the private, game-generated planted-garden.sav
or its Minotaur-planted-bush-verification.zip, and a local Chrome if needed:

    python scripts/test_save_garden_gestures.py --url http://127.0.0.1:4321/tongari-boushi-to-oshare-na-mahou-tsukai-archive/save-files/ --fixture /path/to/planted-garden.sav

Requires Python Playwright and Chromium. The fixture stays in this browser context.
"""
import argparse
import hashlib
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright

SOURCE_HASH = 'ec5d09c86355616fcb3b383df442c48ecbb1ebd3761b8080f34d59adc23e5abe'
DESTINATION = (48, 69)
CASES = [
    ((45, 69), '4401000000', 'touch', '7dee14797c63e872a5b6bb458a65d5d5a9e19867d5020ca7f1bed2c229e06778'),
    ((50, 25), '9a01020000', 'keyboard', '30009895ecf931a68cb451905d1ce1db6120757f4bf26f5e34034db72abb4028'),
]


def read_fixture(path):
    if path.suffix.lower() == '.zip':
        with ZipFile(path) as archive:
            data = archive.read('replay/planted-garden.sav')
    else:
        data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError('Expected the generated Minotaur planted-garden fixture.')
    return data


def run(url, fixture, executable):
    origin = urlsplit(url)
    if origin.scheme != 'http' or origin.hostname not in ('localhost', '127.0.0.1'):
        raise ValueError('Use a loopback archive server.')

    def intercept(route):
        r = route.request
        dest = urlsplit(r.url)
        if dest.netloc == origin.netloc and r.method in ('GET', 'HEAD'):
            return route.continue_()
        # Even the archive's normal import submission terminates at the local test.
        if r.method == 'POST' and dest.path == '/api/uploads':
            return route.fulfill(json={'object': 'local-test', 'publicUrl': None,
                                       'headers': {}, 'uploadUrl': f'http://{origin.netloc}/test-capture'},
                                 headers={'Access-Control-Allow-Origin': '*'})
        return route.fulfill(status=204, headers={'Access-Control-Allow-Origin': '*'})

    with sync_playwright() as pw, tempfile.TemporaryDirectory() as tmp:
        browser = pw.chromium.launch(executable_path=executable)
        try:
            context = browser.new_context(has_touch=True, viewport={'width': 1400, 'height': 1000},
                                          service_workers='block', accept_downloads=True)
            context.route('**/*', intercept)
            page = context.new_page()
            cdp = context.new_cdp_session(page)

            def tile(x, z):
                return page.locator(f'[data-desk-target="garden:{x}:{z}"]')

            def section(x, z):
                return page.locator(f'[data-desk-target="section:{x // 16 * 16}:{z // 16 * 16}"]')

            def center(button):
                rect = button.bounding_box()
                if not rect:
                    raise AssertionError('Expected a visible garden control')
                return {'x': rect['x'] + rect['width'] / 2, 'y': rect['y'] + rect['height'] / 2, 'id': 1}

            def send(kind, points):
                cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': points})

            for (x, z), record, method, expected_hash in CASES:
                page.goto(url, wait_until='domcontentloaded')
                page.wait_for_function("""() => {const e=document.querySelector('.save-desk');
                  return e && !e.closest('astro-island')?.hasAttribute('ssr')}""")
                page.get_by_label('Open Nintendo DS save').set_input_files({
                    'name': 'planted-garden.sav', 'mimeType': 'application/octet-stream', 'buffer': fixture})
                page.get_by_role('navigation', name='Save sections').get_by_role('button', name='Garden').click()
                section(x, z).click()
                source = tile(x, z)
                dest = tile(*DESTINATION)
                undo = page.get_by_role('button', name='Undo', exact=True)
                if method == 'touch':
                    # The physical touch stays on its original DOM node when the grid changes.
                    # Changing sections must not detach that node before touchend.
                    page.locator('.garden-grid').evaluate("e => e.scrollIntoView({block:'center'})")
                    send('touchStart', [center(source)])
                    page.wait_for_timeout(320)
                    send('touchMove', [center(section(*DESTINATION))])
                    expect(dest).to_be_visible()
                    send('touchMove', [center(dest)])
                    expect(dest).to_have_attribute('data-desk-over', 'valid')
                    send('touchEnd', [])
                else:
                    source.focus()
                    page.keyboard.press('Space')
                    for dx, dz, key, count in [(-1, 0, 'ArrowLeft', x - DESTINATION[0]),
                                               (0, 1, 'ArrowDown', DESTINATION[1] - z)]:
                        for _ in range(count):
                            page.keyboard.press(key)
                            x, z = x + dx, z + dz
                            expect(tile(x, z)).to_be_focused()
                    page.keyboard.press('Enter')
                expect(undo).to_be_enabled()
                with page.expect_download() as download:
                    page.get_by_role('button', name='Download edited save').click()
                saved = Path(tmp) / 'export.sav'
                download.value.save_as(saved)
                data = saved.read_bytes()
                assert hashlib.sha256(data).hexdigest() == expected_hash
                offset = 0x40000 + 0x4ac + 5 * (DESTINATION[1] * 80 + DESTINATION[0])
                assert data[offset:offset + 5] == bytes.fromhex(record)
                undo.click()
                expect(undo).to_be_disabled()
        finally:
            browser.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', required=True)
    parser.add_argument('--fixture', type=Path, required=True)
    parser.add_argument('--chrome', default=None)
    options = parser.parse_args()
    run(options.url, read_fixture(options.fixture), options.chrome)
