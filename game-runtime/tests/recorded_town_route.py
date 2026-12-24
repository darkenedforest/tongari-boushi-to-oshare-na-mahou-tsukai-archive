"""Normal keyboard-input route test: dorm, magic shop, then school. No teleport.
Waypoints are selected from the existing collision/terrain data and are only for QA.
"""
import json,math,time,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[2];out=root/'game-runtime/tests/recordings';out.mkdir(exist_ok=True)
args=['--mute-audio','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader']
# Terrain/obstacle-derived waypoints. The ordinary player will receive route hints
# through the reviewed script/map, not use this QA-only path or injected positions.
school_only="--school-only" in sys.argv
school_pointer="--school-pointer" in sys.argv
bank_post="--bank-post" in sys.argv
magic_only="--magic-only" in sys.argv or "--magic-mobile" in sys.argv
mobile="--school-mobile" in sys.argv or "--magic-mobile" in sys.argv
DORM_TO_MAGIC=[(76.5,61.5),(73.75,61.25),(68.75,58.25),(67.25,56.25),(66.25,53.75),(45.25,44.75),(44.25,42.25),(44.25,35.25),(47.25,33.75),(49.75,33.75),(65.25,24.25),(68.75,24.25),(74.25,20.75),(75.25,19.25),(74.25,17.25),(68.25,11.25),(66.75,11.25),(62.75,7.75),(61.25,7.75)]
MAGIC_TO_SCHOOL=[(63.25,7.75),(69.25,13.25),(73.25,15.75),(75.25,18.75),(74.75,20.25),(72.75,21.75),(68.25,24.25),(50.25,27.25),(44.5,24.8)]
with sync_playwright() as p:
    browser=p.chromium.launch(channel="chrome",headless=True,args=args)
    w,h=(844,390) if mobile else (1280,720)
    context=browser.new_context(viewport={'width':w,'height':h},is_mobile=mobile,has_touch=mobile,device_scale_factor=1,record_video_dir=str(out),record_video_size={'width':w,'height':h})
    page=context.new_page();errors=[];steps=[];started=time.monotonic()
    cdp=context.new_cdp_session(page) if mobile else None
    def touch_hold(key,ms,until=None):
        label={'w':'Move up','a':'Move left','s':'Move down','d':'Move right'}[key]
        box=page.get_by_role('button',name=label).bounding_box()
        assert box,label
        point={'x':box['x']+box['width']/2,'y':box['y']+box['height']/2}
        cdp.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[point]})
        try:
            if until:page.wait_for_function(until,timeout=15000)
            else:page.wait_for_timeout(ms)
        finally:cdp.send('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]})
    page.on('pageerror',lambda e:errors.append(str(e)))
    def state(): return page.evaluate('window.previewState.checkpoint')
    def mark(label):
        row=dict(t=round(time.monotonic()-started,2),label=label,checkpoint=state())
        steps.append(row);print(row,flush=True)
    def hold(keys,ms):
        if mobile:
            touch_hold(keys[0],ms);page.wait_for_timeout(140);return
        page.locator('#canvas').focus()
        for k in keys:page.keyboard.down(k)
        try:page.wait_for_timeout(ms)
        finally:
            for k in keys:page.keyboard.up(k)
        page.wait_for_timeout(140)
    def move(target):
        previous=None;blocked=0
        for i in range(86 if mobile else 56):
            scene,x,y,z=state();assert scene==1000,(target,state())
            dx,dz=target[0]-x,target[1]-z;dist=math.hypot(dx,dz)
            if dist<=.46:return
            if mobile:
                blocked=blocked+1 if previous is not None and math.hypot(x-previous[0],z-previous[1])<.1 else 0
                previous=(x,z)
                horizontal=abs(dx)>=abs(dz)
                if blocked>=2 and min(abs(dx),abs(dz))>.15:horizontal=not horizontal
                key=('d' if dx>0 else 'a') if horizontal else ('s' if dz>0 else 'w')
                hold([key],max(85,min(420,round((abs(dx) if horizontal else abs(dz))*220))))
                continue
            ratio=abs(dx)/(abs(dz)+1e-8)
            keys=[]
            if ratio>.45:keys.append('d' if dx>0 else 'a')
            if ratio<2.2:keys.append('s' if dz>0 else 'w')
            hold(keys,max(85,min(420,round(dist*220))))
        raise AssertionError(('waypoint did not converge',target,state()))
    def route(points):
        for target in points:
            if mobile:
                # Touch buttons are cardinal-only. Stay near the same collision-tested
                # segment rather than walking one long axis into a neighboring object.
                _,x,_,z=state();n=max(1,math.ceil(math.hypot(target[0]-x,target[1]-z)/1.25))
                for k in range(1,n):move((x+(target[0]-x)*k/n,z+(target[1]-z)*k/n))
            move(target);mark(f'walk to {target}')
    def enter(scene,tag):
        page.screenshot(path=str(out/f'town-route-{tag}-door.png'))
        if mobile:
            page.get_by_role('button',name='Interact (E)').tap()
        elif scene==6 and school_pointer:
            # The original red door is visible at the upper-center of the 1280x720 viewport here.
            page.mouse.click(600,190)
        else:
            page.locator('#canvas').focus();page.keyboard.press('e')
        page.wait_for_function(f'window.previewState?.scene==={scene} && !window.previewState.traveling && window.previewState.loading_scene===-1',timeout=20000)
        page.wait_for_timeout(500);mark(tag+' interior');page.screenshot(path=str(out/f'town-route-{tag}-interior.png'))
    try:
        page.goto('http://127.0.0.1:8737/',wait_until='domcontentloaded')
        page.wait_for_function('window.previewState?.scene===14',timeout=120000)
        if mobile:touch_hold('s',0,'window.previewState?.scene===1000')
        else:
            page.locator('#canvas').focus();page.keyboard.down('s');page.wait_for_function('window.previewState?.scene===1000',timeout=15000);page.keyboard.up('s')
        page.wait_for_function('!window.previewState.traveling',timeout=15000);mark('dorm exterior')
        if bank_post:
            route([(76.5,61.5),(73.75,61.25),(68.75,58.75),(63.75,57.75)])
            enter(61,'post-office')
            hold(['s'],1000);page.wait_for_function('window.previewState?.scene===1000 && !window.previewState.traveling',timeout=15000);mark('post office exit')
            route([(63.75,60.3),(60.0,61.0)])
            page.wait_for_timeout(400);page.screenshot(path=str(out/'town-route-bank-post-pair.png'))
            route([(56.5,59.5),(56.5,58.0)])
            enter(62,'bank')
            hold(['s'],1000);page.wait_for_function('window.previewState?.scene===1000 && !window.previewState.traveling',timeout=15000);mark('bank exit')
            page.screenshot(path=str(out/'town-route-bank-post-return.png'))
        elif school_only:
            route(DORM_TO_MAGIC[:9])
            route([(44.5,30),(44.5,26),(44.5,24.8)])
        else:
            route(DORM_TO_MAGIC)
            enter(51,'magic-shop')
            if mobile:touch_hold('s',0,'window.previewState?.scene===1000')
            else:
                page.locator('#canvas').focus();page.keyboard.down('s')
                try:page.wait_for_function('window.previewState?.scene===1000',timeout=12000)
                finally:page.keyboard.up('s')
            page.wait_for_function('!window.previewState.traveling',timeout=15000);mark('magic shop exit')
            if not magic_only:route(MAGIC_TO_SCHOOL)
            else:
                page.wait_for_timeout(500);page.screenshot(path=str(out/'town-route-magic-return.png'))
                route([(63.25,7.75)])
        if not magic_only and not bank_post:enter(6,'school')
        if school_only:
            if mobile:touch_hold('s',0,'window.previewState?.scene===1000')
            else:
                page.locator('#canvas').focus();page.keyboard.down('s')
                try:page.wait_for_function('window.previewState?.scene===1000',timeout=12000)
                finally:page.keyboard.up('s')
            page.wait_for_function('!window.previewState.traveling',timeout=15000);mark('school exit')
            page.wait_for_timeout(500);page.screenshot(path=str(out/'town-route-school-return.png'))
            route([(44.5,27.5)])
        assert not errors,errors
    finally:
        page.screenshot(path=str(out/'town-route-last.png'))
        vid=page.video.path();context.close();browser.close()
        (out/'town-route-latest.json').write_text(json.dumps(dict(video=str(vid),steps=steps,errors=errors),indent=2),encoding='utf8')
        print('Video',vid,'errors',errors,flush=True)
