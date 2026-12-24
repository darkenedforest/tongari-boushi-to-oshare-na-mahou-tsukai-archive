"""Local-only WebGL verification of original G4 opening-room assets.

Uses the actual runtime shader source and its vertex layout, depth, sampler and
blend conventions. No new scene/dialogue is shipped; output is ignored.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse, functools, gzip, hashlib, http.server, json, re, subprocess, sys, threading
import numpy as np
from PIL import Image
from render_g4_startroom_inspection import source_room

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);a=p.parse_args()
    online=a.online.resolve();runtime=Path(__file__).resolve().parents[1];out=runtime/'tests/recordings/g4-enrollment-ui/room-camera/webgl';out.mkdir(parents=True,exist_ok=True)
    if not (out.parent/'static-render-verification.json').exists():
        subprocess.run([sys.executable,str(Path(__file__).with_name('render_g4_startroom_inspection.py')),str(online)],check=True)
    sys.path[:0]=[str(online/'Engineering/Research'),str(online/'Engineering/Convert')]
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
    from cgfx_bind_geometry import geometry
    sha=lambda b:hashlib.sha256(b).hexdigest()
    raw,entries=tbaf_members(G4/'model/CharaMake/chara_make_model.tarc')
    assert sha(raw)=='9b7b8f23ee15a131d878f67fefeced41d0d5bc2993e0188dbb6566b86dd1db10'
    room=member(raw,entries['startroom.bcres']);room=decompress_lz11(room) if room[0]==0x11 else room
    assert sha(room)=='db8af892cff1f839458dfc11534d002f77ffc36949b2064c74b13fc36df40e00'
    with TemporaryDirectory(prefix='g4-room-webgl-') as tmp:
        src=Path(tmp)/'startroom.bcres';dst=src.with_suffix('.json');src.write_bytes(room)
        subprocess.run([str(online/'Checks/InspectCgfx.exe'),str(src),str(dst)],check=True,stdout=subprocess.DEVNULL)
        report=json.loads(dst.read_text(encoding='utf-8-sig'));assert report['source_sha256']==sha(room)
        draws=source_room(report,geometry)
    assert len(draws)==31 and sum(len(d['indices']) for d in draws)==393
    def put(name,data):
        (out/name).write_bytes(data)
        return {'path':name,'sha256':sha(data),'bytes':len(data)}
    vertices=bytearray();textures={};manifest_draws=[]
    for d in draws:
        tex=np.round(d['tex']*255).astype(np.uint8);h,w,_=tex.shape;b=tex.tobytes();key=sha(b)
        if key not in textures:textures[key]={**put(key+'.rgba',b),'width':w,'height':h}
        vo=len(vertices);v=d['vertices'].astype('<f4');assert v.shape[1]==9
        vertices+=v.tobytes();io=len(vertices);indices=np.asarray(d['indices'],dtype='<u4');assert indices.max()<len(v)
        vertices+=indices.tobytes();manifest_draws.append({'material':d['name'],'texture':key,'vertex_stride':9,'vertex_offset':vo,'vertex_count':len(v),'index_offset':io,'index_count':indices.size,'source_tint':True,'wrap_u':d['wrap_u'],'wrap_v':d['wrap_v'],'blend':d['blend'],'cull':d['cull'],'alpha_test_raw':[int(d['alpha_test'])]})
    proof=json.loads((out.parent/'verification.json').read_text());assert proof['room_sha256']==sha(room)
    # The source stores row-vector camera pose matrices. Invert it in row
    # convention, multiply by row-vector perspective, serialize row-major;
    # WebGL interprets those exact floats as the equivalent column matrix.
    f=1/np.tan(np.deg2rad(15));n=.05;far=140.
    projection=np.array([[f/(400/240),0,0,0],[0,f,0,0],[0,0,(far+n)/(n-far),-1],[0,0,2*far*n/(n-far),0]])
    matrices=[]
    for pose in proof['samples_every_half_frame']['startroom_d']:
        matrices.append((np.linalg.inv(np.array(pose).reshape(4,4))@projection).astype('<f4').ravel().tolist())
    renderer=(runtime/'src/client/renderer.cpp').read_text()
    shaders={s:re.search(r'const char\* '+s+r'=R"\((.*?)\)";',renderer,re.S).group(1) for s in ('vs','fs')}
    asset={'schema':2,'id':'opening.room.inspection.g4','source_room_sha256':sha(room),'geometry':put('geometry.bin',vertices),'textures':textures,'draws':manifest_draws,'camera_mvp_matrices':matrices,'shader_sha256':{k:sha(v.encode()) for k,v in shaders.items()}}
    (out/'scene.json').write_text(json.dumps(asset,separators=(',',':')),encoding='utf8')
    for k,v in shaders.items():put(k+'.glsl',v.encode())
    (out/'index.html').write_text((Path(__file__).with_name('g4_startroom_webgl_inspection.html')).read_text(),encoding='utf8')
    from playwright.sync_api import sync_playwright
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self,*args):pass
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Quiet,directory=str(out)))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel="msedge",headless=True,args=['--mute-audio','--enable-webgl','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
            page=browser.new_page(viewport={'width':400,'height':240},device_scale_factor=1);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(f'http://127.0.0.1:{server.server_port}/');page.wait_for_function('window.roomReady===true',timeout=30000)
            renders={}
            for frame in (0,117,150):
                page.evaluate('(f)=>window.renderRoom(f*2)',frame);page.locator('canvas').screenshot(path=str(out/f'webgl-{frame}.png'))
                renders[str(frame)]=sha(Image.open(out/f'webgl-{frame}.png').convert('RGBA').tobytes())
            assert not errors,errors;browser.close()
    finally:server.shutdown();server.server_close()
    actual=online/'Checks/G4_Runtime_54b8ab6812d24c6ca139c6b90fcb9574_Step0.png'
    assert sha(actual.read_bytes())=='cf060ded77bd00c79e854d71693a919680e6fd43bfb62f13128abddd3adc72e5'
    native=np.asarray(Image.open(actual).convert('RGB'))[:240].astype(float);still=np.asarray(Image.open(out/'webgl-117.png').convert('RGB')).astype(float)
    rois=json.loads((out.parent/'static-render-verification.json').read_text())['static_roi_results'];results={}
    for name,row in rois.items():
        x0,y0,x1,y1=row['region']; delta=np.abs(native[y0:y1,x0:x1]-still[y0:y1,x0:x1]);results[name]={'mean_abs_rgb':float(delta.mean()),'fraction_all_channels_within_8':float((delta.max(-1)<=8).mean())}
    packed_estimate=len(gzip.compress((out/'scene.json').read_bytes()+bytes(vertices)+b''.join((out/t['path']).read_bytes() for t in textures.values()),mtime=0))
    result={'gzip_combined_estimate_bytes':packed_estimate,'source_room_sha256':sha(room),'shader_sha256':asset['shader_sha256'],'geometry_bytes':len(vertices),'unique_textures':len(textures),'texture_bytes':sum(t['bytes'] for t in textures.values()),'draws':len(draws),'triangles':393,'frame_hashes':renders,'static_rois':results}
    (out/'webgl-verification.json').write_text(json.dumps(result,indent=2),encoding='utf8');print(json.dumps(result,indent=2))
    assert all(r['mean_abs_rgb']<5 and r['fraction_all_channels_within_8']>=.85 for r in results.values()),'Actual shader differs from native static regions'
if __name__=='__main__':main()
