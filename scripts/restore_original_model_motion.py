"""Restore rigid DS skinning for models that have a singular native bind transform.

Each vertex in these models is weighted to exactly one native matrix. Emitting
that vertex in bone-local space with an identity inverse-bind matrix reproduces
the DS transform at every animation frame, including a zero-scale rest pose.
"""
import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import struct
import time
from urllib.parse import unquote, urlsplit
from urllib.request import Request, urlopen

from original_ds_resources import open_retail
from repair_original_model_bindings import Resources, MIRROR, original_path
from src.translator import nsbmd_to_gltf as nitro

SITE = Path(__file__).resolve().parents[1]
IDENTITY = struct.pack('<16f',1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1)


def glb(data):
    size = struct.unpack_from('<I',data,12)[0]
    return json.loads(data[20:20+size]), bytearray(data[28+size:])


def encode(doc, binary):
    doc['buffers'][0]['byteLength'] = len(binary)
    js = json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode('utf8')
    js += b' ' * (-len(js)%4)
    binary += b'\0' * (-len(binary)%4)
    return (struct.pack('<4sII',b'glTF',2,28+len(js)+len(binary))+
            struct.pack('<I4s',len(js),b'JSON')+js+struct.pack('<I4s',len(binary),b'BIN\0')+binary)


def accessor(doc, index, ctype, fmt):
    a=doc['accessors'][index];v=doc['bufferViews'][a['bufferView']]
    assert a['componentType']==ctype and a['type']==fmt and not v.get('byteStride')
    return a, v.get('byteOffset',0)+a.get('byteOffset',0)


def restore_vertices(doc,binary,model):
    slots={}
    nitro._interpret_sbc(model.sbc,{}, {}, {},slots)
    already_local=doc['asset'].get('extras',{}).get('dsRigidBoneLocal',False)
    primitives=iter(doc['meshes'][0]['primitives'])
    assert [doc['nodes'][j]['name'] for j in doc['skins'][0]['joints']] == [b.name for b in model.bones]
    worlds=nitro._compute_bone_world_matrices(model.bones)
    for i, mesh in enumerate(model.meshes):
        if not mesh.positions or not mesh.triangles:continue
        local=nitro.Mesh(mesh.name,mesh.cmd_data);bone=model.mesh_to_matrix.get(i,0)
        if not 0<=bone<len(model.bones):bone=0
        mat=model.mesh_to_material.get(i,-1);material=model.materials[mat] if 0<=mat<len(model.materials) else None
        nitro.GEInterpreter(local,model.up_scale,[],bone,slots.get(i),material.tex_w if material else 8,material.tex_h if material else 8).run(mesh.cmd_data)
        prim=next(primitives);attrs=prim['attributes']
        prim.setdefault('extras',{})['native_shape']=mesh.name
        a,p=accessor(doc,attrs['POSITION'],5126,'VEC3')
        j,jp=accessor(doc,attrs['JOINTS_0'],5121,'VEC4');w,wp=accessor(doc,attrs['WEIGHTS_0'],5121,'VEC4')
        assert a['count']==len(local.positions)==len(local.matrix_ids)==j['count']==w['count']
        assert local.triangles==mesh.triangles and local.matrix_ids==mesh.matrix_ids
        for k,(xyz,joint) in enumerate(zip(local.positions,local.matrix_ids)):
            orig=struct.unpack_from('<3f',binary,p+12*k)
            assert max(abs(l-r) for l,r in zip(orig,xyz if already_local else mesh.positions[k])) < 0.0001
            assert binary[jp+4*k]==joint and binary[wp+4*k:wp+4*k+4]==b'\xff\0\0\0'
            mat=worlds[joint]
            calculated=[sum(mat[4*row+c]*xyz[c] for c in range(3))+mat[4*row+3] for row in range(3)]
            assert max(abs(l-r) for l,r in zip(calculated,mesh.positions[k])) < 0.0001
            struct.pack_into('<3f',binary,p+12*k,*xyz)
        a['min']=[min(col) for col in zip(*local.positions)]
        a['max']=[max(col) for col in zip(*local.positions)]
    assert next(primitives,None) is None
    skin=doc['skins'][0];a,p=accessor(doc,skin['inverseBindMatrices'],5126,'MAT4')
    assert a['count']==len(model.bones)
    binary[p:p+64*a['count']] = IDENTITY*a['count']
    doc['asset'].setdefault('extras',{})['dsRigidBoneLocal']=True


