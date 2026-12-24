"""Verify original G4 opening-room camera geometry and principal source identity.

Source-local, offline inspection. The observed visible upper display corresponds
geometrically to the source's startroom_d camera proxy. No guessed alternate
camera, character animation, lighting, dialogue, or public assets are emitted.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse, collections, hashlib, json, math, struct, subprocess, sys
import numpy as np
import zstandard as zstd
from PIL import Image, ImageDraw
from package_g4_player import matrix, local

sha=lambda b:hashlib.sha256(b).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);a=p.parse_args();online=a.online.resolve()
    out=Path(__file__).resolve().parents[1]/'tests/recordings/g4-enrollment-ui/room-camera';out.mkdir(parents=True,exist_ok=True)
    sys.path[:0]=[str(online/'Engineering/Research'),str(online/'Engineering/Convert')]
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
    from cgfx_animation_curves import CharacterAnimationCgfx
    from cgfx_bind_geometry import geometry
    archives={}
    def read(arc,name):
        if arc not in archives:archives[arc]=tbaf_members(G4/arc)
        raw,entries=archives[arc];data=member(raw,entries[name]);return decompress_lz11(data) if data[0]==0x11 else data
    class CameraCgfx(CharacterAnimationCgfx):
        def curve(self,field):
            q=self.ptr(field)
            if self.u(q+12)==4:
                seg=self.ptr(q+20);fmt,count=self.u(seg+8),self.u(seg+12)
                if fmt>>5==7:
                    # The only unsupported scalar belongs to the additional fs
                    # track, not the camera's TRS track. Preserve, do not decode it.
                    assert fmt==228 and count==3
                    return {'kind':'opaque','keys':[],'format_flags_raw':fmt,'count':count,'raw_hex':self.raw(seg,32+4*count).hex()}
            return super().curve(field)
    arc='model/CharaMake/chara_make_model.tarc';room=read(arc,'startroom.bcres');cam=read(arc,'startroom_cam.bcres')
    assert sha(room)=='db8af892cff1f839458dfc11534d002f77ffc36949b2064c74b13fc36df40e00'
    assert sha(archives[arc][0])=='9b7b8f23ee15a131d878f67fefeced41d0d5bc2993e0188dbb6566b86dd1db10'
    with TemporaryDirectory(prefix='g4-opening-camera-') as tmp:
        work=Path(tmp)
        def inspect(name,data,exe):
            src=work/name;src.write_bytes(data);dst=work/(src.stem+'.json');subprocess.run([str(online/'Checks'/exe),str(src),str(dst)],check=True,stdout=subprocess.DEVNULL);return json.loads(dst.read_text(encoding='utf-8-sig'))
        r=inspect('startroom.bcres',room,'InspectCgfx.exe');c=inspect('startroom_cam.bcres',cam,'InspectCgfx.exe')
        model=r['models'][0];points,triangles,bindings,_=geometry(model);assert (len(points),len(triangles))==(614,395)
        offset=0;landmarks={}
        for binding in bindings:
            v=points[offset:offset+binding['vertices']];offset+=binding['vertices'];mat=model['materials'][model['meshes'][binding['mesh']]['MaterialId']]['Name']
            if mat=='tosho_table02':assert v.shape==(4,3);landmarks['table']=v
            if mat=='fsgroom_mado':assert v.shape==(12,3);landmarks['window']=v[[1,3]]
        assert offset==len(points) and len(landmarks)==2
        cc=CameraCgfx(cam);anims={row['name']:cc.animation(row) for row in cc.dictionary(cc.ptr(32+9*8))};models={m['Name']:m for m in c['models']};assert set(anims)==set(models)=={'startroom_u','startroom_d'}
        def camera(name,frame):
            m=models[name];b=m['bones'][0];a=anims[name];assert a['frame_endpoint']==150 and a['tracks'][0]['name']==name
            assert len(m['bones'])==1 and all(abs(b['scale'][k]-.01)<1e-8 for k in 'XYZ')
            track=a['tracks'][0];assert all(x['kind']!='opaque' for x in track['components']);pose=local(b,track,frame)
            if frame==0:assert np.max(np.abs(pose-matrix(b['local'])))<2e-5
            pose[:3,:3]/=.01;return pose
        def project(name,frame,p):
            pose=camera(name,frame);v=np.column_stack([p,np.ones(len(p))])@np.linalg.inv(pose);depth=-v[:,2];assert (depth>0).all()
            # 30-degree vertical perspective is the measurement-verified candidate;
            # the underlying constant is not identified in original executable code.
            f=120/math.tan(math.radians(30)/2)
            return np.stack([200+f*v[:,0]/depth,120-f*v[:,1]/depth],axis=-1)
        # Digitized corners from the untouched original native 400x240 upper image.
        refs=np.asarray([[69.5,148.7],[59.,170.7],[267.7,145.3],[278.8,166.5]])
        actual=online/'Checks/G4_Runtime_54b8ab6812d24c6ca139c6b90fcb9574_Step0.png';assert sha(actual.read_bytes())=='cf060ded77bd00c79e854d71693a919680e6fd43bfb62f13128abddd3adc72e5'
        samples=[]
        for name in ('startroom_d','startroom_u'):
            for i in range(301):samples.append((float(np.sqrt(np.mean((project(name,i/2,landmarks['table'])-refs)**2))),name,i/2))
        rms,name,frame=min(samples);assert name=='startroom_d' and frame==117 and rms<1.0,(rms,name,frame)
        xy=project(name,frame,landmarks['table']);endpoint=project(name,150,landmarks['window']);assert np.max(np.abs(endpoint[:,0]-[139,260]))<1.5
        upper_rms=min(x[0] for x in samples if x[1]=='startroom_u');assert upper_rms>100
        # A source-space diagnostic overlay, not a rebuilt game scene.
        image=Image.open(actual).convert('RGB').crop((0,0,400,240)).resize((1200,720),Image.Resampling.NEAREST);draw=ImageDraw.Draw(image)
        coords=[tuple((xy[i]*3).tolist()) for i in (0,1,3,2,0)];draw.line(coords,fill='#38ffdb',width=3)
        for point in refs*3:
            x,y=point;draw.ellipse((x-5,y-5,x+5,y+5),outline='#ffff22',width=2)
        image.save(out/'native-table-projection-check.png')
        camera_samples={n:[camera(n,i/2).reshape(-1).tolist() for i in range(301)] for n in anims}
        # Original source actor loaded in the same native scene; evidence combines
        # precise texture/geometry bytes with visual source face/skin identity.
        sol=read('model/char/npc_model_base.tarc','npc4032.bcmdl');face=read('model/char/npc_model_facetex.tarc','faceSetNPC4032.bctex')
        assert sha(sol)=='4e14ce09a6899e1bec397f11b6624b91079fa626e0514844eafd8a05bd8a0f5e' and sha(face)=='d588eb48b5142987ff2cc5260439aadafbdf548ba6874304dcdcbfc9cb65cbbc'
        sm=inspect('npc4032.bcmdl',sol,'InspectCgfx.exe');sf=inspect('faceSetNPC4032.bctex',face,'InspectCgfxTextures.exe');assert sm['models'][0]['Name']=='npc4032' and len(sm['models'][0]['bones'])==25
        native=(online/'Checks/G4_Runtime_54b8ab6812d24c6ca139c6b90fcb9574.state').read_bytes();assert sha(native)=='3029a3d22bf053f3d9ceb3f9ef39cd69f6fe05c7a86d4c2cb4f6a9b181f7ab1f';size=zstd.frame_content_size(native[256:]);assert 0<size<800*1024**2;state=zstd.ZstdDecompressor().decompress(native[256:],max_output_size=size)
        witnesses={'face_mip0':Path(sf['textures'][0]['levels'][0]['native_path']).read_bytes(),'geometry0':sol[28842:29098],'geometry1':sol[57685:57941]};proof={k:{'offset':state.find(v),'sha256':sha(v),'bytes':len(v)} for k,v in witnesses.items()};assert all(v['offset']>=0 for v in proof.values())
        assert b'npc4032' in state and b'faceSetNPC4032' in state
        motion_arc='model/char/char_motion.tarc';motion_raw,motion_entries=tbaf_members(G4/motion_arc);motion_by_length=collections.defaultdict(list)
        for motion_name in motion_entries:
            motion=read(motion_arc,motion_name);motion_by_length[len(motion)].append((motion_name,motion))
        resident={};at=0
        while (at:=state.find(b'CGFX\xff\xfe\x14\x00',at))>=0:
            length=struct.unpack_from('<I',state,at+12)[0]
            if at+length<=len(state):
                for motion_name,motion in motion_by_length.get(length,[]):
                    if state[at:at+length]==motion:resident[motion_name]={'offset':at,'sha256':sha(motion)}
            at+=8
        assert len(resident)==14
        rows={'room_sha256':sha(room),'camera_sha256':sha(cam),'room_counts':{'vertices':len(points),'triangles':len(triangles)},'fov_vertical_candidate_deg':30,'camera_proxy_basis':'source local -Z forward, +Y up; source matrix rigid after removing authored uniform .01 proxy icon scale','native_ref_sha256':sha(actual.read_bytes()),'table_digitized_px':refs.tolist(),'table_source_projection_px':xy.tolist(),'best_frame':frame,'best_source':name,'table_rms_px':rms,'alternate_upper_proxy_min_rms_px':upper_rms,'settled_window_projected_px':endpoint.tolist(),'samples_every_half_frame':camera_samples,'opaque_fs_track':anims['startroom_d']['tracks'][2]['components'][0],'source_sol':{'model_sha256':sha(sol),'face_sha256':sha(face),'witnesses':proof},'native_resident_motion_candidates':dict(sorted(resident.items()))}
        (out/'verification.json').write_text(json.dumps(rows,indent=2),encoding='utf8')
        print('Native table:',name,frame,'30-degree vertical FOV candidate RMS',rms,'alternate proxy min RMS',upper_rms,'settled window x',endpoint[:,0]);print('Sol native source residency',proof);print('Native resident exact motion candidates',sorted(resident));print('report SHA256',sha((out/'verification.json').read_bytes()))

if __name__=='__main__':main()
