"""Muted player-eye exploration from the actual preview start, without teleporting."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import json,time,sys,math
root=Path(__file__).resolve().parents[2];out=root/'game-runtime/tests/recordings';out.mkdir(exist_ok=True)
args=['--mute-audio','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader']
with sync_playwright() as p:
    browser=p.chromium.launch(channel="chrome",headless=True,args=args)
    ctx=browser.new_context(viewport={'width':1280,'height':720},record_video_dir=str(out),record_video_size={'width':1280,'height':720})
    page=ctx.new_page();errors=[];steps=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto('http://127.0.0.1:8737/',wait_until='domcontentloaded');page.wait_for_function('window.previewState?.scene===14',timeout=120000)
    start=time.monotonic()
    # Read-only observations at the normal world tick. No controls or state are injected.
    page.evaluate("window.routeSamples=[]; window.routeSampler=setInterval(()=>{const s=window.previewState;if(s?.scene===1000&&!s.traveling)window.routeSamples.push(structuredClone(s));},50)")
    def mark(action):
        data=dict(time_after_ready=round(time.monotonic()-start,2),action=action,state=page.evaluate('window.previewState'));steps.append(data);print(data,flush=True)
    def walk(k,ms):
        page.locator('#canvas').focus();page.keyboard.down(k);page.wait_for_timeout(ms);page.keyboard.up(k);page.wait_for_timeout(250);mark(f'{k} {ms}ms')
    page.locator('#canvas').focus();page.keyboard.down('s');page.wait_for_function('window.previewState?.scene===1000',timeout=12000);page.keyboard.up('s');page.wait_for_function('!window.previewState.traveling',timeout=15000);mark('outside')
    # Ordinary attempts: away from the dorm, across the near path, back along the facade,
    # down the open field and toward a lane. Leave collisions intact.
    stairs='--stairs' in sys.argv
    inputs=[('s',6000),('s',1500),('a',1800)] if stairs else [('s',1850),('a',2800),('w',1200),('a',2300),('s',1500),('d',1300),('s',2100),('a',2400),('w',1800)]
    for k,ms in inputs: walk(k,ms)
    if stairs:
        # Return to the visible stair center using normal keys; avoid treating
        # a time-dependent resident detour as if it had zero displacement.
        for _ in range(12):
            x=page.evaluate('window.previewState.checkpoint[1]')
            if 76.0<=x<=77.0: break
            walk('d' if x<76.5 else 'a',min(450,max(90,int(abs(x-76.5)*240))))
        walk('w',5500)
    page.wait_for_timeout(600);page.screenshot(path=str(out/'field-exploration-end.png'))
    samples=page.evaluate('clearInterval(window.routeSampler);window.routeSamples')
    routes={a['id']:a for a in json.loads((root/'game-runtime/research/resident-routes.json').read_text(encoding='utf8'))['actors'] if a['scene']==1000}
    gait={k:set() for k in routes};locations={k:set() for k in routes};min_clearance=100.
    for s in samples:
        residents=s['residents'];assert {r['id'] for r in residents}==set(routes)
        for r in residents:
            rule=routes[r['id']];assert r['name']==rule['name'] and abs(r['y']-rule['position'][1])<.01
            points=rule['route'];distances=[]
            for a,b in zip(points,points[1:]+points[:1]):
                dx,dz=b[0]-a[0],b[1]-a[1];t=max(0,min(1,((r['x']-a[0])*dx+(r['z']-a[1])*dz)/(dx*dx+dz*dz)))
                distances.append(math.hypot(r['x']-a[0]-t*dx,r['z']-a[1]-t*dz))
            assert min(distances)<.02,(r,distances)
            gait[r['id']].add(r['gait']);locations[r['id']].add((round(r['x'],2),round(r['z'],2)))
            _,x,y,z=s['checkpoint']
            if abs(y-r['y'])<.5:min_clearance=min(min_clearance,math.hypot(x-r['x'],z-r['z']))
    assert len(samples)>100 and all(len(v)>3 for v in locations.values())
    assert all(max(p[0] for p in v)-min(p[0] for p in v)>1 and max(p[1] for p in v)-min(p[1] for p in v)>1 for v in locations.values()),locations
    assert all(v=={0,1} for v in gait.values())
    assert min_clearance>=.87, min_clearance
    if stairs:
        assert any(abs(s['state']['checkpoint'][2])<.05 for s in steps)
        assert steps[-1]['state']['checkpoint'][2]>2.95,steps[-1]
    vid=page.video.path();ctx.close();browser.close();print('Recorded',vid,'errors',errors,'samples',len(samples),'minimum clearance',min_clearance,flush=True)
    (out/('field-stairs-latest.json' if stairs else 'field-exploration-latest.json')).write_text(json.dumps(dict(video=str(vid),steps=steps,errors=errors,route_sample_count=len(samples),min_clearance=min_clearance,distinct_resident_positions={k:len(v) for k,v in locations.items()}),indent=2),encoding='utf8')
    assert not errors
