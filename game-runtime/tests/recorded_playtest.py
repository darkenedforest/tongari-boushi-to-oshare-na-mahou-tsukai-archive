"""Record actual navigation with mute; visual assessment is independent of assertions."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import json,time
root=Path(__file__).resolve().parents[2]
out=root/'game-runtime/tests/recordings'
out.mkdir(exist_ok=True)
args=['--mute-audio','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader']
with sync_playwright() as p:
    try: browser=p.chromium.launch(headless=True,args=args)
    except Exception: browser=p.chromium.launch(channel='msedge',headless=True,args=args)
    ctx=browser.new_context(viewport={'width':1280,'height':720},record_video_dir=str(out),record_video_size={'width':1280,'height':720})
    page=ctx.new_page()
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto('http://127.0.0.1:8737/',wait_until='domcontentloaded')
    page.wait_for_function("window.previewState?.scene===14",timeout=120000)
    start=time.monotonic()
    log=[]
    def mark(name):
        state=page.evaluate("window.previewState")
        log.append({'time_after_ready':round(time.monotonic()-start,2),'action':name,'state':state}); print(log[-1],flush=True)
    def walk(key,ms):
        page.locator('#canvas').focus();page.keyboard.down(key);page.wait_for_timeout(ms);page.keyboard.up(key);page.wait_for_timeout(450)
    mark('Ready');page.wait_for_timeout(1000)
    page.keyboard.press('e');page.locator('#dialog').wait_for(state='visible');page.wait_for_timeout(2200);mark('Reginald greeting')
    page.screenshot(path=str(out/'dialogue-corrected.png'))
    page.locator('#close').click();page.wait_for_timeout(400);mark('Dialogue closed')
    walk('d',900);mark('Right walk and stop');walk('a',900);mark('Left walk and stop')
    state=page.evaluate("window.previewState")
    if abs(state['checkpoint'][1]-15)>1:walk('a' if state['checkpoint'][1]>15 else 'd',int(abs(state['checkpoint'][1]-15)/4.1*1000))
    page.locator('#canvas').focus();page.keyboard.down('s')
    page.wait_for_function("window.previewState?.scene===1000",timeout=12000);page.keyboard.up('s');page.wait_for_function('window.previewState?.scene===1000 && !window.previewState.traveling',timeout=15000);page.wait_for_timeout(600);mark('Outside arrival')
    walk('d',850);mark('Outdoor right');walk('a',850);mark('Outdoor left')
    walk('w',100);page.keyboard.press('e');page.wait_for_function('window.previewState?.scene===14 && !window.previewState.traveling',timeout=15000);page.wait_for_timeout(600);mark('Return interaction')
    page.wait_for_timeout(800)
    vid=page.video.path();ctx.close();browser.close()
    print('Recorded',vid,'errors',errors,flush=True)
    (out/'latest.json').write_text(json.dumps({'video':str(vid),'errors':errors,'steps':log},indent=2),encoding='utf8')
