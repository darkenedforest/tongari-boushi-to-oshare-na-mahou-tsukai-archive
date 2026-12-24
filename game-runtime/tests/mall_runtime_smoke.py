"""Private muted Chrome mall exercise via ordinary controls, not state injection."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import json,time,math
root=Path(__file__).resolve().parents[2];out=root/'game-runtime/tests/recordings/mall-runtime';out.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
 b=p.chromium.launch(channel='chrome',headless=True,args=['--mute-audio','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader']);c=b.new_context(viewport={'width':1280,'height':720},record_video_dir=str(out),record_video_size={'width':1280,'height':720});page=c.new_page();errors=[];steps=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
 page.goto('http://127.0.0.1:8737/?mall',wait_until='domcontentloaded');page.wait_for_function('window.previewState?.scene===1001 && window.previewState?.loading_scene<0',timeout=120000);page.wait_for_timeout(750);t0=time.monotonic()
 page.evaluate('window.mallSamples=[];setInterval(()=>{const s=window.previewState;if(s?.scene===1001)window.mallSamples.push(s.checkpoint)},50)')
 def mark(label):
  s=page.evaluate('window.previewState');steps.append(dict(label=label,time=round(time.monotonic()-t0,2),state=s['checkpoint']));print(steps[-1],flush=True);page.screenshot(path=str(out/(label+'.png')))
 def walk(k,ms,label):
  page.locator('#canvas').focus();page.keyboard.down(k);page.wait_for_timeout(ms);page.keyboard.up(k);page.wait_for_timeout(400);mark(label)
 mark('01-arrival');walk('w',4000,'02-atrium-guard');walk('a',1600,'03-planter-guard');walk('s',650,'04-around-planter');walk('a',1600,'05-west');walk('w',3500,'06-west-corridor');walk('w',3500,'07-deeper');walk('d',3000,'08-crosswalk');walk('s',2800,'09-rail-guard');
 samples=page.evaluate('window.mallSamples');vid=page.video.path();c.close();b.close();print('video',vid,'errors',errors,'samples',len(samples));(out/'result.json').write_text(json.dumps(dict(steps=steps,video=str(vid),errors=errors,samples=samples),indent=2))
 assert not errors and len(samples)>100 and all(s[0]==1001 and abs(s[2])<.02 for s in samples)
 assert steps[1]['state'][3]>-12,steps[1]
 assert -3.2<steps[2]['state'][1]<-2,steps[2]
 assert steps[6]['state'][3]<-16 and steps[6]['state'][1]<-5,steps[6]
