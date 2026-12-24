"""Muted technical asset coverage only, not a player-eye test."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import json
root=Path(__file__).resolve().parents[2];runtime=root/'game-runtime'
manifest=json.loads((root/'public/play-preview/packs/manifest.json').read_text(encoding='utf8'))
spawns={14:[15,0,8],22:[5,0,10],24:[5,0,10]}
for name in ('connected_routes','dorm_exterior_routes'):
    for route in json.loads((runtime/f'assets/world/{name}.json').read_text(encoding='utf8'))['routes']:
        spawns.setdefault(route['to'],route['spawn'])
for name in ('school_scenes','town_scenes'):
    for row in json.loads((runtime/f'assets/world/{name}.json').read_text(encoding='utf8'))['scenes']:
        spawns[row['id']]=row['spawn']
assert set(map(int,manifest['scenes']))<=set(spawns)
args=['--mute-audio','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader']
with sync_playwright() as p:
    try: browser=p.chromium.launch(headless=True,args=args)
    except Exception: browser=p.chromium.launch(channel='msedge',headless=True,args=args)
    page=browser.new_page(viewport={'width':960,'height':540});errors=[];states=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
    page.goto('http://127.0.0.1:8737/',wait_until='domcontentloaded')
    page.wait_for_function('window.previewState?.scene===14',timeout=30000)
    for scene in sorted(map(int,manifest['scenes'])):
        args=[scene,*spawns[scene]]
        page.evaluate("(a)=>Module.ccall('tbo_local_start',null,['string','number','number','number','number','number'],['Apprentice',0,...a])",args)
        page.wait_for_function('(s)=>window.previewState?.scene===s&&window.previewState.loading_scene===-1',arg=scene,timeout=15000)
        page.wait_for_timeout(100)
        states.append(dict(scene=scene,download=page.evaluate('window.previewDownloads'),wasm_heap=page.evaluate("Module.ccall('tbo_heap_bytes','number',[],[])")))
        assert not errors,errors
        print('scene',scene,'loaded',states[-1]['wasm_heap'],flush=True)
    assert max(s['wasm_heap'] for s in states)<384*1024*1024,states[-1]
    actual=page.evaluate('window.previewDownloads')
    assert set(actual['groups'])==set(manifest['groups'])
    assert actual['compressedBytes']==sum(x['compressed_bytes'] for x in manifest['groups'].values())
    page.evaluate("Module.ccall('tbo_local_start',null,['string','number','number','number','number','number'],['Apprentice',0,14,15,0,8])")
    page.wait_for_function('window.previewState?.scene===14&&window.previewState.loading_scene===-1')
    assert page.evaluate('window.previewDownloads')==actual
    (runtime/'tests/recordings/scene-pack-coverage.json').write_text(json.dumps({'states':states,'errors':errors,'total':actual},indent=2),encoding='utf8')
    browser.close()
