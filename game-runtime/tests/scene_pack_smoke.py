"""Cold-load and network-gated scene transition regression; muted normal controls."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import json, time, threading, functools
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

root=Path(__file__).resolve().parents[2]
preview=root/'public/play-preview'
manifest=json.loads((preview/'packs/manifest.json').read_text(encoding='utf8'))
class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
server=ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(preview)))
threading.Thread(target=server.serve_forever,daemon=True).start()
args=['--mute-audio','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader']
try:
    with sync_playwright() as p:
        try: browser=p.chromium.launch(headless=True,args=args)
        except Exception: browser=p.chromium.launch(channel='msedge',headless=True,args=args)
        ctx=browser.new_context(viewport={'width':1280,'height':720})
        page=ctx.new_page(); errors=[]; requests=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
        page.on('request',lambda r: requests.append(r.url))
        began=time.monotonic()
        page.goto(f'http://127.0.0.1:{server.server_port}/',wait_until='domcontentloaded')
        page.wait_for_function('window.previewState?.scene===14 && window.previewState.loading_scene===-1',timeout=30000)
        startup_time=time.monotonic()-began
        boot=page.evaluate('window.previewDownloads')
        assert boot['groups']==['boot'],boot
        assert boot['compressedBytes']==manifest['groups']['boot']['compressed_bytes']
        startup=page.evaluate('performance.getEntriesByType("resource").map(r=>({name:new URL(r.name).pathname,bytes:r.encodedBodySize,transfer:r.transferSize}))')
        assert not any('game.data' in u for u in requests)
        session=ctx.new_cdp_session(page)
        session.send('Network.enable')
        session.send('Network.emulateNetworkConditions',{'offline':False,'latency':100,'downloadThroughput':1500000,'uploadThroughput':1000000})
        page.locator('#canvas').focus();page.keyboard.down('s')
        page.wait_for_function('window.previewState?.loading_scene===1000',timeout=15000)
        page.keyboard.up('s')
        paused=page.evaluate('window.previewState')
        page.keyboard.down('w');page.wait_for_timeout(600);page.keyboard.up('w')
        after=page.evaluate('window.previewState')
        assert after['loading_scene']==1000 and after['tick']==paused['tick'] and after['checkpoint']==paused['checkpoint'],(paused,after)
        page.wait_for_function('window.previewState?.scene===1000&&!window.previewState.traveling&&window.previewState.loading_scene===-1',timeout=30000)
        session.send('Network.emulateNetworkConditions',{'offline':False,'latency':0,'downloadThroughput':-1,'uploadThroughput':-1})
        field=page.evaluate('window.previewDownloads')
        assert field['groups']==['boot','field'],field
        assert field['compressedBytes']==boot['compressedBytes']+manifest['groups']['field']['compressed_bytes']
        # Return via the visible dorm doorway. Cached boot must not redownload.
        page.locator('#canvas').focus();page.keyboard.down('w');page.wait_for_timeout(100);page.keyboard.up('w');page.keyboard.press('e')
        page.wait_for_function('window.previewState?.scene===14&&!window.previewState.traveling&&window.previewState.loading_scene===-1',timeout=20000)
        assert page.evaluate('window.previewDownloads')==field
        assert not errors,errors
        report={'startup_seconds_local':round(startup_time,3),'boot':boot,'startup_resources':startup,'startup_total_body_bytes':sum(x['bytes'] for x in startup),
                'field':field,'frozen_tick':paused['tick'],'requests':requests,'errors':errors,'cached_return':True}
        (root/'game-runtime/tests/recordings/scene-pack-smoke.json').write_text(json.dumps(report,indent=2),encoding='utf8')
        print(json.dumps(report,indent=2),flush=True)
        browser.close()
finally:
    server.shutdown()
