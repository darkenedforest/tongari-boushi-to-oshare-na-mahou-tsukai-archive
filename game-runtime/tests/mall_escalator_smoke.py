"""Actual Chrome keyboard navigation from entrance to source escalator and upper floor."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import json,time,math
root=Path(__file__).resolve().parents[2];out=root/'game-runtime/tests/recordings/mall-escalator';out.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
 b=p.chromium.launch(channel='chrome',headless=True,args=['--mute-audio','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader']);c=b.new_context(viewport={'width':1280,'height':720},record_video_dir=str(out),record_video_size={'width':1280,'height':720});page=c.new_page();errors=[];steps=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
 page.goto('http://127.0.0.1:8737/?mall',wait_until='domcontentloaded');page.wait_for_function('window.previewState?.scene===1001 && window.previewState?.loading_scene<0',timeout=120000);page.wait_for_timeout(500);page.locator('#canvas').focus();t0=time.monotonic();page.evaluate('window.mallSamples=[];setInterval(()=>{const s=window.previewState;if(s?.scene===1001)window.mallSamples.push(structuredClone(s))},50)')
 def pos():return page.evaluate('window.previewState.checkpoint')
 def mark(label):
  steps.append(dict(label=label,time=round(time.monotonic()-t0,2),state=pos()));print(steps[-1],flush=True);page.screenshot(path=str(out/(label+'.png')))
 def walk(k,ms):
  page.keyboard.down(k);page.wait_for_timeout(ms);page.keyboard.up(k);page.wait_for_timeout(300)
 def go(axis,target,tol=.16):
  # Normal movement only; feedback adjusts keyboard duration, never actor state.
  for n in range(14):
   current=pos()[axis];delta=target-current
   if abs(delta)<tol:return
   walk(('d' if delta>0 else 'a') if axis==1 else ('s' if delta>0 else 'w'),min(4000,max(85,int(abs(delta)*250))))
  raise AssertionError((axis,target,pos()))
 try:
  mark('01-entry');go(1,-8.8);go(3,-6.8);go(3,-38.0);mark('02-main-crosswalk');go(1,-4.0);go(3,-42.5);mark('03-escalator-foot');walk('w',1800);mark('04-mid-escalator');walk('w',2200);mark('05-upper-landing');assert pos()[2]>5.45,pos();go(3,-57.0);go(1,-8.9);mark('06-upper-west');go(3,-33.0);mark('07-upper-corridor');go(3,-57.0);go(1,-4.0);go(3,-54.5);walk('s',3400);mark('08-descended');assert abs(pos()[2])<.1,pos();assert not errors
 finally:
  samples=page.evaluate('window.mallSamples');vid=page.video.path();c.close();b.close();print('video',vid,'errors',errors,'samples',len(samples));(out/'result.json').write_text(json.dumps(dict(steps=steps,video=str(vid),errors=errors,samples=samples),indent=2))
 routes={r['id']:r for r in json.loads((root/'game-runtime/research/resident-routes.json').read_text(encoding='utf8'))['actors'] if r['scene']==1001};gaits={k:set() for k in routes};locations={k:set() for k in routes};min_clearance=100
 for sample in samples:
  assert set(r['id'] for r in sample['residents'])==set(routes)
  _,px,py,pz=sample['checkpoint']
  for r in sample['residents']:
   a=routes[r['id']];assert r['name']==a['name'] and abs(r['y']-a['position'][1])<.02;gaits[r['id']].add(r['gait']);locations[r['id']].add((r['x'],r['z']))
   if abs(py-r['y'])<.5:min_clearance=min(min_clearance,math.hypot(px-r['x'],pz-r['z']))
   def distance(start,end):
    dx=end[0]-start[0];dz=end[1]-start[1];f=max(0,min(1,((r['x']-start[0])*dx+(r['z']-start[1])*dz)/(dx*dx+dz*dz)));return math.hypot(r['x']-start[0]-dx*f,r['z']-start[1]-dz*f)
   assert min(distance(p,q) for p,q in zip(a['route'],a['route'][1:]+a['route'][:1]))<.04
 assert len(samples)>200 and all(len(p)>20 for p in locations.values()) and all(v=={0,1} for v in gaits.values()) and min_clearance>=.87,(gaits,min_clearance)
 print('All six original residents exercised their routes and paused; minimum same-floor player clearance',min_clearance,flush=True)
