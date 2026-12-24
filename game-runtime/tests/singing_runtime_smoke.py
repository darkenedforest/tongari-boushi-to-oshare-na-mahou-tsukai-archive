"""Browser visual/control witness for native G4 singing source preview (muted)."""
from pathlib import Path
import functools,http.server,threading,json,struct
from playwright.sync_api import sync_playwright
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'game-runtime/tests/recordings/g4-singing-runtime';OUT.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
def main():
 server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(ROOT/'public/play-preview')));threading.Thread(target=server.serve_forever,daemon=True).start();results={}
 try:
  with sync_playwright() as pw:
   b=pw.chromium.launch(channel='msedge',headless=True,args=['--mute-audio','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader'])
   for n,size,touch in [('native',{'width':400,'height':480},False),('desktop',{'width':1280,'height':720},False),('mobile',{'width':390,'height':844},True)]:
    ctxt=b.new_context(viewport=size,device_scale_factor=1,is_mobile=touch,has_touch=touch);p=ctxt.new_page();errs=[];p.on('pageerror',lambda e:errs.append(str(e)));p.on('console',lambda m:errs.append(m.text) if m.type=='error' else None);p.goto(f'http://127.0.0.1:{server.server_port}/?singing&mute');p.wait_for_function('window.previewSinging?.ready && window.previewState?.scene===8 && window.previewState?.loading_scene<0',timeout=45000);lower=p.locator('#singingArt');upper=p.locator('#canvas');lower.wait_for(state='visible');rect=lower.bounding_box();up=upper.bounding_box();
    if size['width']<=size['height']:
     assert abs(rect['width']-up['width'])<.5 and abs(rect['x']-up['x'])<.5 and abs(rect['y']-up['y']-up['height'])<.5 and rect['y']+rect['height']<=size['height']+.5,(rect,up,size)
    else:
     assert rect['x']>=up['x']-.5 and rect['y']>=up['y']-.5 and rect['x']+rect['width']<=up['x']+up['width']+.5 and rect['y']+rect['height']<=up['y']+up['height']+.5,(rect,up,size)
    if p.evaluate('window.previewSinging.audioElement!==null'):
     p.wait_for_function('window.previewSinging.audioElement.readyState>=2',timeout=15000);assert p.evaluate('window.previewSinging.audioElement.muted');assert 91<p.evaluate('window.previewSinging.audioElement.duration')<93
     lower.tap(position={"x":10,"y":10}) if touch else lower.click(position={"x":10,"y":10});p.wait_for_function('window.previewSinging.audioElement.currentTime>0.08 && !window.previewSinging.audioElement.paused',timeout=15000)
    p.evaluate('window.previewSinging.setTickForTest(0)');lower.screenshot(path=str(OUT/f'{n}-initial-lower.png'));p.evaluate('window.previewSinging.setTickForTest(2100)');assert p.evaluate('window.previewSinging.visible')>0
    if touch:lower.tap(position={'x':rect['width']/2,'y':rect['height']*.7})
    else:
     p.mouse.move(rect['x']+rect['width']/2,rect['y']+rect['height']*.1);p.mouse.down();p.mouse.move(rect['x']+rect['width']/2,rect['y']+rect['height']*.7);p.wait_for_function('window.previewSinging.lane===3 && window.previewSinging.pressed');p.mouse.up()
    p.wait_for_function('window.previewSinging.lane===3 && !window.previewSinging.pressed');p.screenshot(path=str(OUT/f'{n}-singing.png'));lower.screenshot(path=str(OUT/f'{n}-active-lower.png'));assert not errs,errs
    if n=='native':
     a=np.asarray(Image.open(OUT/'native-initial-lower.png').convert('RGB').resize((320,240),Image.Resampling.NEAREST));expected=np.asarray(Image.open(ROOT/'game-runtime/tests/recordings/g4-skill-ui/singing-source-static-pane.png').convert('RGB'));assert a.shape==expected.shape;results['static_rgb_mae']=float(np.abs(a.astype(float)-expected.astype(float)).mean());assert results['static_rgb_mae']<1,results
    if n=='native':
     # Read the original local event bytes, not a hard-coded chart or a mock.
     first=struct.unpack_from('<IHH',(ROOT/'game-runtime/assets/singing/sound01.dat').read_bytes());intro=1464
     p.evaluate('(t)=>window.previewSinging.setTickForTest(t)',intro-1)
     p.mouse.move(rect['x']+rect['width']/2,rect['y']+rect['height']*(first[0]+.5)/5);p.mouse.down();p.wait_for_function('window.previewSinging.pressed');p.evaluate('(t)=>window.previewSinging.advanceTicksForTest(t)',intro+first[1]);p.mouse.up();assert p.evaluate('window.previewSinging.hitCount')>=1
     lower.screenshot(path=str(OUT/'native-held-hit.png'))
    if touch:
     # Rotating the phone adapts the same live scene, never resets the song.
     p.set_viewport_size({'width':844,'height':390});p.wait_for_function('document.querySelector("#canvas").width===640');rot=lower.bounding_box();rotup=upper.bounding_box();assert rot['x']>=rotup['x']-.5 and rot['y']>=rotup['y']-.5 and rot['x']+rot['width']<=rotup['x']+rotup['width']+.5 and rot['y']+rot['height']<=rotup['y']+rotup['height']+.5
     assert p.evaluate('window.previewSinging.sourceTick')==2100;p.screenshot(path=str(OUT/'mobile-landscape-singing.png'))
    results[n]={'groups':p.evaluate('window.previewDownloads.groups'),'nativeEvents':p.evaluate('window.previewSinging.nativeEvents'),'errors':errs};ctxt.close()
   b.close()
 finally:server.shutdown()
 (OUT/'result.json').write_text(json.dumps(results,indent=2),encoding='utf8');print(json.dumps(results,indent=2))
if __name__=='__main__':main()
