"""Muted field camera/picking regression through normal controls."""
from pathlib import Path
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[2]
out=root/'game-runtime/tests/recordings'
args=['--mute-audio','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader']
with sync_playwright() as p:
    try: browser=p.chromium.launch(headless=True,args=args)
    except Exception: browser=p.chromium.launch(channel='msedge',headless=True,args=args)
    for name,w,h,touch in [('desktop',1280,720,False),('portrait',390,844,True),('landscape',844,390,True)]:
        context=browser.new_context(viewport={'width':w,'height':h},is_mobile=touch,has_touch=touch,device_scale_factor=1)
        page=context.new_page(); errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto('http://127.0.0.1:8737/',wait_until='domcontentloaded')
        page.wait_for_function('window.previewState?.scene===14',timeout=120000)
        if not touch:
            page.locator('#canvas').focus();page.keyboard.down('s')
            page.wait_for_function('window.previewState?.scene===1000',timeout=15000);page.keyboard.up('s')
        else:
            cdp=context.new_cdp_session(page)
            def hold_button(label,ms,until=None):
                box=page.get_by_role('button',name=label).bounding_box()
                point={'x':box['x']+box['width']/2,'y':box['y']+box['height']/2}
                cdp.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[point]})
                try:
                    if until:page.wait_for_function(until,timeout=15000)
                    else:page.wait_for_timeout(ms)
                finally:cdp.send('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]})
            hold_button('Move down',0,'window.previewState?.scene===1000')
        page.wait_for_function('!window.previewState.traveling && window.previewState.loading_scene===-1',timeout=15000)
        page.wait_for_timeout(500)
        before=page.evaluate('window.previewState.checkpoint')
        if not touch:
            box=page.locator('#canvas').bounding_box()
            page.mouse.move(box['width']*.72,box['height']*.72);page.mouse.down();page.wait_for_timeout(560);page.mouse.up()
        else:
            hold_button('Move right',550)
        page.wait_for_timeout(400)
        after=page.evaluate('window.previewState.checkpoint')
        assert after[1]>before[1]+.35, (name,before,after)
        assert after[0]==1000 and abs(after[2]-3)<.05
        page.screenshot(path=str(out/f'g4-camera-field-{name}.png'))
        assert not errors, errors
        print(name,'field input PASS',before,after,flush=True)
        context.close()
    browser.close()
