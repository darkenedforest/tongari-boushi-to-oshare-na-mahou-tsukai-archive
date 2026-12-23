"""Muted phone-sized dialogue checks on local preview. Visual pass is separate."""
from pathlib import Path
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[2]
out=root/'game-runtime/tests/recordings'
out.mkdir(exist_ok=True)
args=['--mute-audio','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader']
with sync_playwright() as pw:
    try: browser=pw.chromium.launch(headless=True,args=args)
    except Exception: browser=pw.chromium.launch(channel='msedge',headless=True,args=args)
    for name,w,h in [('landscape',844,390),('portrait',390,844)]:
        context=browser.new_context(viewport={'width':w,'height':h},is_mobile=True,has_touch=True,device_scale_factor=1)
        page=context.new_page(); errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto('http://127.0.0.1:8737/',wait_until='domcontentloaded')
        page.wait_for_function('window.previewState?.scene===14',timeout=120000)
        page.screenshot(path=str(out/f'mobile-{name}-hall-v2.png'))
        page.locator('#interact').tap();page.locator('#dialog').wait_for(state='visible');page.wait_for_timeout(900)
        page.screenshot(path=str(out/f'mobile-{name}-dialogue-v2.png'))
        assert page.locator('#interact').is_hidden() and page.locator('#touch').is_hidden()
        canvas=page.locator('#canvas').bounding_box();dialog=page.locator('#dialog').bounding_box()
        assert dialog['height']<canvas['height']*.38, (name,dialog,canvas)
        assert dialog['y']+dialog['height']<=canvas['y']+canvas['height']+.5, (name,dialog,canvas)
        assert canvas['width']/canvas['height']>=1.33, (name,canvas)
        page.locator('#close').tap();assert page.locator('#interact').is_visible()
        assert not errors,errors
        print(name,'tap dialogue/close PASS',canvas,flush=True);context.close()
    browser.close()
