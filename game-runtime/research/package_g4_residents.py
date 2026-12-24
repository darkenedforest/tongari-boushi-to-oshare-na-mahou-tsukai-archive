"""Package source G4 student meshes, native texture bindings and candidate gait samples.

All identities and clothes come from the original G4 data. The authored 001/002
motion tracks are applied as relative offsets on each student's own skeleton.
Runtime clip choice and exact pace are still preview adaptations.
"""
from pathlib import Path
import argparse,hashlib,json,subprocess,sys
import numpy as np
from PIL import Image
from package_g4_player import matrix,norm
from package_g4_npcs import retarget

RESIDENTS=(1015,1122,1141,1144,1156,1157,1159,1035,1101,1103,1115,1124,1031,1120,1109,1049,1061,1155)
TITLE_RESIDENTS=(1101,1124,1155)
SPECIAL_ACTORS=(2018,2033,)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('online',type=Path);parser.add_argument('--title',action='store_true');parser.add_argument('--ids',nargs='+',type=int);args=parser.parse_args();assert not (args.title and args.ids);assert not args.ids or set(args.ids)<=set(RESIDENTS+SPECIAL_ACTORS)
    online=args.online.resolve();root=Path(__file__).resolve().parents[1]
    sys.path[:0]=[str(online/'Engineering/Research'),str(online/'Engineering/Convert')]
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
    from cgfx_animation_curves import CharacterAnimationCgfx
    char=G4/'model/char';work=root/'tests/recordings/g4-resident-source';work.mkdir(exist_ok=True)
    digest=lambda b:hashlib.sha256(b).hexdigest();archives={}
    def read(archive,name):
        if archive not in archives:archives[archive]=tbaf_members(char/archive)
        raw,e=archives[archive];data=member(raw,e[name]);data=decompress_lz11(data) if data[0]==0x11 else data
        return data,dict(archive=(char/archive).relative_to(online).as_posix(),archive_sha256=digest(raw),member=name,member_sha256=digest(data))
    def inspect(data,folder,texture=False):
        folder.mkdir(parents=True,exist_ok=True);p=folder/'native.bcres';p.write_bytes(data);r=folder/'native.json'
        exe='InspectCgfxTextures.exe' if texture else 'InspectCgfx.exe'
        subprocess.run([str(online/'Checks'/exe),str(p),str(r)],check=True,stdout=subprocess.DEVNULL)
        d=json.loads(r.read_text(encoding='utf-8-sig'));assert d['source_sha256']==digest(data);return d
    def write(p,data):p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);return dict(path=p.relative_to(root).as_posix(),bytes=len(data),sha256=digest(data))
    def picture(t):
        path=t['levels'][0]['decoded_path'] if 'levels' in t else t['decoded_path'];return Image.frombytes('RGBA',(t['Width'],t['Height']),Path(path).read_bytes(),'raw','BGRA')
    refdata,refsource=read('pc_model_base.tarc','face_00.bcmdl');ref=inspect(refdata,work/'reference')['models'][0];refs={b['Name']:b for b in ref['bones']}
    clips={}
    for gait,num in [('idle','001'),('walk','002')]:
        data,source=read('char_motion.tarc',num+'.bcskla');cg=CharacterAnimationCgfx(data);a=cg.animation(cg.dictionary(cg.ptr(32+9*8))[0]);tracks={t['name']:t for t in a['tracks']};end=int(a['frame_endpoint']);assert a['frame_endpoint']==end and set(tracks)<=set(refs);clips[gait]=(tracks,end,source)
    base_scale=json.loads((root/'assets/characters/player/player.json').read_text(encoding='utf8'))['source_world_scale'];assert .5<base_scale<2
    for i in (TITLE_RESIDENTS if args.title else (args.ids or RESIDENTS+SPECIAL_ACTORS)):
        # Original cat world matrix has uniform scale .6298877000808716, witnessed
        # repeatedly at x5,z7 in the native pastry room, distinct from students.
        scale=base_scale*(.6298877000808716 if i==2018 else 1.)
        name=f'npc{i}';out=(root/'assets/title/actors' if args.title else root/'assets/characters/residents')/name;out.mkdir(parents=True,exist_ok=True);folder=work/name
        data,modelsrc=read('npc_model_base.tarc',name+'.bcmdl');report=inspect(data,folder);m=report['models'][0];assert m['Name']==name
        bones={b['Index']:b for b in m['bones']};assert sorted(bones)==list(range(25));mt=matrix(m['transform']['local']);bn={b['Name'] for b in bones.values()}
        assert all(set(tracks)<=bn for tracks,_,_ in clips.values())
        textures={};tex_sources={}
        def keep(name,pic):textures[name]={**write(out/(name+'.rgba'),pic.tobytes()),'width':pic.width,'height':pic.height}
        embedded={t['Name']:picture(t) for t in report['textures']};keep('c02_skin',embedded['c02_skin'])
        for key,archive,member_name in [('c01_cloth','npc_model_clothtex.tarc',name+'c01_cloth.bctex'),('c00_face00','npc_model_facetex.tarc',f'faceSetNPC{i}.bctex')]:
            if i in SPECIAL_ACTORS and key=='c01_cloth':continue # These original actors use a single face/skin mesh.
            data,tex_sources[key]=read(archive,member_name);t=next(t for t in inspect(data,folder/key,True)['textures'] if t['Name']==key);pic=picture(t)
            if key=='c00_face00':
                assert pic.size==embedded[key].size
                tex_sources[key]['embedded_default_sha256']=digest(embedded[key].tobytes())
                tex_sources[key]['external_default_matches_embedded']=pic.tobytes()==embedded[key].tobytes()
            keep(key,pic)
        meshes=[]
        for mesh in m['meshes']:
            mat=m['materials'][mesh['MaterialId']];vs=mesh['decoded_interleaved_vertices'];mapped=[x['TextureReference']['ReferenceName'] for x in mat['TextureMappers'] if x and x.get('TextureReference')];assert mapped[:2] in [['c00_face00','c02_skin'],['c01_cloth','c02_skin']]
            for sub in mesh['submeshes']:
                mode=sub['skinning']['symbol'];indices=np.array([i for f in sub['faces'] for i in f['indices']],dtype='<u4');assert all(f['mode']['symbol']=='Triangles' for f in sub['faces'])
                pos=np.array([[v['Position'][c] for c in 'XYZ']+[1] for v in vs]);normal=np.array([[v['Normal'][c] for c in 'XYZ'] for v in vs]);uv0=np.array([[v['TexCoord0'][c] for c in 'XY'] if v['TexCoord0'] else [0,0] for v in vs]);uv1=np.array([[v['TexCoord1'][c] for c in 'XY'] if v['TexCoord1'] else [0,0] for v in vs]);weights=np.zeros((len(vs),25));palette=sub['bone_indices']
                for n,v in enumerate(vs):
                    if mode=='Rigid':weights[n,palette[v['Indices']['b0']]]=1
                    elif mode=='None':assert len(palette)==1;weights[n,palette[0]]=1
                    elif mode=='Smooth':
                        for j in range(4):
                            if v['Weights'][f'w{j}']>0:weights[n,palette[v['Indices'][f'b{j}']]]+=v['Weights'][f'w{j}']
                    else:raise ValueError(mode)
                assert np.max(np.abs(weights.sum(1)-1))<1e-5
                color=[mat['MaterialColor']['DiffuseF'][c] for c in 'RGBA'];meshes.append((pos,normal,uv0,uv1,indices,color,mat,weights,mode,mapped[0]))
        def worlds(tracks,frame):
            all={}
            def bone(i):
                b=bones[i]
                if i not in all:
                    posed=matrix(b['local']) if b['Name'] not in tracks else retarget(b,refs[b['Name']],tracks[b['Name']],frame);all[i]=posed@(bone(b['ParentIndex']) if b['ParentIndex']>=0 else np.eye(4))
                return all[i]
            return {i:bone(i) for i in bones}
        bind=worlds({},0);error=max(np.abs(matrix(b['inverse_world'])@bind[i]-np.eye(4)).max() for i,b in bones.items());assert error<.002,(name,error)
        def posed(all):
            result=[]
            for pos,normal,uv0,uv1,indices,color,mat,weights,mode,tex in meshes:
                ts=np.stack([(matrix(bones[i]['inverse_world'])@all[i] if mode=='Smooth' else all[i])@mt for i in sorted(bones)]);trans=np.einsum('vb,bxy->vxy',weights,ts);pp=np.einsum('vi,vij->vj',pos,trans)[:,:3];nn=norm(np.einsum('vi,vij->vj',normal,np.linalg.inv(trans[:,:3,:3]).transpose(0,2,1)));result.append((pp,nn))
            return result
        bp=posed(bind);points=np.concatenate([p for p,_ in bp]);lo,hi=points.min(0),points.max(0);off=np.array([0,-lo[1]*scale,0]);geom=bytearray();draws=[];triangles=0
        count=sum(len(p) for p,_ in bp);first=posed(worlds(clips['idle'][0],0))
        for (pos0,normal0,uv0,uv1,indices,color,mat,weights,mode,tex),(pos,normal) in zip(meshes,first):
            vertex=np.concatenate([pos*scale+off,uv0,np.tile(color,(len(pos),1)),uv1,normal],axis=1).astype('<f4');assert vertex.shape[1]==14 and np.isfinite(vertex).all() and indices.max()<len(vertex)
            vo=len(geom);geom.extend(vertex.tobytes());io=len(geom);geom.extend(indices.tobytes());triangles+=len(indices)//3;blend=mat['FragmentOperation']['BlendMode']['symbol']=='Blend';draws.append(dict(material=mat['Name'],texture=tex,texture2='c02_skin',layered=True,vertex_stride=14,vertex_offset=vo,vertex_count=len(vertex),index_offset=io,index_count=len(indices),wrap_u=0,wrap_v=0,alpha_test_raw=[0 if blend else 1],blend=blend,cull='None'))
        motions={}
        for gait,(tracks,end,source) in clips.items():
            samples=bytearray();initial=None
            for frame in range(end+1):
                sample=np.concatenate([np.concatenate([pos*scale+off,n],axis=1) for pos,n in posed(worlds(tracks,frame))]).astype('<f4');assert sample.shape==(count,6) and np.isfinite(sample).all()
                if initial is None:initial=sample
                samples.extend(sample.tobytes())
            wrap_error=float(np.abs(sample-initial).max());assert wrap_error<.05,(name,gait,wrap_error)
            motions['npc_'+gait]={**write(out/(gait+'.bin'),bytes(samples)), 'vertex_count':count,'sample_count':end+1,'sample_stride_bytes':count*24,'samples_per_second':30,'source':source,'player_reference':refsource,'endpoint_error':wrap_error}
        model=dict(schema=2,id=f'g4.{name}',source_game='g4',source=modelsrc,texture_sources=tex_sources,source_world_scale=scale,geometry=write(out/'geometry.bin',bytes(geom)),textures=textures,draws=draws,**motions,bounds=[(lo*scale+off).tolist(),(hi*scale+off).tolist()],counts={'triangles':triangles,'bones':25,'meshes':len(meshes)},pose='G4 native character and default outfit; candidate original motion retargeted relative to native skeleton. No runtime animation binding claimed.',bind_inverse_error=float(error))
        (out/'model.json').write_text(json.dumps(model,indent=2)+'\n',encoding='utf8');print(name,triangles,'triangles',count,'vertices',sum(m['bytes'] for m in motions.values()),'motion bytes',flush=True)
if __name__=='__main__':main()
