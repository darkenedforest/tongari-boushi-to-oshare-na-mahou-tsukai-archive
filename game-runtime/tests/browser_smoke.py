import os, pathlib, threading, functools, json, time
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright
root=pathlib.Path(__file__).resolve().parents[2]
class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
s=ThreadingHTTPServer(("127.0.0.1",0),functools.partial(Quiet,directory=str(root/'public/play-preview')))
threading.Thread(target=s.serve_forever,daemon=True).start()
errors=[]; requests=[]
with sync_playwright() as p:
    try: browser=p.chromium.launch(headless=True,args=['--mute-audio','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader'])
    except Exception: browser=p.chromium.launch(channel='msedge',headless=True,args=['--mute-audio','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader'])
    page=browser.new_page(viewport={'width':1280,'height':720})
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.on('console',lambda m: errors.append(m.text) if m.type=='error' else None)
    page.on('request',lambda r: requests.append(r.url))
    page.goto(f'http://127.0.0.1:{s.server_port}/',wait_until='domcontentloaded')
    try:
        page.wait_for_function("window.previewState?.scene === 14",timeout=120000)
        before=page.evaluate("window.previewState");print('BEFORE',json.dumps(before),flush=True)
        page.screenshot(path=str(root/'game-runtime/tests/dorm-preview.png'))
        page.locator('#canvas').focus();page.keyboard.press('e')
        page.locator('#dialog').wait_for(state='visible',timeout=5000)
        assert page.locator('#speaker').inner_text()=='Reginald'
        page.screenshot(path=str(root/'game-runtime/tests/reginald-preview.png'))
        page.keyboard.down('d');page.wait_for_timeout(500);page.keyboard.up('d')
        assert abs(page.evaluate("window.previewState.checkpoint[1]")-before['checkpoint'][1])<0.1
        page.locator('#close').click()
        page.locator('#canvas').focus();page.keyboard.down('d');page.wait_for_timeout(1200);page.keyboard.up('d');page.wait_for_timeout(500)
        after=page.evaluate("window.previewState");print('AFTER',json.dumps(after),flush=True)
        assert after['checkpoint'][1]>before['checkpoint'][1]+1, 'Player did not move right'
        # Re-enter the hall exit from original spawn and test a real route by walking down.
        page.evaluate("Module.ccall('tbo_local_start',null,['string','number','number','number','number','number'],['Apprentice',0,14,15,0,8])")
        page.locator('#canvas').focus();page.keyboard.down('s')
        page.wait_for_function("window.previewState?.scene===1000",timeout=10000);page.keyboard.up('s')
        page.wait_for_function('window.previewState?.scene===1000 && !window.previewState.traveling',timeout=15000)
        page.wait_for_timeout(500);print('FIELD',json.dumps(page.evaluate("window.previewState")),flush=True)
        page.screenshot(path=str(root/'game-runtime/tests/field-preview.png'))
        assert not any('/world' in u or '/api/session' in u for u in requests), 'Multiplayer request detected'
        print('ERRORS',json.dumps(errors),'REQUESTS',len(requests),flush=True)
        assert not errors,errors
    except Exception:
        print('STATUS',page.locator('#status').inner_text(),'ERRORS',errors,'REQUESTS',requests[-10:],flush=True)
        raise
    finally: browser.close();s.shutdown()
