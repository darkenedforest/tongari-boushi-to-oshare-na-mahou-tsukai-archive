"""Package verified opening-room geometry and seated Sol into runtime scene assets.

Original camera matrices and exact pose data are reused. Converts diagnostic
14-float animation to existing six-float position/normal layout.
No new dialogue, protected asset publication or production changes.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse, hashlib, json, struct, subprocess, sys
import numpy as np

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);a=p.parse_args()
    runtime=Path(__file__).resolve().parents[1];src=runtime/'tests/recordings/g4-enrollment-ui/room-camera/webgl-sol';dst=runtime/'assets/scenes/opening_room';dst.mkdir(parents=True,exist_ok=True)
    subprocess.run([sys.executable,str(Path(__file__).with_name('package_g4_startroom_webgl.py')),str(a.online.resolve()),'--sol','--package-only'],check=True)
    asset=json.loads((src/'scene.json').read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
    def read(row):
        p=(src/row['path']).resolve();assert p.is_relative_to(src.resolve());b=p.read_bytes();assert len(b)==row['bytes'] and sha(b)==row['sha256'];return b
    def put(name,b):
        p=dst/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);return {'path':p.relative_to(runtime).as_posix(),'bytes':len(b),'sha256':sha(b)}
    assert asset['source_room_sha256']=='db8af892cff1f839458dfc11534d002f77ffc36949b2064c74b13fc36df40e00'
    data=read(asset['geometry']);tex={}
    for key,t in asset['textures'].items():
        tex[key]={**put('textures/'+key+'.rgba',read(t)),'width':t['width'],'height':t['height']}
    # Fire planes have zero bind scale in the authored room. Decode their
    # exact skeletal scale curves rather than inventing a particle effect.
    online=a.online.resolve()
    sys.path[:0]=[str(online/'Engineering/Research'),str(online/'Engineering/Convert')]
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
    from cgfx_animation_curves import CharacterAnimationCgfx
    from package_g4_player import matrix,local
    raw,es=tbaf_members(G4/'model/CharaMake/chara_make_model.tarc')
    source=member(raw,es['startroom.bcres']);source=decompress_lz11(source) if source[0]==0x11 else source
    assert sha(source)==asset['source_room_sha256']
    with TemporaryDirectory(prefix='opening-room-motion-') as tmp:
        src_room=Path(tmp)/'startroom.bcres';src_room.write_bytes(source);rep=src_room.with_suffix('.json')
        subprocess.run([str(online/'Checks/InspectCgfx.exe'),str(src_room),str(rep)],check=True,stdout=subprocess.DEVNULL)
        native=json.loads(rep.read_text(encoding='utf-8-sig'))['models'][0]
    c=CharacterAnimationCgfx(source);anim=c.dictionary(c.ptr(32+9*8))[0];o=anim['object_offset']
    assert anim['name']=='startroom' and c.f(o+20)==150 and c.u(o+16)==1
    wanted={'fire03','fire04','fire05','fire_light1','snow_back03','snow_back04','snow_back05','snow_fro04','snow_fro05','snow_fro06','snow_fro07'};tracks={}
    # Original snow curves mix Hermite128/Hermite48 and StepLinear32
    # segments. Pinned SPICA KeyFrameQuantization enum/helpers establish
    # field layouts; the source group contains actual relative-pointer table
    # and segment-relative key times. Keep the group piecewise, not a guessed
    # one-segment linear snowfall.
    def signed12(x):return x-4096 if x>=2048 else x
    def segment_group(field):
        q=c.ptr(field);flag=c.u(q+12);n=c.u(q+16);assert flag in (0,4) and 0<n<=5
        pieces=[]
        for i in range(n):
            sg=c.ptr(q+20+4*i);start,end=c.f(sg),c.f(sg+4);fmt,nkeys=c.u(sg+8),c.u(sg+12);quant=fmt>>5
            assert (quant,fmt) in ((0,8),(2,72),(7,228)) and 2<=nkeys<=21
            scale,offset,fs=(1.,0.,1.) if quant==0 else (c.f(sg+20),c.f(sg+24),c.f(sg+28))
            keys=[]
            for j in range(nkeys):
                if quant==0:
                    raw=c.raw(sg+20+16*j,16);frame,value,si,so=struct.unpack('<4f',raw);assert struct.pack('<4f',frame,value,si,so)==raw
                elif quant==2:
                    raw=c.raw(sg+32+6*j,6);frame=raw[0];value=int.from_bytes(raw[1:3],'little');sl=int.from_bytes(raw[3:6],'little')
                    si=signed12(sl&4095)/32;so=signed12(sl>>12)/32
                    assert bytes([frame])+value.to_bytes(2,'little')+((int(si*32)&4095)|((int(so*32)&4095)<<12)).to_bytes(3,'little')==raw
                else:
                    raw=c.raw(sg+32+4*j,4);v=int.from_bytes(raw,'little');frame=v&4095;value=v>>12;si=so=0
                    assert (frame|(value<<12)).to_bytes(4,'little')==raw
                keys.append({'frame':start+frame*fs,'value':value*scale+offset,'source_in_slope':si,'source_out_slope':so})
            assert abs(keys[0]['frame']-start)<1e-5 and abs(keys[-1]['frame']-end)<1e-4
            assert all(a['frame']<b['frame'] for a,b in zip(keys,keys[1:]))
            pieces.append({'start':start,'end':end,'kind':'curve','is_linear_bit':bool(fmt&4),'keys':keys})
        assert all(abs(a['end']-b['start'])<1e-5 for a,b in zip(pieces,pieces[1:]))
        assert pieces[0]['start']<=0 and pieces[-1]['end']>=150
        return {'kind':'piecewise','segments':pieces}
    for t in c.dictionary(c.ptr(o+28)):
        if t['name'] not in wanted:continue
        at=t['object_offset'];flags=c.u(at);components=[]
        for i,ch in enumerate(['sx','sy','sz','rx','ry','rz','reserved_6','tx','ty','tz']):
            f=at+12+4*i
            if flags&(1<<(16+i)):v={'kind':'absent'}
            elif flags&(1<<(6+i)):v={'kind':'inline_constant','value':c.f(f)}
            else:v=segment_group(f) if t['name'].startswith('snow') and ch=='ty' else c.curve(f)
            components.append({'channel':ch,**v})
        tracks[t['name']]={'components':components}
    assert set(tracks)==wanted
    bones={b['Index']:b for b in native['bones']};mat=matrix(native['transform']['local'])
    def world(i,frame):
        b=bones[i];t=tracks.get(b['Name'])
        if t:
            t={'components':[({'channel':x['channel'],**next(z for z in reversed(x['segments']) if z['start']<=frame<=z['end'])} if x['kind']=='piecewise' else x) for x in t['components']]}
        return (local(b,t,frame) if t else matrix(b['local']))@(world(b['ParentIndex'],frame) if b['ParentIndex']>=0 else np.eye(4))
    motions={}
    for mesh in native['meshes']:
        if mesh['MeshNodeName'] not in wanted:continue
        sub,=mesh['submeshes'];i,=sub['bone_indices'];assert sub['skinning']['symbol']=='None'
        source_pos=np.array([[v['Position'][k] for k in 'XYZ']+[1] for v in mesh['decoded_interleaved_vertices']])
        positions=np.stack([(source_pos@world(i,k/2)@mat)[:,:3] for k in range(301)]).astype('<f4')
        assert positions.shape==(301,4,3) and np.isfinite(positions).all()
        name=mesh['MeshNodeName']
        assert name not in motions
        motions[name]={**put(mesh['MeshNodeName']+'-motion.bin',positions.tobytes()),'sample_count':301,'samples_per_second':60,'vertex_count':4,'source_bone':mesh['MeshNodeName']}
    assert len(motions)==11
    for name,draws in [('room',[d for d in asset['draws'] if not d.get('actor_motion')]),('sol',[d for d in asset['draws'] if d.get('actor_motion')])]:
        geom=bytearray();out=[];used=set()
        for d in draws:
            row=dict(d);vo,io=d['vertex_offset'],d['index_offset']
            if name=='room' and d.get('mesh') in motions:row['opening_motion']=motions[d['mesh']]
            row['vertex_offset']=len(geom);geom+=data[vo:vo+d['vertex_count']*d['vertex_stride']*4]
            row['index_offset']=len(geom);geom+=data[io:io+d['index_count']*4];out.append(row)
            used.add(d['texture'])
            if d.get('texture2'):used.add(d['texture2'])
            if d.get('opening_closed_face'):used.add(d['opening_closed_face'])
        meta={'schema':2,'id':'opening.'+name,'source_game':'g4','geometry':put(name+'.bin',geom),'textures':{k:tex[k] for k in sorted(used)},'draws':out}
        if name=='sol':
            m=asset['actor_motion'];assert m['source_clip_sha256']=='371b2167b611d5413b19bc230bd39bbf5d8a8f50ccec0dc968c7d3c4bc529d6b' and m['source_world_root']==[9.0,0.9700000286102295,2.5]
            poses=np.frombuffer(read(m),dtype='<f4').reshape(m['frames'],m['vertex_count'],14)
            positions=np.concatenate([poses[:,:,:3],poses[:,:,11:14]],axis=2).astype('<f4');assert np.array_equal(positions[0],positions[-1])
            meta['npc_idle']={**put('sol-motion.bin',positions.tobytes()),'vertex_count':m['vertex_count'],'sample_count':m['frames'],'samples_per_second':60,'sample_stride_bytes':m['vertex_count']*6*4,'source_clip_sha256':m['source_clip_sha256'],'source_world_root':m['source_world_root']}
            meta['source_model_sha256']=m['source_model_sha256'];meta['source_face_sha256']=m['source_face_sha256']
            # Captured native eye closure intervals, shifted into the source camera clock.
            meta['opening_blink_frames']=[[184,200],[216,232],[364,380],[400,416]]
        else:meta['source_room_sha256']=asset['source_room_sha256']
        put(name+'.json',json.dumps(meta,separators=(',',':')).encode())
    matrices=np.asarray(asset['camera_mvp_matrices'],dtype='<f4');assert matrices.shape==(301,16) and np.isfinite(matrices).all()
    # Pack 301 native projected camera samples (native 5:3, 60 half-frames/sec).
    put('camera.json',json.dumps({'sample_count':301,'samples_per_second':60,'aspect':[5,3],'mvp_matrices':matrices.tolist()},separators=(',',':')).encode())
    print('Opening assets: room',len([d for d in asset['draws'] if not d.get('actor_motion')]),'draws; actor motion',positions.nbytes,'bytes vs',m['bytes'],'diagnostic; camera',len(matrices))
if __name__=='__main__':main()
