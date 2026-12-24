from pathlib import Path
from playwright.sync_api import sync_playwright
import sys
out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
 b=p.chromium.launch(channel='chrome',headless=True,args=['--mute-audio','--disable-background-timer-throttling','--enable-unsafe-swiftshader']);page=b.new_page(viewport={'width':400,'height':240});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.goto('http://127.0.0.1:8737/mall-source-inspection/index.html',wait_until='networkidle');page.wait_for_function('window.roomReady === true',timeout=30000)
 for i in range(8):
  page.evaluate(f'window.renderRoom({i})');page.screenshot(path=str(out/f'view-{i}.png'))
 assert not errors,errors;b.close();print('PASS',out)

