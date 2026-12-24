"""The actual source plaza approach, portal, and return, via normal user controls."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import json,time
root=Path(__file__).resolve().parents[2];out=root/'game-runtime/tests/recordings/mall-plaza';out.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
 b=p.chromium.launch(channel='chrome',headless=True,args=['--mute-audio','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader']);c=b.new_context(viewport={'width':1280,'height':720},record_video_dir=str(out),record_video_size={'width':1280,'height':720});page=c.new_page();errors=[];steps=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
 page.goto('http://127.0.0.1:8737/?plaza',wait_until='domcontentloaded');page.wait_for_function('window.previewState?.scene===1000 && window.previewState?.loading_scene<0',timeout=120000);page.wait_for_timeout(750);t0=time.monotonic()
 def mark(label):
  s=page.evaluate('window.previewState');steps.append(dict(label=label,time=round(time.monotonic()-t0,2),state=s['checkpoint']));print(steps[-1],flush=True);page.screenshot(path=str(out/(label+'.png')))
 def walk(k,ms,label):
  page.locator('#canvas').focus();page.keyboard.down(k);page.wait_for_timeout(ms);page.keyboard.up(k);page.wait_for_timeout(400);mark(label)
 mark('01-plaza');walk('w',1800,'02-entry');page.keyboard.press('e');page.wait_for_function('window.previewState?.scene===1001 && window.previewState?.loading_scene<0 && !window.previewState.traveling',timeout=20000);page.wait_for_timeout(500);mark('03-mall');walk('w',1100,'04-inside');walk('s',1300,'05-exit');page.keyboard.press('e');page.wait_for_function('window.previewState?.scene===1000 && window.previewState?.loading_scene<0 && !window.previewState.traveling',timeout=20000);page.wait_for_timeout(500);mark('06-return');vid=page.video.path();c.close();b.close();print('video',vid,'errors',errors);(out/'result.json').write_text(json.dumps(dict(steps=steps,video=str(vid),errors=errors),indent=2));assert not errors
