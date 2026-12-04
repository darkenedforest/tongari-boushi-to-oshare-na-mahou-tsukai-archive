"""Rasterize verified native poses on loopback using the archive's Three.js installation."""
import base64
import hashlib
import mimetypes
import os
import shutil
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from threading import Thread
from urllib.parse import unquote, urlsplit

from PIL import Image

SITE = Path(__file__).resolve().parents[1]
HTML = b"""<!doctype html><script type="importmap">{"imports":{"three":"/three/build/three.module.js"}}</script>
<script type="module" src="/render.mjs"></script>"""


class ModelFiles(BaseHTTPRequestHandler):
    def do_GET(self):
        path = unquote(urlsplit(self.path).path)
        if path == '/':
            mime, data = 'text/html', HTML
        elif path == '/render.mjs':
            mime, data = 'application/javascript', Path(__file__).with_name('original_model_thumbnail.mjs').read_bytes()
        else:
            if path.startswith('/three/'):
                root, relative = SITE/'node_modules/three', path[7:]
            elif path.startswith('/models/'):
                root, relative = SITE/'public/3d', path[8:]
            else:
                self.send_error(404)
                return
            target = (root/relative).resolve()
            if not target.is_relative_to(root.resolve()) or not target.is_file():
                self.send_error(404)
                return
            mime = 'application/javascript' if target.suffix == '.js' else mimetypes.guess_type(target)[0] or 'application/octet-stream'
            data = target.read_bytes()
        self.send_response(200)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def render_previews(records, output_dir=None):
    output_dir = Path(output_dir) if output_dir else SITE/'public/images/3d'
    pending = []
    for ident, row in records.items():
        target = output_dir/row['category']/(ident+'.png')
        if row['status'] == 'transparent_material':
            continue
        if not target.exists() or hashlib.sha256(target.read_bytes()).hexdigest() != row['thumbnailSha256']:
            pending.append((ident,row,target))
    if not pending:
        return
    from playwright.sync_api import sync_playwright
    server = ThreadingHTTPServer(('127.0.0.1',0),ModelFiles)
    thread = Thread(target=server.serve_forever,daemon=True)
    thread.start()
    chrome = os.environ.get('CHROME_EXE') or shutil.which('chromium') or shutil.which('google-chrome')
    local_chrome = Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Google/Chrome/Application/chrome.exe'
    if not chrome and local_chrome.is_file():
        chrome = str(local_chrome)
    try:
        with sync_playwright() as browser_api:
            with browser_api.chromium.launch(executable_path=chrome,headless=True,args=['--enable-unsafe-swiftshader']) as browser:
                page = browser.new_page()
                page.goto(f'http://127.0.0.1:{server.server_port}/')
                page.wait_for_function("typeof window.renderOriginal === 'function'")
                for ident,row,target in pending:
                    args = ['/models/'+row['category']+'/'+ident+'.glb', row]
                    encoded = page.evaluate('args => window.renderOriginal(...args)',args)
                    data = base64.b64decode(encoded)
                    with Image.open(BytesIO(data)) as image:
                        if image.size != (192,192) or not image.convert('RGBA').getbbox():
                            raise ValueError(f'Native frame rendered empty: {ident}')
                    target.parent.mkdir(exist_ok=True,parents=True)
                    target.write_bytes(data)
    finally:
        server.shutdown()
        server.server_close()
