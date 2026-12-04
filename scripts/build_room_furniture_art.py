"""Render furniture plan art from the archive's verified original retail room model exports.

The four images are projections of the mesh with the game's quarter-turn about Y.
An atlas region describes the drawn pixels only. The editor positions its viewport
on the complete occupied footprint, so a two-cell bed is one continuous object.
"""
import argparse
import base64
from contextlib import contextmanager
import hashlib
from io import BytesIO
import json
from pathlib import Path
import os
import shutil
import sys
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.parse import urlsplit

from PIL import Image
from render_original_model_previews import ModelFiles

SITE = Path(__file__).resolve().parents[1]
FIRST = 3030
COUNT = 908
PER_PAGE = 1
CELL = 64
EDGE = 160
PAGES = (COUNT + PER_PAGE - 1) // PER_PAGE
MANIFEST = SITE/'public/data/save_room_art.json'
OUTPUT = SITE/'public/images/room-art'
PAD = 2
MAX_WIDTH = 768


class RoomFiles(ModelFiles):
    def do_GET(self):
        if urlsplit(self.path).path != '/render.mjs':
            return super().do_GET()
        source = Path(__file__).with_name('room_furniture_camera.mjs').read_bytes()
        self.send_response(200)
        self.send_header('Content-Type','application/javascript')
        self.send_header('Content-Length',str(len(source)))
        self.end_headers()
        self.wfile.write(source)


@contextmanager
def studio():
    from playwright.sync_api import sync_playwright
    server = ThreadingHTTPServer(('127.0.0.1',0),RoomFiles)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    chrome = os.environ.get('CHROME_EXE') or shutil.which('chromium') or shutil.which('google-chrome')
    local = Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Google/Chrome/Application/chrome.exe'
    if not chrome and local.is_file():
        chrome = str(local)
    try:
        with sync_playwright() as pw:
            with pw.chromium.launch(executable_path=chrome,headless=True,args=['--enable-unsafe-swiftshader']) as browser:
                page = browser.new_page()
                page.goto(f'http://127.0.0.1:{server.server_port}/')
                page.wait_for_function("typeof window.drawFurniture === 'function'")
                yield page
    finally:
        server.shutdown()
        server.server_close()
        worker.join()


def measure_frames(page, model, shape):
    encoded = page.evaluate('(url) => window.drawFurniture(url,0)', '/models/'+model+'.glb')
    with Image.open(BytesIO(base64.b64decode(encoded))) as source:
        if source.size != (4*EDGE,EDGE):
            raise ValueError(f'Unexpected render dimensions for {model}')
        frames = []
        for direction in range(4):
            image = source.crop((EDGE*direction,0,EDGE*(direction+1),EDGE)).convert('RGBA')
            bounds = image.getchannel('A').getbbox()
            if not bounds:
                raise ValueError(f'Invisible room model {model} (direction {direction})')
            image = image.crop(bounds)
            across = 2 if shape == 3 or (shape == 2 and direction%2 == 0) else 1
            down = 2 if shape == 3 or (shape == 2 and direction%2 != 0) else 1
            image.thumbnail((CELL*across,CELL*down),Image.Resampling.LANCZOS)
            frames.append(image.crop(image.getchannel('A').getbbox()))
    return frames


def pack_page(page_id, frames):
    entries = sorted(frames.items(), key=lambda pair: -pair[1].height)
    x = y = row_height = width = 0
    layout = {}
    for key, image in entries:
        w,h = image.size
        if x+w+2*PAD > MAX_WIDTH and x:
            x = 0
            y += row_height
            row_height = 0
        layout[key] = (x+PAD,y+PAD,w,h)
        x += w+2*PAD
        width = max(width,x)
        row_height = max(row_height,h+2*PAD)
    atlas = Image.new('RGBA',(width,y+row_height))
    for key,image in entries:
        ox,oy,w,h = layout[key]
        atlas.paste(image,(ox,oy))
    output = BytesIO()
    atlas.save(output,'WEBP',lossless=True,method=4)
    payload = output.getvalue()
    with Image.open(BytesIO(payload)) as decoded:
        decoded = decoded.convert('RGBA')
        for key,image in entries:
            ox,oy,w,h = layout[key]
            original = image.convert('RGBa').tobytes()
            stored = decoded.crop((ox,oy,ox+w,oy+h)).convert('RGBa').tobytes()
            if original != stored:raise ValueError(f'Packed sprite differs at {key}')
    relative = f'images/room-art/furniture-{FIRST+page_id}.webp'
    (SITE/'public'/relative).write_bytes(payload)
    info = {'width':atlas.width, 'height':atlas.height, 'file':relative,
            'revision':hashlib.sha256(payload).hexdigest()[:16]}
    return info,layout


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--item',type=int,action='append',help='Rebuild an atlas for a stored furniture ID. Default: all 908 items.')
    args=parser.parse_args()
    requested = list(range(PAGES)) if args.item is None else sorted({i-FIRST for i in args.item})
    if any(i < 0 or i >= PAGES for i in requested):parser.error(f'Furniture ID must be in {FIRST}..{FIRST+COUNT-1}')
    data = json.loads((SITE/'public/data/save_visuals.json').read_text(encoding='utf8'))
    encoding = json.loads((SITE/'public/data/inventory_encoding.json').read_text(encoding='utf8'))['mapping_iid_to_stored']
    by_id = {encoding[iid]: model for iid,model in data['furniture'].items()}
    assert sorted(by_id) == list(range(FIRST,FIRST+COUNT))
    rules = json.loads((SITE/'src/data/room_placement_rules.json').read_text(encoding='utf8'))
    row = next(r for r in rules['categories'] if r['first'] == FIRST)
    assert len(row['rules']) == COUNT
    plan = {'firstId':FIRST,'pages':[None]*PAGES,'sprites':[[] for _ in range(COUNT)]}
    if args.item is not None and MANIFEST.exists():
        existing=json.loads(MANIFEST.read_text(encoding='utf8'))
        if len(existing['pages'])==PAGES and len(existing['sprites'])==COUNT:plan=existing
    OUTPUT.mkdir(parents=True,exist_ok=True)
    with studio() as page:
        for page_id in requested:
            start = FIRST+page_id*PER_PAGE
            ids = range(start,min(FIRST+COUNT,start+PER_PAGE))
            frames={}
            for stored in ids:
                shape=int(row['rules'][stored-FIRST],16)>>2
                for direction,image in enumerate(measure_frames(page,by_id[stored],shape)):
                    frames[(stored,direction)]=image
            info,layout=pack_page(page_id,frames)
            plan['pages'][page_id]=info
            for stored in ids:
                plan['sprites'][stored-FIRST]=[[page_id,*layout[(stored,d)]]for d in range(4)]
            if page_id % 50 == 0 or page_id == PAGES-1 or args.item:
                print(f'Furniture {start}: four verified native views',flush=True)
    if args.item is None:
        assert all(plan['pages']) and all(len(group)==4 for group in plan['sprites'])
    MANIFEST.write_text(json.dumps(plan,separators=(',',':'))+'\n',encoding='utf8')


if __name__=='__main__':
    main()
