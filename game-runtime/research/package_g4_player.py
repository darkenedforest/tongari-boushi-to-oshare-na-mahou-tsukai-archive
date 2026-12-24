"""Build a source-native G4 enrollment avatar with source skeletal samples.

The selected appearance matches the original new-game capture. The 001/002/003
clip names are candidate gait bindings identified by pose, not traced runtime IDs.
No new textures, invented geometry or test-save clothing are used.
"""
from pathlib import Path
import argparse, hashlib, json, math, shutil, struct, subprocess, sys
import numpy as np
from PIL import Image


def matrix(v):
    return np.array([[v[f'M{i}{j}'] for j in range(1,5)] for i in range(1,5)],float)


def norm(v):
    return v/np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1e-12)


def curve(c,frame,default):
    if not c or c['kind']=='absent': return default
    if c['kind']=='inline_constant': return c['value']
    assert c['kind']=='curve'
    keys=c['keys']; assert keys
    if frame<=keys[0]['frame']: return keys[0]['value']
    if frame>=keys[-1]['frame']: return keys[-1]['value']
    i=next(i for i,k in enumerate(keys) if k['frame']>frame)
    l,r=keys[i-1],keys[i];dt=r['frame']-l['frame']; t=(frame-l['frame'])/dt
    if c['is_linear_bit']: return l['value']+(r['value']-l['value'])*t
    # Reference CGFX reader rescales frame and value, not the decoded Hermite slopes.
    return (2*t**3-3*t*t+1)*l['value']+(t**3-2*t*t+t)*dt*l['source_out_slope']+(-2*t**3+3*t*t)*r['value']+(t**3-t*t)*dt*r['source_in_slope']


def local(b,track,frame):
    cs={c['channel']:c for c in track['components']} if track else {}
    assert not cs or cs['reserved_6']['kind']=='absent'
    v=lambda prop,k,c:curve(cs.get(c),frame,b[prop][k])
    ax,ay,az=[v('rotation',k,'r'+k.lower()) for k in 'XYZ']
    cx,sx=math.cos(ax),math.sin(ax);cy,sy=math.cos(ay),math.sin(ay);cz,sz=math.cos(az),math.sin(az)
    rx=np.array([[1,0,0,0],[0,cx,sx,0],[0,-sx,cx,0],[0,0,0,1]])
    ry=np.array([[cy,0,-sy,0],[0,1,0,0],[sy,0,cy,0],[0,0,0,1]])
    rz=np.array([[cz,sz,0,0],[-sz,cz,0,0],[0,0,1,0],[0,0,0,1]])
    out=np.diag([v('scale',k,'s'+k.lower()) for k in 'XYZ']+[1.0])@rx@ry@rz
    out[3,:3]=[v('translation',k,'t'+k.lower()) for k in 'XYZ']
    return out


