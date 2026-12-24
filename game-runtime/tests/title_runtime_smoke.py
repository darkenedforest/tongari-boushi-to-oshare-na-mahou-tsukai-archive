"""Actual title-to-Sol local browser journey; no enrollment or public release."""
from pathlib import Path
import functools,http.server,threading,json
from playwright.sync_api import sync_playwright
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'game-runtime/tests/recordings/g4-title-runtime';OUT.mkdir(parents=True,exist_ok=True)
class Quiet(http.server.SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
def main():
 srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(ROOT/'public/play-preview')));threading.Thread(target=srv.serve_forever,daemon=True).start();results={}
 try:
  with sync_playwright() as pw:
   b=pw.chromium.launch(channel='msedge',headless=True,args=['--mute-audio','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader'])
   for name,viewport,mobile in [('native',{'width':400,'height':500},False),('desktop',{'width':1280,'height':720},False),('mobile',{'width':390,'height':844},True)]:
    ctx=b.new_context(viewport=viewport,device_scale_factor=1,is_mobile=mobile,has_touch=mobile);page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
    page.goto(f'http://127.0.0.1:{srv.server_port}/?title&mute');page.wait_for_function('window.previewTitle?.ready===true',timeout=45000);page.locator('#titleStart').wait_for(state='visible');assert page.locator('#interact').is_hidden() and not page.evaluate('Boolean(window.previewState)')
    assert page.locator('#titleLabel').get_attribute('width')=='256' and page.locator('#titleLabel').get_attribute('height')=='64'
    if page.evaluate('window.previewTitle.audioSource!==null'):
     page.wait_for_function('window.previewTitle.audioElement.readyState>=2',timeout=15000);assert page.evaluate('window.previewTitle.audioElement.muted');assert page.evaluate('window.previewTitle.audioElement.duration')>50
     page.locator('#titleTop').tap() if mobile else page.locator('#titleTop').click()
     page.wait_for_function('window.previewTitle.audioElement.currentTime>0.05 && !window.previewTitle.audioElement.paused',timeout=15000)
    before=page.evaluate('window.previewDownloads.groups');assert set(before)=={'boot','title','singing-resident'},before
    top=page.locator('#titleTop').bounding_box();button=page.locator('#titleStart').bounding_box();assert button['x']>=top['x'] and button['x']+button['width']<=top['x']+top['width'] and button['y']>=top['y'] and button['y']+button['height']<=top['y']+top['height']+.5
    page.screenshot(path=str(OUT/f'{name}-title.png'));page.locator('#titleTop').screenshot(path=str(OUT/f'{name}-top.png'));page.locator('#titleScene').screenshot(path=str(OUT/f'{name}-scene.png'))
    if name=='native':
     raw=np.asarray(Image.open(OUT/'native-scene.png').convert('RGB'));native=np.asarray(Image.open(ROOT/'game-runtime/tests/recordings/g4-enrollment-ui/title-camera/native-cycle/native-001.png').convert('RGB'))[:240];assert raw.shape==native.shape
     diff=np.abs(raw.astype(float)-native.astype(float));assert float(diff[217:223,0:80].mean())<15,float(diff[217:223,0:80].mean());results['floor_rgb_mae']=float(diff[217:223,0:80].mean())
    if page.evaluate("window.previewTitle.actorSource==='npc1155'") and name=='native':
     page.wait_for_function('window.previewTitle.nativeFrame>1')
     for frame in (1680,2160,2400,2520,3600):
      actor=page.evaluate('(n)=>{window.previewTitle.setNativeFrame(n);return window.previewTitle.actor}',frame)
      assert actor['source']=='npc1155' and actor['gait'] in ('walk','idle'),actor
      page.locator('#titleTop').screenshot(path=str(OUT/f'native-actor-{frame}.png'))
     page.evaluate('window.previewTitle.setNativeFrame(1)')
     assert page.evaluate('window.previewTitle.actor') is None
    button=page.locator('#titleStart');button.tap() if mobile else button.click()
    page.wait_for_function('Module.ccall("tbo_opening_elapsed","number",[],[])>0.7',timeout=45000)
    assert page.locator('#titlePreview').is_hidden() and not page.evaluate('Boolean(window.previewState)');assert page.evaluate('window.previewTitle.ready') is False
    page.screenshot(path=str(OUT/f'{name}-sol.png'));after=page.evaluate('window.previewDownloads.groups');assert set(after)=={'boot','title','opening','singing-resident'},after
    if page.evaluate('window.previewTitle.audioSource!==null'):assert page.evaluate('window.previewTitle.audioElement.paused')
    assert not errors,errors
    results[name]={'before':before,'after':after,'errors':errors};ctx.close()
   b.close()
 finally:srv.shutdown()
 (OUT/'result.json').write_text(json.dumps(results,indent=2),encoding='utf8');print(json.dumps(results,indent=2))
if __name__=='__main__':main()
