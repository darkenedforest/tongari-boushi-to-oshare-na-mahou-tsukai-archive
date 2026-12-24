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
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);p.add_argument('--sol',action='store_true');p.add_argument('--package-only',action='store_true');a=p.parse_args()
    online=a.online.resolve();runtime=Path(__file__).resolve().parents[1];out=runtime/'tests/recordings/g4-enrollment-ui/room-camera'/('webgl-sol' if a.sol else 'webgl');out.mkdir(parents=True,exist_ok=True)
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
        vertices+=indices.tobytes();manifest_draws.append({'material':d['name'],'mesh':d['mesh_node'],'texture':key,'vertex_stride':9,'vertex_offset':vo,'vertex_count':len(v),'index_offset':io,'index_count':indices.size,'source_tint':True,'wrap_u':d['wrap_u'],'wrap_v':d['wrap_v'],'blend':d['blend'],'cull':d['cull'],'alpha_test_raw':[int(d['alpha_test'])]})
    proof=json.loads((out.parent/'verification.json').read_text());assert proof['room_sha256']==sha(room)
    actor_motion=None
    if a.sol:
        from package_g4_player import matrix, local, norm
        from cgfx_animation_curves import CharacterAnimationCgfx
        def read(arc,name):
            raw,es=tbaf_members(G4/arc);b=member(raw,es[name]);return decompress_lz11(b) if b[0]==0x11 else b
        model=read('model/char/npc_model_base.tarc','npc4032.bcmdl')
        face=read('model/char/npc_model_facetex.tarc','faceSetNPC4032.bctex')
        clip=read('model/char/char_motion.tarc','uma_20_130.bcskla')
        assert sha(model)==proof['source_sol']['model_sha256'] and sha(face)==proof['source_sol']['face_sha256']
        assert sha(clip)==proof['native_resident_motion_candidates']['uma_20_130.bcskla']['sha256']
        cg=CharacterAnimationCgfx(clip);animation=cg.animation(cg.dictionary(cg.ptr(32+9*8))[0]);assert animation['frame_endpoint']==30
        tracks={x['name']:x for x in animation['tracks']}
        root={c['channel']:c['value'] for c in tracks['root']['components'] if c['kind']=='inline_constant'}
        assert abs(root['tx']-9)<1e-6 and abs(root['ty']-.97)<1e-6 and abs(root['tz']-2.5)<1e-6
        with TemporaryDirectory(prefix='g4-room-sol-') as tmp:
            work=Path(tmp)
            def inspect(name,data,exe):
                src=work/name;dst=src.with_suffix('.json');src.write_bytes(data)
                subprocess.run([str(online/'Checks'/exe),str(src),str(dst)],check=True,stdout=subprocess.DEVNULL)
                return json.loads(dst.read_text(encoding='utf-8-sig'))
            mr=inspect('npc4032.bcmdl',model,'InspectCgfx.exe');fr=inspect('faceSetNPC4032.bctex',face,'InspectCgfxTextures.exe')
            m=mr['models'][0];mesh=m['meshes'][0];mat=m['materials'][mesh['MaterialId']];assert not mat['IsFragmentLightEnabled'] and not mat['IsVertexLightEnabled'] and not mat['IsHemiSphereLightEnabled'];assert len(m['meshes'])==1 and len(mesh['submeshes'])==1 and len(m['bones'])==25
            skin=next(t for t in mr['textures'] if t['Name']=='c02_skin')
            ft=fr['textures'][0];assert ft['Name']=='c00_face00';closed=next(t for t in fr['textures'] if t['Name']=='c00_face12')
            assert sha(Path(ft['levels'][0]['native_path']).read_bytes())==proof['source_sol']['witnesses']['face_mip0']['sha256']
            names=[]
            for t,path in [(ft,ft['levels'][0]['decoded_path']),(skin,skin['decoded_path']),(closed,closed['levels'][0]['decoded_path'])]:
                pic=Image.frombytes('RGBA',(t['Width'],t['Height']),Path(path).read_bytes(),'raw','BGRA');b=pic.tobytes();key=sha(b)
                textures[key]={**put(key+'.rgba',b),'width':pic.width,'height':pic.height};names.append(key)
            vs=mesh['decoded_interleaved_vertices'];sub=mesh['submeshes'][0];palette=sub['bone_indices'];assert sub['skinning']['symbol']=='Smooth'
            pos=np.array([[v['Position'][k] for k in 'XYZ']+[1] for v in vs]);normal=np.array([[v['Normal'][k] for k in 'XYZ'] for v in vs])
            uv0=np.array([[v['TexCoord0'][k] for k in 'XY'] for v in vs]);uv1=np.array([[v['TexCoord1'][k] for k in 'XY'] for v in vs]);weights=np.zeros((len(vs),25))
            bones={b['Index']:b for b in m['bones']};assert sorted(bones)==list(range(25))
            for i,v in enumerate(vs):
                for j in range(4):
                    wt=v['Weights'][f'w{j}']
                    if wt>0:weights[i,palette[v['Indices'][f'b{j}']]]+=wt
            assert np.allclose(weights.sum(1),1)
            samples=[]
            for f in np.linspace(0,30,61):
                worlds={}
                for i,b in bones.items():
                    t=tracks.get(b['Name']);worlds[i]=(local(b,t,f) if t else matrix(b['local']))@(worlds[b['ParentIndex']] if b['ParentIndex']>=0 else np.eye(4))
                trans=np.einsum('vb,bij->vij',weights,np.stack([matrix(bones[i]['inverse_world'])@worlds[i] for i in range(25)]))
                pp=np.einsum('vi,vij->vj',pos,trans)[:,:3];nn=norm(np.einsum('vi,vij->vj',normal,np.linalg.inv(trans[:,:3,:3]).transpose(0,2,1)))
                samples.append(np.column_stack([pp,uv0,np.ones((len(vs),4)),uv1,nn]).astype('<f4'))
            assert np.max(np.abs(samples[0]-samples[-1]))<1e-5
            start=len(vertices);vertices+=samples[0].tobytes();io=len(vertices);indices=np.array([i for f in sub['faces'] for i in f['indices']],dtype='<u4');vertices+=indices.tobytes()
            motion=put('sol-motion.bin',np.stack(samples).tobytes());actor_motion={**motion,'frames':61,'vertex_count':len(vs),'stride_bytes':len(vs)*14*4,'source_model_sha256':sha(model),'source_face_sha256':sha(face),'source_clip_sha256':sha(clip),'source_world_root':[root['tx'],root['ty'],root['tz']]}
            manifest_draws.append({'material':'Sol original source face','texture':names[0],'texture2':names[1],'opening_closed_face':names[2],'layered':True,'source_unlit':True,'actor_motion':True,'vertex_stride':14,'vertex_offset':start,'vertex_count':len(vs),'index_offset':io,'index_count':len(indices),'source_tint':True,'wrap_u':2,'wrap_v':2,'blend':False,'cull':'BackFace','alpha_test_raw':[0]})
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
    asset={'schema':2,'id':'opening.room.inspection.g4','source_room_sha256':sha(room),'geometry':put('geometry.bin',vertices),'textures':textures,'draws':manifest_draws,'camera_mvp_matrices':matrices,'shader_sha256':{k:sha(v.encode()) for k,v in shaders.items()},'actor_motion':actor_motion}
    (out/'scene.json').write_text(json.dumps(asset,separators=(',',':')),encoding='utf8')
    for k,v in shaders.items():put(k+'.glsl',v.encode())
    (out/'index.html').write_text((Path(__file__).with_name('g4_startroom_webgl_inspection.html')).read_text(),encoding='utf8')
    if a.package_only:return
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
            for frame in (0,89.5,101,117,131,146.5,150) if a.sol else (0,117,150):
                page.evaluate('(f)=>window.renderRoom(f*2)',frame);page.locator('canvas').screenshot(path=str(out/f'webgl-{frame}.png'))
                renders[str(frame)]=sha(Image.open(out/f'webgl-{frame}.png').convert('RGBA').tobytes())
            animated={}
            if a.sol:
                for index in (0,20,40,60):
                    page.evaluate('(i)=>window.renderRoom(234,i)',index);path=out/f'sol-loop-{index}.png';page.locator('canvas').screenshot(path=str(path));animated[str(index)]=sha(Image.open(path).convert('RGBA').tobytes())
                assert animated['0']==animated['60'] and len(set(animated.values()))>=3
            assert not errors,errors;browser.close()
    finally:server.shutdown();server.server_close()
    actual=online/'Checks/G4_Runtime_54b8ab6812d24c6ca139c6b90fcb9574_Step0.png'
    assert sha(actual.read_bytes())=='cf060ded77bd00c79e854d71693a919680e6fd43bfb62f13128abddd3adc72e5'
    native=np.asarray(Image.open(actual).convert('RGB'))[:240].astype(float);still=np.asarray(Image.open(out/'webgl-117.png').convert('RGB')).astype(float)
    rois=json.loads((out.parent/'static-render-verification.json').read_text())['static_roi_results'];results={}
    for name,row in rois.items():
        x0,y0,x1,y1=row['region']; delta=np.abs(native[y0:y1,x0:x1]-still[y0:y1,x0:x1]);results[name]={'mean_abs_rgb':float(delta.mean()),'fraction_all_channels_within_8':float((delta.max(-1)<=8).mean())}
    packed_estimate=len(gzip.compress((out/'scene.json').read_bytes()+bytes(vertices)+b''.join((out/t['path']).read_bytes() for t in textures.values())+((out/actor_motion['path']).read_bytes() if actor_motion else b''),mtime=0))
    eye_results={}
    if a.sol:
        native_motion=out.parent/'native-motion'
        if not (native_motion/'capture-report.json').exists():
            subprocess.run([sys.executable,str(Path(__file__).with_name('capture_g4_opening_motion.py')),str(online)],check=True)
        ref=json.loads((native_motion/'capture-report.json').read_text())
        for nf,rf,eye in [(125,'89.5',[(77,72),(118,71)]),(150,'101',[(114,77),(154,78)]),(180,'117',[(150,86),(188,86)]),(210,'131',[(172,95),(207,96)]),(240,'146.5',[(182,100),(217,100)])]:
            path=native_motion/f'native-{nf:03d}.png';assert sha(path.read_bytes())==ref['frames'][str(nf)]['sha256']
            def points(image_path):
                im=np.asarray(Image.open(image_path).convert('RGB')).astype(float);coords=[]
                for x,y in eye:
                    z=im[y-9:y+10,x-9:x+10];a=(z[:,:,2]>z[:,:,0]*1.4)&(z[:,:,2]>75)&(z[:,:,1]>30)
                    yy,xx=np.where(a);assert len(xx)>20;coords.append([xx.mean()+x-9,yy.mean()+y-9])
                return np.array(coords)
            ref_pts=points(path);actual_pts=points(out/f'webgl-{rf}.png');d=np.linalg.norm(ref_pts-actual_pts,axis=1)
            assert d.max()<4,(nf,d)
            eye_results[str(nf)]={'camera_frame':float(rf),'native_eye_centers':ref_pts.tolist(),'browser_eye_centers':actual_pts.tolist(),'distance_px':d.tolist()}
    result={'actor_motion':actor_motion,'animation_frame_hashes':animated,'native_eye_comparisons':eye_results,'gzip_combined_estimate_bytes':packed_estimate,'source_room_sha256':sha(room),'shader_sha256':asset['shader_sha256'],'geometry_bytes':len(vertices),'unique_textures':len(textures),'texture_bytes':sum(t['bytes'] for t in textures.values()),'draws':len(manifest_draws),'triangles':sum(d['index_count']//3 for d in manifest_draws),'frame_hashes':renders,'static_rois':results}
    (out/'webgl-verification.json').write_text(json.dumps(result,indent=2),encoding='utf8');print(json.dumps(result,indent=2))
    assert all(r['mean_abs_rgb']<5 and r['fraction_all_channels_within_8']>=.85 for r in results.values()),'Actual shader differs from native static regions'
if __name__=='__main__':main()
