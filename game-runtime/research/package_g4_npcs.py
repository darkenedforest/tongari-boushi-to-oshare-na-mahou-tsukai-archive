"""Package original G4 staff and an original candidate standing-idle animation.

The G4 staff and player share the named 25-bone skeleton but have different bind
lengths. Retarget the source 001 idle's offsets relative to the player reference
bind onto each NPC's own bind. Native NPC clip binding remains untraced; the
Reginald pose is visually compared against the original Step55 source capture.
"""
from pathlib import Path
import argparse, hashlib, json, subprocess, sys
import numpy as np
from PIL import Image
from package_g4_player import matrix, norm, local, curve


def retarget(bone, reference, track, frame):
    if not track:
        return matrix(bone['local'])
    props={'s':'scale','r':'rotation','t':'translation'}
    components=[]
    for c in track['components']:
        if c['kind']=='absent':
            components.append(c)
            continue
        prop=props[c['channel'][0]];axis=c['channel'][1].upper()
        base=reference[prop][axis];value=curve(c,frame,base)
        # The authored NPC bind offsets differ from the player's. Transfer the
        # real animation delta, not the player's absolute limb proportions.
        moved=bone[prop][axis]*(value/base) if prop=='scale' and abs(base)>1e-8 else bone[prop][axis]+value-base
        components.append(dict(channel=c['channel'],kind='inline_constant',value=moved))
    return local(bone,dict(components=components),frame)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('online',type=Path);args=parser.parse_args()
    online=args.online.resolve();root=Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(online/'Engineering/Research'));sys.path.insert(0,str(online/'Engineering/Convert'))
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
    from cgfx_animation_curves import CharacterAnimationCgfx
    archive=G4/'model/char/npc_model_base.tarc';raw,entries=tbaf_members(archive)
    motion_archive=G4/'model/char/char_motion.tarc';motion_raw,motion_entries=tbaf_members(motion_archive)
    motion=decompress_lz11(member(motion_raw,motion_entries['001.bcskla']));cg=CharacterAnimationCgfx(motion)
    animation=cg.animation(cg.dictionary(cg.ptr(32+9*8))[0]);tracks={t['name']:t for t in animation['tracks']};end=int(animation['frame_endpoint']);assert end==28
    work=root/'tests/recordings/g4-npc-conversion';work.mkdir(parents=True,exist_ok=True)
    def sha(data):return hashlib.sha256(data).hexdigest()
    def write(path,data):
        path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
        return dict(path=path.relative_to(root).as_posix(),sha256=sha(data),bytes=len(data))
    def inspect(data,folder):
        folder.mkdir(exist_ok=True);src=folder/'native.bcres';src.write_bytes(data);report=folder/'native.json'
        subprocess.run([str(online/'Checks/InspectCgfx.exe'),str(src),str(report)],check=True,stdout=subprocess.DEVNULL)
        r=json.loads(report.read_text(encoding='utf-8-sig'));assert r['source_sha256']==sha(data);return r
    refraw,refentries=tbaf_members(G4/'model/char/pc_model_base.tarc');refdata=member(refraw,refentries['face_00.bcmdl']);refdata=decompress_lz11(refdata) if refdata[0]==0x11 else refdata
    reference=inspect(refdata,work/'idle-reference')['models'][0];refs={b['Name']:b for b in reference['bones']};assert set(tracks)<=set(refs)
    roster=json.loads((online/'assets/world/npcs.json').read_text(encoding='utf8'))['actors'];seen=set()
    for actor in roster:
        if actor['model'] in seen:continue
        seen.add(actor['model']);id=int(actor['id'][-4:]);name=f'npc{id}';prefix=Path(actor['model']).parent
        ds=json.loads((online/actor['model']).read_text(encoding='utf8'))
        data=member(raw,entries[name+'.bcmdl']);data=decompress_lz11(data) if data[0]==0x11 else data
        report=inspect(data,work/name);m=report['models'][0];assert m['Name']==name
        bones={b['Index']:b for b in m['bones']};assert sorted(bones)==list(range(25)) and set(tracks)<=set(b['Name'] for b in bones.values())
        mt=matrix(m['transform']['local'])
        def worlds(frame=None):
            all={}
            def bone(i):
                b=bones[i]
                if i not in all:
                    posed=matrix(b['local']) if frame is None or b['Name'] not in tracks else retarget(b,refs[b['Name']],tracks[b['Name']],frame)
                    all[i]=posed@(bone(b['ParentIndex']) if b['ParentIndex']>=0 else np.eye(4))
                return all[i]
            return {i:bone(i) for i in bones}
        bind=worlds();error=max(np.abs(matrix(b['inverse_world'])@bind[i]-np.eye(4)).max() for i,b in bones.items());assert error<.002,(name,error)
        textures={}
        for t in report['textures']:
            pic=Image.frombytes('RGBA',(t['Width'],t['Height']),Path(t['decoded_path']).read_bytes(),'raw','BGRA')
            textures[t['Name']]={**write(root/prefix/'g4_textures'/f"{t['Name']}.rgba",pic.tobytes()),'width':pic.width,'height':pic.height,'source_sha256':t['native_sha256']}
        meshes=[]
        for mesh in m['meshes']:
            mat=m['materials'][mesh['MaterialId']];vs=mesh['decoded_interleaved_vertices']
            mapped=[x['TextureReference']['ReferenceName'] for x in mat['TextureMappers'] if x and x.get('TextureReference')]
            assert mapped[:2]==['c00_face00','c02_skin'],(name,mat['Name'],mapped)
            assert mat['FragmentShader']['TextureEnvironments'][0]['RawCommands'][::2][:2]==[4391732,768],(name,mat['Name'])
            for sub in mesh['submeshes']:
                mode=sub['skinning']['symbol'];indices=np.array([i for f in sub['faces'] for i in f['indices']],dtype='<u4');assert all(f['mode']['symbol']=='Triangles' for f in sub['faces'])
                pos=np.array([[v['Position'][c] for c in 'XYZ']+[1] for v in vs]);normal=np.array([[v['Normal'][c] for c in 'XYZ'] for v in vs]);uv0=np.array([[v['TexCoord0'][c] for c in 'XY'] if v['TexCoord0'] else [0,0] for v in vs]);uv1=np.array([[v['TexCoord1'][c] for c in 'XY'] if v['TexCoord1'] else [0,0] for v in vs])
                weights=np.zeros((len(vs),25));palette=sub['bone_indices']
                for i,v in enumerate(vs):
                    if mode=='Rigid':weights[i,palette[v['Indices']['b0']]]=1
                    elif mode=='None':assert len(palette)==1;weights[i,palette[0]]=1
                    elif mode=='Smooth':
                        for j in range(4):
                            if v['Weights'][f'w{j}']>0:weights[i,palette[v['Indices'][f'b{j}']]]+=v['Weights'][f'w{j}']
                    else:raise ValueError(mode)
                assert np.max(np.abs(weights.sum(1)-1))<1e-5
                color=[mat['MaterialColor']['DiffuseF'][c] for c in 'RGBA']
                meshes.append((pos,normal,uv0,uv1,indices,color,mat,weights,mode))
        def posed(all):
            result=[]
            for pos,normal,uv0,uv1,indices,color,mat,weights,mode in meshes:
                transforms=np.stack([(matrix(bones[i]['inverse_world'])@all[i] if mode=='Smooth' else all[i])@mt for i in sorted(bones)])
                trans=np.einsum('vb,bxy->vxy',weights,transforms)
                pp=np.einsum('vi,vij->vj',pos,trans)[:,:3];nn=norm(np.einsum('vi,vij->vj',normal,np.linalg.inv(trans[:,:3,:3]).transpose(0,2,1)))
                result.append((pp,nn))
            return result
        points=np.concatenate([row[0] for row in posed(bind)]);lo,hi=points.min(0),points.max(0)
        old_lo,old_hi=np.array(ds['bounds']);scale=(old_hi[1]-old_lo[1])/(hi[1]-lo[1]);off=np.array([0,old_lo[1]-lo[1]*scale,0])
        geom=bytearray();draws=[];triangles=0;first=posed(worlds(0))
        for (pos0,normal0,uv0,uv1,indices,color,mat,weights,mode),(pos,normal) in zip(meshes,first):
            vertex=np.concatenate([pos*scale+off,uv0,np.tile(color,(len(pos),1)),uv1,normal],axis=1).astype('<f4');assert vertex.shape[1]==14 and np.isfinite(vertex).all() and indices.max()<len(vertex)
            vo=len(geom);geom.extend(vertex.tobytes());io=len(geom);geom.extend(indices.tobytes());triangles+=len(indices)//3
            blend=mat['FragmentOperation']['BlendMode']['symbol']=='Blend'
            draws.append(dict(material=mat['Name'],texture='c00_face00',texture2='c02_skin',layered=True,vertex_stride=14,vertex_offset=vo,vertex_count=len(vertex),index_offset=io,index_count=len(indices),wrap_u=2,wrap_v=2,alpha_test_raw=[0 if blend else 1],blend=blend,cull='None'))
        samples=bytearray();count=sum(len(m[0]) for m in meshes);initial=None
        for frame in range(end+1):
            sample=np.concatenate([np.concatenate([pos*scale+off,n],axis=1) for pos,n in posed(worlds(frame))]).astype('<f4');assert sample.shape==(count,6) and np.isfinite(sample).all()
            if initial is None:initial=sample
            samples.extend(sample.tobytes())
        wrap_error=float(np.abs(sample-initial).max());assert wrap_error<.05,(name,wrap_error)
        idle={**write(root/prefix/'g4_idle.bin',bytes(samples)), 'vertex_count':count,'sample_count':end+1,'sample_stride_bytes':count*24,'samples_per_second':30,'source_archive':motion_archive.relative_to(online).as_posix(),'source_archive_sha256':sha(motion_raw),'source_member':'001.bcskla','source_sha256':sha(motion),'player_reference_sha256':sha(refdata),'endpoint_error':wrap_error,'scope':'Original idle candidate relative to native NPC bind. Native runtime selection/timing remain untraced.'}
        model=dict(schema=2,id=f'g4.{name}',source_unit=ds['source_unit'],source_game='g4',source={'path':archive.relative_to(online).as_posix(),'sha256':sha(raw),'member':name+'.bcmdl','member_decoded_sha256':sha(data)},geometry=write(root/prefix/'g4_geometry.bin',bytes(geom)),textures=textures,draws=draws,npc_idle=idle,position=ds['position'],bounds=[(lo*scale+off).tolist(),(hi*scale+off).tolist()],counts={'triangles':triangles,'bones':len(bones),'meshes':len(meshes)},scale_to_existing_actor_height=float(scale),pose='Original bind proportions with candidate original idle motion relative to player reference; native NPC binding remains untraced.',bind_inverse_error=float(error))
        (root/prefix/'model.json').write_text(json.dumps(model,indent=2)+'\n',encoding='utf8')
        print(name,triangles,'triangles',len(samples),'motion bytes',flush=True)
if __name__=='__main__':main()