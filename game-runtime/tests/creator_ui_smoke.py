"""Real browser verification of lazy source-native creator controls.
The top avatar and enrollment flow are not part of this component test.
"""
from pathlib import Path
import functools,http.server,json,threading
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
            for label,viewport,mobile in [('native',{'width':320,'height':320},False),('desktop',{'width':1280,'height':720},False),('mobile',{'width':390,'height':844},True)]:
                ctx=browser.new_context(viewport=viewport,device_scale_factor=1,is_mobile=mobile,has_touch=mobile,record_video_dir=str(OUT),record_video_size=viewport)
                page=ctx.new_page();errors=[];requests=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:requests.append(r.url))
                page.goto(f'http://127.0.0.1:{server.server_port}/?creator');page.locator('#creatorPreview').wait_for(state='visible',timeout=30000)
                assert page.evaluate('window.previewCreatorSelection.source.hair')=='hair_02_00'
                assert page.evaluate('window.previewCreatorSelection.source.face')=='faceSetPC000'
                assert page.locator('#creatorControls button').count()==43
                assert page.locator('#interact').is_hidden() and page.locator('#touch').is_hidden() and not page.evaluate('Boolean(window.previewState)')
                page.screenshot(path=str(OUT/f'{label}-default.png'))
                page.locator('#creatorArt').screenshot(path=str(OUT/f'{label}-panel-default.png'))
                tests=[('hair',9,'hair_18_00'),('face',11,'faceSetPC210'),('haircolor',7,'ch00_hair_07'),('skin',3,'ch00_skin_03'),('song',2,'song_option_2')]
                for group,index,source in tests:
                    target=page.locator(f'button[data-group="{group}"][data-index="{index}"]')
                    target.tap() if mobile else target.click()
                    assert target.get_attribute('aria-pressed')=='true'
                    assert page.evaluate('(group)=>window.previewCreatorSelection.source[group]',group)==source
                    assert page.locator(f'button[data-group="{group}"][aria-pressed="true"]').count()==1
                if not mobile:
                    b=page.locator('button[data-group="hair"][data-index="0"]');b.focus();b.press('ArrowRight');assert page.locator(':focus').get_attribute('data-index')=='2';page.keyboard.press('Space');assert page.evaluate('window.previewCreatorSelection.source.hair')=='hair_06_00'
                page.screenshot(path=str(OUT/f'{label}-selected.png'))
                page.locator('#creatorArt').screenshot(path=str(OUT/f'{label}-panel-selected.png'))
                confirm=page.get_by_role('button',name='Confirm character choices');confirm.tap() if mobile else confirm.click()
                assert page.evaluate('JSON.stringify(window.previewCreatorSelection)===JSON.stringify(window.previewCreatorConfirmed)')
                assert not page.evaluate('Boolean(window.previewState)') and not errors,errors
                groups=page.evaluate('window.previewDownloads.groups');assert sorted(groups)==['boot','creator-ui']
                assert all(r.startswith(f'http://127.0.0.1:{server.server_port}/') for r in requests)
                # Actual canvas/component must fit the physical browser viewport.
                box=page.locator('#creatorControls').bounding_box();assert box['x']>=0 and box['y']>=0 and box['x']+box['width']<=viewport['width']+.01 and box['y']+box['height']<=viewport['height']+.01
                results[label]={'choice':page.evaluate('window.previewCreatorConfirmed'),'groups':groups,'box':box,'requests':len(requests),'errors':errors}
                video=page.video;ctx.close();results[label]['video']=str(video.path());print(label,results[label],flush=True)
            browser.close()
    finally:server.shutdown();server.server_close()
    (OUT/'result.json').write_text(json.dumps(results,indent=2),encoding='utf8')
if __name__=='__main__':main()
