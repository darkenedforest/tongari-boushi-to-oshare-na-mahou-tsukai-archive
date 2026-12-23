"""Muted player-eye exploration from the actual preview start, without teleporting."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import json,time,sys
root=Path(__file__).resolve().parents[2];out=root/'game-runtime/tests/recordings';out.mkdir(exist_ok=True)
args=['--mute-audio','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader']
with sync_playwright() as p:
    try: browser=p.chromium.launch(headless=True,args=args)
    except Exception: browser=p.chromium.launch(channel='msedge',headless=True,args=args)
    ctx=browser.new_context(viewport={'width':1280,'height':720},record_video_dir=str(out),record_video_size={'width':1280,'height':720})
    page=ctx.new_page();errors=[];steps=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto('http://127.0.0.1:8737/',wait_until='domcontentloaded');page.wait_for_function('window.previewState?.scene===14',timeout=120000)
    start=time.monotonic()
    def mark(action):
        data=dict(time_after_ready=round(time.monotonic()-start,2),action=action,state=page.evaluate('window.previewState'));steps.append(data);print(data,flush=True)
    def walk(k,ms):
        page.locator('#canvas').focus();page.keyboard.down(k);page.wait_for_timeout(ms);page.keyboard.up(k);page.wait_for_timeout(250);mark(f'{k} {ms}ms')
    page.locator('#canvas').focus();page.keyboard.down('s');page.wait_for_function('window.previewState?.scene===1000',timeout=12000);page.keyboard.up('s');page.wait_for_function('!window.previewState.traveling',timeout=15000);mark('outside')
    # Ordinary attempts: away from the dorm, across the near path, back along the facade,
    # down the open field and toward a lane. Leave collisions intact.
    stairs='--stairs' in sys.argv
    inputs=[('s',6000),('s',1500),('a',1800),('d',1800),('w',5500)] if stairs else [('s',1850),('a',2800),('w',1200),('a',2300),('s',1500),('d',1300),('s',2100),('a',2400),('w',1800)]
    for k,ms in inputs: walk(k,ms)
    page.wait_for_timeout(600);page.screenshot(path=str(out/'field-exploration-end.png'))
    vid=page.video.path();ctx.close();browser.close();print('Recorded',vid,'errors',errors,flush=True)
    (out/('field-stairs-latest.json' if stairs else 'field-exploration-latest.json')).write_text(json.dumps(dict(video=str(vid),steps=steps,errors=errors),indent=2),encoding='utf8')
