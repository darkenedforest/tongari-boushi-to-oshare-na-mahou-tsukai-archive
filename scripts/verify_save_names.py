"""Exercise registration name limits in Chromium with a synthetic cartridge save.

Supply the local or published archive /save-files/ URL. Only the selected
origin's GET/HEAD requests can reach the network; all uploads are refused.
"""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from playwright.sync_api import expect, sync_playwright

SLOT = 0x100
CARD = 0x1149c
FIELDS = {'Player name': (CARD, 22), 'School name': (0x47e, 22), 'Shop name': (CARD+0x16, 50)}


def checksum(region):
    total = 0
    for i in range(2, len(region), 2):
        total += int.from_bytes(region[i:i+2], 'little')
    while total >> 16:
        total = (total & 65535) + (total >> 16)
    return (~total & 65535).to_bytes(2, 'little')


def synthetic():
    data = bytearray([255]) * 0x80000
    data[:16] = 'とんがり　２．５'.encode('utf-16le')
    data[0x10:0x12] = bytes(2)
    for start in (SLOT,0x40000):
        slot = memoryview(data)[start:start+0x3ff00]
        slot[:0x1cdf0] = bytes(0x1cdf0)
        slot[2:4] = (0x161).to_bytes(2,'little')
        slot[6] = 1
        for name,(at,width) in FIELDS.items():
            sample = {'Player name':'Luna','School name':'Mori','Shop name':'Star'}[name].encode('utf-16le')
            slot[at:at+len(sample)] = sample
        slot[CARD+0x48] = 0x5a
        slot[0x494] = 26
        player = slot[0x1cdf0:0x1cdf0+0x22f8]
        player[:] = bytes(len(player))
        player[0x1fda] = 1
        for region in (player,slot[:0x14],slot[0x14:0x1cdf0]):
            region[0:2] = checksum(region)
    return bytes(data)


def origin(url):
    parsed = urlsplit(url)
    return parsed.scheme, parsed.hostname, parsed.port or (443 if parsed.scheme == 'https' else 80)


def verify(url, channel):
    allowed = origin(url)
    if allowed[1] not in ('localhost','127.0.0.1','::1','darkenedforest.github.io'):
        raise ValueError('Expected a loopback preview or the public archive.')
    if allowed[1]=='darkenedforest.github.io' and allowed[0]!='https':
        raise ValueError('Unexpected public archive scheme.')
    data = synthetic()
    names = {'Player name':'W'*10, 'School name':'あ'*5+'WII', 'Shop name':'A'*24}
    with sync_playwright() as ap, TemporaryDirectory() as temp:
        browser = ap.chromium.launch(channel=channel, headless=True)
        ctx = browser.new_context(accept_downloads=True,service_workers='block')
        leaks = []
        ctx.route('**/*',lambda route: route.continue_() if origin(route.request.url)==allowed and
                  route.request.method in ('GET','HEAD') else route.abort())
        ctx.on('response',lambda resp: leaks.append(resp.status) if origin(resp.url)!=allowed or
               resp.request.method not in ('GET','HEAD') else None)
        page=ctx.new_page()
        page.goto(url,wait_until='domcontentloaded')
        def load(payload):
            page.locator('input[type=file]').first.set_input_files({
                'name':'synthetic.sav','mimeType':'application/octet-stream','buffer':payload,
            })
            page.get_by_role('button',name='Edit names',exact=True).click()
        load(data)
        apply=page.get_by_role('button',name='Apply names',exact=True)
        for label,(_,size) in FIELDS.items():
            box=page.get_by_role('textbox',name=label,exact=True)
            units=size//2-1
            # Paste rather than silently truncating the extra character.
            box.fill('I'*(units+1))
            expect(box).to_have_value('I'*(units+1))
            expect(page.get_by_text(f'{label} must fit in {units} characters.',exact=True)).to_be_visible()
            expect(apply).to_be_disabled()
            wide=12 if label=='Shop name' else 6
            box.fill('あ'*(wide+1))
            expect(page.get_by_text(f'{label} is {(wide+1)*10} pixels wide. The game allows {wide*10}.',exact=True)).to_be_visible()
            expect(apply).to_be_disabled()
            box.fill('▼')
            expect(page.get_by_text(f'{label} must stay on one line.',exact=True)).to_be_visible()
            expect(apply).to_be_disabled()
            box.fill(names[label])
        apply.click()
        expect(page.get_by_text('Edit names applied.',exact=True)).to_be_visible()
        with page.expect_download() as task:
            page.get_by_role('button',name='Download edited save',exact=True).click()
        result=Path(temp)/'download.sav'
        task.value.save_as(str(result))
        actual=result.read_bytes()
        expected=bytearray(data)
        for label,(offset,width) in FIELDS.items():
            value=names[label].encode('utf-16le')
            expected[SLOT+offset:SLOT+offset+width]=value+bytes(width-len(value))
        expected[SLOT+0x14:SLOT+0x16]=checksum(expected[SLOT+0x14:SLOT+0x1cdf0])
        assert actual==expected, 'Unexpected save data outside name entries/checksum'
        page.goto(url,wait_until='domcontentloaded')
        load(actual)
        for label,name in names.items():
            expect(page.get_by_role('textbox',name=label,exact=True)).to_have_value(name)
        assert not leaks
        ctx.close()
        browser.close()
    print('Passed registration UI feedback, exact exported bytes and reimport; zero external responses.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('url')
    parser.add_argument('--channel',default='chrome')
    args=parser.parse_args()
    verify(args.url,args.channel)