def main():
    parser=argparse.ArgumentParser();parser.add_argument('online',type=Path);parser.add_argument('--creator-hair',choices=[f'hair_{n:02d}_00' for n in range(20)]);parser.add_argument('--female-body',action='store_true');args=parser.parse_args();assert not (args.female_body and args.creator_hair)
    online=args.online.resolve();root=Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(online/'Engineering/Research'));sys.path.insert(0,str(online/'Engineering/Convert'))
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
    from cgfx_animation_curves import CharacterAnimationCgfx
    work=root/'tests/recordings'/('g4-creator-hair-'+args.creator_hair if args.creator_hair else 'g4-female-default-packaging' if args.female_body else 'g4-stock-default-packaging');work.mkdir(parents=True,exist_ok=True)
    out=(root/'assets/creator/hair'/args.creator_hair if args.creator_hair else root/'assets/creator/female-body' if args.female_body else root/'assets/characters/player');out.mkdir(parents=True,exist_ok=True)
    char=G4/'model/char';sources={};archives={}
    digest=lambda b:hashlib.sha256(b).hexdigest()
    def read(archive,name):
        if archive not in archives:archives[archive]=tbaf_members(char/archive)
        raw,entries=archives[archive];stored=member(raw,entries[name]);data=decompress_lz11(stored) if stored[0]==0x11 else stored
        sources[name]={'archive':(char/archive).relative_to(online).as_posix(),'archive_sha256':digest(raw),'member_sha256':digest(data)}
        return data
    def write(path,data):
        path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
        return dict(path=path.relative_to(root).as_posix(),sha256=digest(data),bytes=len(data))
    compiler=Path(r'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe')
    dll=work/'CGFXModel.dll';shutil.copy2(online/'Checks/CGFXModel.dll',dll)
    decoder=work/'DecodeTchnk.exe';subprocess.run([str(compiler),'/nologo','/target:exe',f'/reference:{dll}',f'/out:{decoder}',str(root/'research/decode_g4_tchnk.cs')],check=True)
    def chunk(archive,name):
        data=read(archive,name);p=work/name;p.write_bytes(data)
        subprocess.run([str(decoder),str(p)],check=True,stdout=subprocess.DEVNULL)
        _,w,h,_=struct.unpack_from('<4I',data)
        return Image.frombytes('RGBA',(w,h),Path(str(p)+'.bgra').read_bytes(),'raw','BGRA')
    skin=chunk('char_wearchnk.tarc','ch00_skin_01.tchnk')
    hair=chunk('char_wearchnk.tarc','ch00_hair_00.tchnk');assert skin.size==(64,64) and hair.size==(32,32)
    skin.paste(hair,(32,32))
    cloth=Image.new('RGBA',(128,128),(0,0,0,0))
    for archive,name,xy,size in [('char_wearchnk_upper2.tarc','top002_h.tchnk' if args.female_body else 'top001_h.tchnk',(0,64),(128,64)),('char_wearchnk_skirt.tarc' if args.female_body else 'char_wearchnk_pants.tarc','skirt40_h.tchnk' if args.female_body else 'pants000_h.tchnk',(0,0),(64,64)),('char_wearchnk_shoes.tarc','foot003_h.tchnk',(64,0),(32,64))]:
        im=chunk(archive,name);assert im.size==size;cloth.paste(im,xy)
    face=work/'faceSetPC000.bctex';face.write_bytes(read('pc_model_facetex.tarc',face.name));report=work/'face.json'
    subprocess.run([str(online/'Checks/InspectCgfxTextures.exe'),str(face),str(report)],check=True,stdout=subprocess.DEVNULL)
    info=json.loads(report.read_text(encoding='utf-8-sig'))['textures'][0];assert info['Name']=='c00_face00_00'
    face_pic=Image.frombytes('RGBA',(info['Width'],info['Height']),Path(info['levels'][0]['decoded_path']).read_bytes(),'raw','BGRA')
    textures=(json.loads((root/'assets/characters/player/player.json').read_text(encoding='utf8'))['textures'] if args.creator_hair else {name:{**write(out/'g4_textures'/f'{name}.rgba',pic.tobytes()),'width':pic.width,'height':pic.height} for name,pic in [('face',face_pic),('cloth',cloth),('skin',skin)]})
    models=[];parts=[]
    for name in ['face_00',args.creator_hair or ('hair_03_00' if args.female_body else 'hair_02_00'),'shirt','skirt' if args.female_body else 'pants','shoes']:
        src=work/(name+'.bcres');data=read('pc_model_base.tarc',name+'.bcmdl');src.write_bytes(data);rep=work/(name+'.json')
        subprocess.run([str(online/'Checks/InspectCgfx.exe'),str(src),str(rep)],check=True,stdout=subprocess.DEVNULL)
        r=json.loads(rep.read_text(encoding='utf-8-sig'));assert r['source_sha256']==digest(data)
        m=r['models'][0];assert m['Name']==name;models.append(m)
        bones={b['Index']:b for b in m['bones']};assert len(bones)==25
        assert max(np.abs(local(b,None,0)-matrix(b['local'])).max() for b in bones.values())<1e-5
        for mesh in m['meshes']:
            v=mesh['decoded_interleaved_vertices'];mat=m['materials'][mesh['MaterialId']]
            mapped=[x['TextureReference']['ReferenceName'] for x in mat['TextureMappers'] if x and x.get('TextureReference')]
            assert mapped[:2] in [['c00_face00','c02_skin'],['c01_cloth','c02_skin']]
            for sub in mesh['submeshes']:
                assert all(f['mode']['symbol']=='Triangles' for f in sub['faces'])
                ids=np.array([i for f in sub['faces'] for i in f['indices']],dtype='<u4')
                uv=np.array([[r['TexCoord0'][k] for k in 'XY'] if r['TexCoord0'] else [0,0] for r in v]);uv1=np.array([[r['TexCoord1'][k] for k in 'XY'] if r['TexCoord1'] else [0,0] for r in v])
                color=[mat['MaterialColor']['DiffuseF'][k] for k in 'RGBA']
                pos=np.array([[r['Position'][k] for k in 'XYZ']+[1] for r in v]);normal=np.array([[r['Normal'][k] for k in 'XYZ'] for r in v]);mode=sub['skinning']['symbol']; palette=sub['bone_indices']
                weights=np.zeros((len(v),len(bones)))
                for i,vert in enumerate(v):
                    if mode=='None': assert len(palette)==1;weights[i,palette[0]]=1
                    elif mode=='Rigid': weights[i,palette[vert['Indices']['b0']]]=1
                    elif mode=='Smooth':
                        for j in range(4):
                            if vert['Weights'][f'w{j}']>0:weights[i,palette[vert['Indices'][f'b{j}']]]+=vert['Weights'][f'w{j}']
                    else: raise ValueError(mode)
                assert np.max(np.abs(weights.sum(1)-1))<1e-5
                parts.append(dict(model=m,name=name,material=mat['Name'],texture='face' if mapped[0]=='c00_face00' else 'cloth',positions=pos,normals=normal,weights=weights,mode=mode,uv=uv,uv1=uv1,color=color,ids=ids))
    def poses(tracks,frame):
        all_worlds={};result=[]
        for part in parts:
            m=part['model']; key=m['Name'];bones={b['Index']:b for b in m['bones']}
            if key not in all_worlds:
                worlds={}
                def bone(i):
                    b=bones[i]
                    if i not in worlds:worlds[i]=local(b,tracks.get(b['Name']),frame)@(bone(b['ParentIndex']) if b['ParentIndex']>=0 else np.eye(4))
                    return worlds[i]
                all_worlds[key]={i:bone(i) for i in bones}
            worlds=all_worlds[key];mt=matrix(m['transform']['local'])
            transforms=np.stack([(matrix(bones[i]['inverse_world'])@worlds[i] if part['mode']=='Smooth' else worlds[i])@mt for i in sorted(bones)])
            trans=np.einsum('vb,bxy->vxy',part['weights'],transforms)
            pos=np.einsum('vi,vij->vj',part['positions'],trans)[:,:3]
            n=norm(np.einsum('vi,vij->vj',part['normals'],np.linalg.inv(trans[:,:3,:3]).transpose(0,2,1)))
            result.append((pos,n))
        return result
    bind=poses({},0);pts=np.concatenate([p for p,_ in bind]);lo=pts.min(0);hi=pts.max(0)
    # Preserve the previously calibrated body scale across appearance choices.
    # Hair height is an appearance feature, not a reason to resize the character.
    scale=1.0109084012130778;shift=np.array([0,-lo[1]*scale,0]);
    if args.creator_hair:
        # Keep the unmodified stock body/feet scale and origin, then package only the selected hairstyle.
        assert abs(min(np.min(p[:,1]) for (p,_),part in zip(bind,parts) if part['name']!='hair_02_00' and part['name']!=args.creator_hair)-lo[1])<1e-6
        parts,bind=zip(*[(part,pose) for part,pose in zip(parts,bind) if part['name']==args.creator_hair]);parts=list(parts);bind=list(bind)
        pts=np.concatenate([p for p,_ in bind]);lo=pts.min(0);hi=pts.max(0)
    clips={};samples=bytearray(); vertex_count=sum(len(p['positions']) for p in parts)
    for gait,num in [('idle','001'),('walk','002'),('run','003')]:
        data=read('char_motion.tarc',num+'.bcskla');cg=CharacterAnimationCgfx(data);a=cg.animation(cg.dictionary(cg.ptr(32+9*8))[0]);tracks={t['name']:t for t in a['tracks']}
        assert set(tracks)<=set(b['Name'] for b in models[0]['bones']);end=int(a['frame_endpoint']);assert a['frame_endpoint']==end
        start=len(samples);first=None;last=None
        for i in range(end*2+1):
            pose=poses(tracks,i/2);array=np.concatenate([np.concatenate([pos*scale+shift,n],axis=1) for pos,n in pose]).astype('<f4');assert array.shape==(vertex_count,6) and np.isfinite(array).all()
            if first is None:first=array
            last=array;samples.extend(array.tobytes())
        loop_error=float(np.max(np.abs(first-last)));assert loop_error<.08,(gait,loop_error)
        clips[gait]=dict(source_name=num,source_frames=end,source_sha256=digest(data),offset_bytes=start,sample_count=end*2+1,loop_samples=end*2,new_runtime_samples_per_second=60,source_endpoint_error=loop_error)
    geometry=bytearray();draws=[];triangles=0
    for part,(pos,n) in zip(parts,bind):
        v=np.concatenate([pos*scale+shift,part['uv'],np.tile(part['color'],(len(pos),1)),part['uv1'],n],axis=1).astype('<f4');ids=part['ids'];assert v.shape[1]==14 and ids.max()<len(v)
        vo=len(geometry);geometry.extend(v.tobytes());io=len(geometry);geometry.extend(ids.tobytes());triangles+=len(ids)//3
        draws.append(dict(mesh=part['name'],material=part['material'],texture=part['texture'],texture2='skin',layered=True,vertex_stride=14,vertex_offset=vo,vertex_count=len(v),index_offset=io,index_count=len(ids),wrap_u=0,wrap_v=0,alpha_test_raw=[1],blend=False,cull='None'))
    meta=dict(schema=2,id='character.player.g4_enrollment_preview',source_game='g4',source_world_scale=float(scale),sources=sources,geometry=write(out/'g4_geometry.bin',bytes(geometry)),textures=textures,draws=draws,bounds=[(lo*scale+shift).tolist(),(hi*scale+shift).tolist()],counts=dict(meshes=len(parts),bones=25,triangles=triangles),pose='Source bind geometry; candidate original clips baked with authored bone transforms and weighted normals.',source_limit='Manual creator first-option default verified in native capture and differential source memory witnesses: faceSetPC000, hair_02_00 geometry, skin_01. Hair color and clothing visually retained. Clip binding and playback rate await direct native timing comparison.',motion={**write(out/'g4_motion.bin',bytes(samples)),'vertex_count':vertex_count,'components_per_vertex':6,'sample_stride_bytes':vertex_count*6*4,'clips':clips,'transition_seconds':.15,'transition_scope':'Adapted runtime blending. Source clip timing candidate 30 frames/s, sampled at half-frame intervals.'})
    if args.female_body:
        meta['id']='character.creator.female_body';meta['source_limit']='Female default hair03, face000, skin01 verified by native selection and source witnesses. Stock shirt top002, skirt40 and foot003 are strongest native pixel-palette matches; full visual verification against source runtime pending.'
    if args.creator_hair:
        meta['id']='character.creator.'+args.creator_hair;meta['source_limit']='Source-native '+('male' if args.creator_hair in [f'hair_{n:02d}_00' for n in (2,1,6,0,7,8,14,12,16,18)] else 'female')+' creator hairstyle, independently packaged with the same source body scale and gait sample clock. Actual runtime selection still pending.'
    (out/'player.json').write_text(json.dumps(meta,indent=2)+'\n',encoding='utf8')
    print('G4 source avatar:',vertex_count,'vertices',triangles,'triangles',len(samples),'motion bytes',[(g,c['source_endpoint_error']) for g,c in clips.items()])
if __name__=='__main__':main()
