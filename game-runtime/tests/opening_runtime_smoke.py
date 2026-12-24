"""Ordinary browser playback of the original opening renderer and return to town.

This pre-release route is source-camera/actor only. It cannot satisfy full
enrollment or dialogue acceptance, and it does not modify any persisted player.
"""
from pathlib import Path
import functools,http.server,json,threading,time
from playwright.sync_api import sync_playwright
from PIL import Image
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'game-runtime/tests/recordings/g4-opening-runtime';OUT.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args):pass

def main():
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(ROOT/'public/play-preview')))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    results={}
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel='msedge',headless=True,args=['--mute-audio','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader'])
            for label,viewport,mobile in [('native',{'width':400,'height':240},False),('desktop',{'width':1280,'height':720},False),('mobile',{'width':390,'height':844},True)]:
                ctx=browser.new_context(viewport=viewport,device_scale_factor=1,is_mobile=mobile,has_touch=mobile,record_video_dir=str(OUT),record_video_size=viewport)
                page=ctx.new_page();errors=[];requests=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:requests.append(r.url))
                page.goto(f'http://127.0.0.1:{server.server_port}/?opening');page.wait_for_function('typeof Module?._tbo_opening_elapsed==="function" && Module.ccall("tbo_opening_elapsed","number",[],[])>0',timeout=45000)
                # Input through ordinary browser controls during opening cannot
                # silently create a player or move the town.
                page.keyboard.press('ArrowRight')
                assert not page.evaluate('Boolean(window.previewState)')
                captures=[]
                for t in (0.7,2.5,3.15,3.68,3.9,4.7):
                    page.wait_for_function('(t)=>Module.ccall("tbo_opening_elapsed","number",[],[])>=t',arg=t,timeout=10000)
                    tm=page.evaluate('Module.ccall("tbo_opening_elapsed","number",[],[])')
                    path=OUT/f'{label}-{str(t).replace(".","_")}.png';page.screenshot(path=str(path),animations='disabled')
                    captures.append({'elapsed_before_capture':tm,'path':path.name})
                if label=='native':
                    # Native closure windows are explicitly captured from the
                    # original game; visible blue eyes vanish on both blinks.
                    def blue(t):
                        im=np.asarray(Image.open(OUT/f'native-{str(t).replace(".","_")}.png').convert('RGB'))[30:140,:300].astype(float)
                        return int(((im[:,:,2]>im[:,:,0]*1.4)&(im[:,:,2]>75)&(im[:,:,1]>30)).sum())
                    assert blue(3.15)<20 and blue(3.68)<20 and blue(3.9)>100,(blue(3.15),blue(3.68),blue(3.9))
                page.locator('#openingContinue').wait_for(state='visible',timeout=10000);assert not page.evaluate('Boolean(window.previewState)')
                assert page.locator('#interact').is_hidden()
                before=page.evaluate('window.previewDownloads.groups')
                assert 'opening' in before and before.count('opening')==1
                button=page.locator('#openingContinue');button.tap() if mobile else button.click()
                page.wait_for_function('window.previewState?.scene===14 && window.previewState.loading_scene<0',timeout=15000)
                assert page.locator('#openingContinue').is_hidden();assert not errors,errors
                initial=page.evaluate('window.previewState.checkpoint[1]')
                if mobile:
                    b=page.locator('[aria-label="Move right"]').bounding_box();cdp=ctx.new_cdp_session(page);cdp.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[{'x':b['x']+b['width']/2,'y':b['y']+b['height']/2}]});page.wait_for_timeout(600);cdp.send('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]})
                else:
                    page.keyboard.down('ArrowRight');page.wait_for_timeout(600);page.keyboard.up('ArrowRight')
                page.wait_for_function('(x)=>window.previewState.checkpoint[1]>x+.2',arg=initial,timeout=5000)
                page.screenshot(path=str(OUT/f'{label}-town.png'))
                assert not errors,errors
                results[label]={'captures':captures,'pack_groups':before,'town_checkpoint':page.evaluate('window.previewState.checkpoint'),'request_count':len(requests),'errors':errors}
                video=page.video;ctx.close();results[label]['video']=str(video.path());print(label,results[label],flush=True)
            browser.close()
    finally:server.shutdown();server.server_close()
    (OUT/'result.json').write_text(json.dumps(results,indent=2),encoding='utf8')
if __name__=='__main__':main()
