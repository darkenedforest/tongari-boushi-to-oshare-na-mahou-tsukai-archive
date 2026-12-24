"""Real browser verification of lazy source-native creator controls.
The top avatar and enrollment flow are not part of this component test.
"""
from pathlib import Path
import functools,http.server,json,threading,base64,io
from playwright.sync_api import sync_playwright
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'game-runtime/tests/recordings/g4-creator-browser';OUT.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass
def main():
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(ROOT/'public/play-preview')));threading.Thread(target=server.serve_forever,daemon=True).start()
    results={}
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel='msedge',headless=True,args=['--mute-audio','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader'])
            for label,viewport,mobile in [('native',{'width':400,'height':550},False),('desktop',{'width':1280,'height':720},False),('mobile',{'width':390,'height':844},True)]:
                ctx=browser.new_context(viewport=viewport,device_scale_factor=1,is_mobile=mobile,has_touch=mobile,record_video_dir=str(OUT),record_video_size=viewport)
                page=ctx.new_page();errors=[];requests=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:requests.append(r.url))
                page.goto(f'http://127.0.0.1:{server.server_port}/?creator');page.locator('#creatorPreview').wait_for(state='visible',timeout=30000);page.wait_for_function('window.previewCreatorAvatar?.frame>2',timeout=10000)
                assert page.evaluate('window.previewCreatorSelection.source.hair')=='hair_02_00'
                assert page.evaluate('window.previewCreatorSelection.source.face')=='faceSetPC000'
                assert page.locator('#creatorControls button').count()==43
                assert page.locator('#interact').is_hidden() and page.locator('#touch').is_hidden() and not page.evaluate('Boolean(window.previewState)')
                page.screenshot(path=str(OUT/f'{label}-default.png'))
                page.locator('#creatorArt').screenshot(path=str(OUT/f'{label}-panel-default.png'))
                page.locator('#creatorTop').screenshot(path=str(OUT/f'{label}-top-default.png'))
                if label=='native':
                    # Exercise each visible source option, wait for an actual WebGL
                    # draw, inspect opaque geometry extent (not just selection state).
                    model_refs=json.loads((ROOT/'game-runtime/assets/creator/ui.json').read_text(encoding='utf8'))['controls']
                    bounds=[]
                    for control in model_refs:
                        group,index=control['group'],control['index']
                        before=page.evaluate('window.previewCreatorAvatar.frame')
                        page.locator(f'button[data-group="{group}"][data-index="{index}"]').click()
                        page.wait_for_function('(v)=>window.previewCreatorAvatar.frame>v[0] && window.previewCreatorAvatar.source[v[1]]===v[2]',arg=[before,group,control['source']])
                        data=page.evaluate('document.getElementById("creatorAvatar").toDataURL()').split(',',1)[1]
                        im=Image.open(io.BytesIO(base64.b64decode(data))).convert('RGBA');alpha=np.array(im)[:,:,3];yy,xx=np.nonzero(alpha>127)
                        assert 5000<len(xx)<15000 and xx.min()>130 and xx.max()<270 and yy.min()>=33 and yy.max()<214,(group,index,len(xx),[xx.min(),xx.max(),yy.min(),yy.max()])
                        bounds.append({'group':group,'index':index,'source':control['source'],'opaque_pixels':len(xx),'box':[int(xx.min()),int(yy.min()),int(xx.max()),int(yy.max())]})
                        im.save(OUT/f'avatar-{group}-{index:02d}.png')
                    (OUT/'all-option-geometry.json').write_text(json.dumps(bounds,indent=2),encoding='utf8')
                tests=[('hair',9,'hair_18_00'),('face',11,'faceSetPC210'),('haircolor',7,'ch00_hair_07'),('skin',3,'ch00_skin_03'),('song',2,'song_option_2')]
                for group,index,source in tests:
                    target=page.locator(f'button[data-group="{group}"][data-index="{index}"]')
                    target.tap() if mobile else target.click()
                    assert target.get_attribute('aria-pressed')=='true'
                    assert page.evaluate('(group)=>window.previewCreatorSelection.source[group]',group)==source
                    assert page.locator(f'button[data-group="{group}"][aria-pressed="true"]').count()==1
                if not mobile:
                    b=page.locator('button[data-group="hair"][data-index="0"]');b.focus();b.press('ArrowRight');assert page.locator(':focus').get_attribute('data-index')=='2';page.keyboard.press('Space');assert page.evaluate('window.previewCreatorSelection.source.hair')=='hair_06_00'
                page.wait_for_function('window.previewCreatorAvatar?.source.haircolor==="ch00_hair_07" && window.previewCreatorAvatar?.source.face==="faceSetPC210"');page.screenshot(path=str(OUT/f'{label}-selected.png'))
                page.locator('#creatorTop').screenshot(path=str(OUT/f'{label}-top-selected.png'))
                rotate=page.get_by_role('button',name='Rotate character right');rotate.tap() if mobile else rotate.click()
                page.wait_for_function('window.previewCreatorAvatar?.yaw>0.4');page.locator('#creatorTop').screenshot(path=str(OUT/f'{label}-top-rotated.png'))
                page.locator('#creatorArt').screenshot(path=str(OUT/f'{label}-panel-selected.png'))
                confirm=page.get_by_role('button',name='Confirm character choices');confirm.tap() if mobile else confirm.click()
                assert page.evaluate('JSON.stringify(window.previewCreatorSelection)===JSON.stringify(window.previewCreatorConfirmed)')
                assert not page.evaluate('Boolean(window.previewState)') and not errors,errors
                assert page.evaluate('window.previewCreatorAvatar.source.haircolor')=='ch00_hair_07'
                groups=page.evaluate('window.previewDownloads.groups');assert sorted(groups)==['boot','creator-appearance','creator-ui']
                assert all(r.startswith(f'http://127.0.0.1:{server.server_port}/') for r in requests)
                # Actual canvas/component must fit the physical browser viewport.
                top=page.locator('#creatorTop').bounding_box();assert top['x']>=0 and top['y']>=0 and top['x']+top['width']<=viewport['width']+.01 and top['y']+top['height']<=viewport['height']+.01
                box=page.locator('#creatorControls').bounding_box();assert box['x']>=0 and box['y']>=0 and box['x']+box['width']<=viewport['width']+.01 and box['y']+box['height']<=viewport['height']+.01
                results[label]={'choice':page.evaluate('window.previewCreatorConfirmed'),'groups':groups,'box':box,'requests':len(requests),'errors':errors}
                video=page.video;ctx.close();results[label]['video']=str(video.path());print(label,results[label],flush=True)
            browser.close()
    finally:server.shutdown();server.server_close()
    (OUT/'result.json').write_text(json.dumps(results,indent=2),encoding='utf8')
if __name__=='__main__':main()
