"""Package original G4 staff models, preserving authored bind pose, texture layers and source IDs.
The source town positions/collision are inherited; match existing actor height in that space.
No generated graphics. Native skeletal animation remains a separate qualification step.
"""
from pathlib import Path
import argparse, hashlib, json, subprocess, sys
import numpy as np
from PIL import Image

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('online',type=Path)
    args=parser.parse_args()
    online=args.online.resolve()
    root=Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(online/'Engineering/Research'))
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
    archive=G4/'model/char/npc_model_base.tarc'
    raw,entries=tbaf_members(archive)
    work=root/'tests/recordings/g4-npc-conversion'
    work.mkdir(parents=True,exist_ok=True)
    def sha(data):return hashlib.sha256(data).hexdigest()
    def write(path,data):
        path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
        return dict(path=path.relative_to(root).as_posix(),sha256=sha(data),bytes=len(data))
    def matrix(v):return np.array([[v[f'M{r}{c}'] for c in range(1,5)] for r in range(1,5)],float)
    def norm(n):return n/np.maximum(np.linalg.norm(n,axis=-1,keepdims=True),1e-12)
    roster=json.loads((online/'assets/world/npcs.json').read_text(encoding='utf8'))['actors']
    seen=set()
    for actor in roster:
        if actor['model'] in seen:continue
        seen.add(actor['model']);id=int(actor['id'][-4:]);name=f'npc{id}';prefix=Path(actor['model']).parent
        ds=json.loads((online/actor['model']).read_text(encoding='utf8'))
        data=member(raw,entries[name+'.bcmdl'])
        data=decompress_lz11(data) if data[0]==0x11 else data
        p=work/name;p.mkdir(exist_ok=True)
        src=p/'native.bcres';src.write_bytes(data);inspection=p/'native.json'
        subprocess.run([str(online/'Checks/InspectCgfx.exe'),str(src),str(inspection)],check=True,stdout=subprocess.DEVNULL)
        report=json.loads(inspection.read_text(encoding='utf-8-sig'));assert report['source_sha256']==sha(data)
        m=report['models'][0];assert m['Name']==name
        bones={b['Index']:b for b in m['bones']};worlds={}
        def world(i):
            if i not in worlds:
                b=bones[i];worlds[i]=matrix(b['local'])@(world(b['ParentIndex']) if b['ParentIndex']>=0 else np.eye(4))
            return worlds[i]
        error=max(np.abs(matrix(b['inverse_world'])@world(i)-np.eye(4)).max() for i,b in bones.items())
        assert error<.002,(name,error)
        textures={}
        for t in report['textures']:
            pic=Image.frombytes('RGBA',(t['Width'],t['Height']),Path(t['decoded_path']).read_bytes(),'raw','BGRA')
            textures[t['Name']]={**write(root/prefix/'g4_textures'/f"{t['Name']}.rgba",pic.tobytes()),'width':pic.width,'height':pic.height,'source_sha256':t['native_sha256']}
        meshes=[];mt=matrix(m['transform']['local'])
        for mesh in m['meshes']:
            mat=m['materials'][mesh['MaterialId']];vs=mesh['decoded_interleaved_vertices']
            mapped=[x['TextureReference']['ReferenceName'] for x in mat['TextureMappers'] if x and x.get('TextureReference')]
            assert mapped[:2]==['c00_face00','c02_skin'],(name,mat['Name'],mapped)
            assert mat['FragmentShader']['TextureEnvironments'][0]['RawCommands'][::2][:2]==[4391732,768],(name,mat['Name'])
            for sub in mesh['submeshes']:
                mode=sub['skinning']['symbol'];indices=[i for f in sub['faces'] for i in f['indices']]
                assert all(f['mode']['symbol']=='Triangles' for f in sub['faces'])
                pos=[];normal=[];uv0=[];uv1=[]
                for v in vs:
                    transform=mt
                    if mode=='Rigid':transform=world(sub['bone_indices'][v['Indices']['b0']])@mt
                    elif mode=='None' and len(sub['bone_indices'])==1:transform=world(sub['bone_indices'][0])@mt
                    elif mode not in ('Smooth','None'):raise ValueError(mode)
                    pos.append((np.array([v['Position'][c] for c in 'XYZ']+[1])@transform)[:3])
                    normal.append(np.array([v['Normal'][c] for c in 'XYZ'])@np.linalg.inv(transform[:3,:3]).T)
                    uv0.append([v['TexCoord0'][c] for c in 'XY'] if v['TexCoord0'] else [0,0]);uv1.append([v['TexCoord1'][c] for c in 'XY'] if v['TexCoord1'] else [0,0])
                pos=np.array(pos);normal=norm(np.array(normal));indices=np.array(indices,dtype='<u4')
                color=[mat['MaterialColor']['DiffuseF'][c] for c in 'RGBA']
                meshes.append((pos,normal,np.array(uv0),np.array(uv1),indices,color,mat))
        points=np.concatenate([row[0] for row in meshes]);lo,hi=points.min(0),points.max(0)
        old_lo,old_hi=np.array(ds['bounds'])
        scale=(old_hi[1]-old_lo[1])/(hi[1]-lo[1])
        off=np.array([0,old_lo[1]-lo[1]*scale,0])
        geom=bytearray();draws=[];triangles=0
        for pos,normal,uv0,uv1,indices,color,mat in meshes:
            vertex=np.concatenate([pos*scale+off,uv0,np.tile(color,(len(pos),1)),uv1,normal],axis=1).astype('<f4')
            assert vertex.shape[1]==14 and np.isfinite(vertex).all() and indices.max()<len(vertex)
            vo=len(geom);geom.extend(vertex.tobytes());io=len(geom);geom.extend(indices.tobytes());triangles+=len(indices)//3
            blend=mat['FragmentOperation']['BlendMode']['symbol']=='Blend'
            draws.append(dict(material=mat['Name'],texture='c00_face00',texture2='c02_skin',layered=True,
                vertex_stride=14,vertex_offset=vo,vertex_count=len(vertex),index_offset=io,index_count=len(indices),
                wrap_u=2,wrap_v=2,alpha_test_raw=[0 if blend else 1],blend=blend,cull='None'))
        ref=write(root/prefix/'g4_geometry.bin',bytes(geom))
        model=dict(schema=2,id=f'g4.{name}',source_unit=ds['source_unit'],source_game='g4',source={'path':archive.relative_to(online).as_posix(),'sha256':sha(raw),'member':name+'.bcmdl','member_decoded_sha256':sha(data)},geometry=ref,textures=textures,draws=draws,position=ds['position'],bounds=[(lo*scale+off).tolist(),(hi*scale+off).tolist()],counts={'triangles':triangles,'bones':len(bones),'meshes':len(meshes)},scale_to_existing_actor_height=float(scale),pose='Original bind pose. No claim of native animation or full CGFX shader equivalence.',bind_inverse_error=float(error))
        (root/prefix/'model.json').write_text(json.dumps(model,indent=2)+'\n',encoding='utf8')
        print(name,triangles,'triangles',len(bones),'bones',flush=True)
if __name__=='__main__':main()
