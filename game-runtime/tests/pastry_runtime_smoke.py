"""Mute Chrome; normal inputs into the original pastry room, explore and leave."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import json,time
root=Path(__file__).resolve().parents[2];out=root/'game-runtime/tests/recordings/pastry-runtime';out.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
 b=p.chromium.launch(channel='chrome',headless=True,args=['--mute-audio','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader']);c=b.new_context(viewport={'width':1280,'height':720},record_video_dir=str(out),record_video_size={'width':1280,'height':720});page=c.new_page();errors=[];steps=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
 page.goto('http://127.0.0.1:8737/?mall',wait_until='domcontentloaded');page.wait_for_function('window.previewState?.scene===1001 && window.previewState?.loading_scene<0',timeout=120000);page.wait_for_timeout(500);page.locator('#canvas').focus();t0=time.monotonic()
 def pos():return page.evaluate('window.previewState.checkpoint')
 def mark(label):
  steps.append(dict(label=label,time=round(time.monotonic()-t0,2),state=pos()));print(steps[-1],flush=True);page.screenshot(path=str(out/(label+'.png')))
 def walk(k,ms):
  page.keyboard.down(k);page.wait_for_timeout(ms);page.keyboard.up(k);page.wait_for_timeout(300)
 def go(axis,target,tol=.22):
  for i in range(14):
   d=target-pos()[axis]
   if abs(d)<tol:return
   walk(('d' if d>0 else 'a') if axis==1 else ('s' if d>0 else 'w'),min(2000,max(85,int(abs(d)*250))))
  raise AssertionError((axis,target,pos()))
 try:
  go(1,-10.4);go(3,-8.5);mark('01-pastry-approach');page.keyboard.press('e');page.wait_for_function('window.previewState?.scene===1002 && window.previewState?.loading_scene<0 && !window.previewState.traveling',timeout=20000);page.wait_for_timeout(750);mark('02-shop-arrival');go(1,3);walk('w',1800);mark('03-case-contact');assert pos()[3]>4.2;go(3,7.8);go(1,5);walk('s',1100);page.wait_for_function('window.previewState?.scene===1001 && window.previewState?.loading_scene<0 && !window.previewState.traveling',timeout=20000);page.wait_for_timeout(500);mark('04-mall-return');assert not errors,errors
 finally:
  vid=page.video.path();c.close();b.close();print('video',vid,'errors',errors);(out/'result.json').write_text(json.dumps(dict(steps=steps,video=str(vid),errors=errors),indent=2))