def add_motion(target, binary, data):
    motion,raw=glb(data)
    assert len(motion['animations'])==1 and len(motion['buffers'])==1
    index={target['nodes'][j]['name']:j for j in target['skins'][0]['joints']}
    assert len(index)==len(target['skins'][0]['joints'])==len(motion['nodes'])
    assert set(index)=={node['name'] for node in motion['nodes']}
    byname=lambda names,indices:{names[i]['name'] for i in indices}
    for node in motion['nodes']:
        dest=target['nodes'][index[node['name']]]
        assert byname(target['nodes'],dest.get('children',[]))==byname(motion['nodes'],node.get('children',[]))
    clip=deepcopy(motion['animations'][0]);offset=len(binary);assert offset%4==0
    view_offset=len(target['bufferViews']);accessor_offset=len(target['accessors'])
    for view in motion['bufferViews']:
        assert view['buffer']==0
        target['bufferViews'].append({**view,'byteOffset':offset+view.get('byteOffset',0)})
    for a in motion['accessors']:
        target['accessors'].append({**a,'bufferView':a['bufferView']+view_offset})
    for sampler in clip['samplers']:
        sampler['input']+=accessor_offset;sampler['output']+=accessor_offset
    for c in clip['channels']:
        name=motion['nodes'][c['target']['node']]['name'];c['target']['node']=index[name]
    target.setdefault('animations',[]).append(clip)
    binary.extend(raw)
    return clip['name']


def motion_bytes(ref, pack_dir):
    name=unquote(urlsplit(ref['url']).path).split('/')[-1]
    if pack_dir:
        with (pack_dir/name).open('rb')as f:
            f.seek(ref['offset']);raw=f.read(ref['length'])
    else:
        end=ref['offset']+ref['length']-1
        with urlopen(Request(ref['url'],headers={'Range':f"bytes={ref['offset']}-{end}"}),timeout=45) as r:
            if r.status!=206:raise ValueError('Motion pack did not serve the requested byte range')
            raw=r.read()
    assert len(raw)==ref['length'] and sha256(raw).hexdigest()==ref['sha256']
    return raw


def restore(rom, report, pairs, pack_dir, destination):
    index={r['id']:r for r in json.loads((MIRROR/'_INDEX_v2.json').read_bytes())['models']}
    results={}
    with open_retail(rom)as(game,files):
        reader=Resources(game,files)
        for ident,thumb in report.items():
            row=index[ident];path,*members=original_path(row['qpath']).split('#')
            f=Path('3d')/thumb['category']/(ident+'.glb');old=(SITE/'public'/f).read_bytes();doc,binary=glb(old)
            if not any(0 in n.get('scale',[1,1,1]) for n in doc['nodes']):
                results[ident]=dict(status='transparent_material',source=original_path(row['qpath']));continue
            models,_=reader.model(path,tuple(map(int,members)));model=models[0]
            assert model.name==doc['meshes'][0]['name'] or model.name==row['name']
            restore_vertices(doc,binary,model)
            motions=[]
            for spec in pairs.get(ident,[]):
                digest=spec['animation']['sha256']
                known=doc['asset']['extras'].setdefault('nativeMotionSources',{})
                if digest in known:clip=known[digest]
                else:
                    clip=add_motion(doc,binary,motion_bytes(spec['animation'],pack_dir));known[digest]=clip
                motions.append({'id':spec['id'],'clip':clip,'frames':spec['frames']})
            out=destination/f;out.parent.mkdir(parents=True,exist_ok=True);encoded=encode(doc,binary)
            if not out.exists() or out.read_bytes()!=encoded:out.write_bytes(encoded)
            results[ident]=dict(status='native_motion' if motions else 'hidden_rest_pose',source=original_path(row['qpath']),motions=motions)
    return results

def restore_archive(rom, pack_dir=None):
    """Apply the checked-in native frame recipes after the ordinary model export."""
    from render_original_model_previews import render_previews
    poses=json.loads((SITE/'public/data/3d-pose-previews.json').read_bytes())['models']
    pairs={ident:row.get('motions',[]) for ident,row in poses.items()}
    restore(rom,poses,pairs,pack_dir,SITE/'public')
    render_previews(poses)
    path=SITE/'public/data/3d-manifest.json'
    manifest=json.loads(path.read_bytes())
    changed=False
    for model in manifest['models']:
        pose=poses.get(model['id'])
        if not pose:continue
        display={k:pose[k] for k in ('status','clip','time','frame','shape','direction','crop','untextured') if k in pose}
        size=max(1,round((SITE/'public/3d'/model['c']/(model['id']+'.glb')).stat().st_size/1024))
        if model.get('pose')!=display or model.get('kb')!=size:
            model['pose']=display
            model['kb']=size
            changed=True
    if changed:
        manifest['version']=str(int(time.time()))
        path.write_text(json.dumps(manifest,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    return poses


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rom',type=Path)
    parser.add_argument('--pack-dir',type=Path)
    args=parser.parse_args()
    poses=restore_archive(args.rom,args.pack_dir)
    print(Counter(v['status'] for v in poses.values()))
