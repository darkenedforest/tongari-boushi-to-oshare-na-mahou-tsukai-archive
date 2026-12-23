"""Package Game 3's actual hall, using its observed original placements.

No G4 mesh, texture, or fallback. Reads source checkout without writing to it.
Run in this separate game worktree: python game-runtime/research/package_g3_hall.py <online_checkout>.
"""
from pathlib import Path
from io import BytesIO
import argparse, hashlib, json, re, struct, sys
from PIL import Image

parser=argparse.ArgumentParser();parser.add_argument('online',type=Path);args=parser.parse_args()
online=args.online.resolve();root=Path(__file__).resolve().parents[1];repo=root.parent;out=root/'assets/scenes/gateway_hall'
sys.path.insert(0,str(online/'Engineering/Research'))
import probe_gateway_crosswalk  # sibling's qualified native-model decoder path
from probe_gateway_scene_assets import nested
from src.translator.nsbmd_to_gltf import parse_bmd0,parse_btx0,textures_from_btx

def sha(raw):return hashlib.sha256(raw).hexdigest()
def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
    return {'path':path.relative_to(root).as_posix(),'bytes':len(data),'sha256':sha(data)}

src=online/'Engineering/Source/g3/data/model/map/plane'
model_path=src/'model/plane.ofs';tex_path=src/'tex/tex0/Tplane.ofs';placement_path=online/'Checks/G3_Gateway_Placements.json'
models,_=parse_bmd0(nested(model_path.read_bytes(),[14,0]));decoded=textures_from_btx(parse_btx0(nested(tex_path.read_bytes(),[14])))
placements={r['model']:r['runtime_matrix_fx12'] for r in json.loads(placement_path.read_text(encoding='utf-8'))['states'][1]['models']}
assert len(models)==13 and set(m.name for m in models)==set(placements)
# The already-published original DS hall GLB has matching original palette-accurate
# images for the 25 main-hall materials, including both alpha-shadow textures.
# It is used only as a second decode of the same G3 source, never as new art.
glb_path=repo/'public/3d/environment/ryo_passage__a55c73f6.glb';glb=glb_path.read_bytes();n,kind=struct.unpack_from('<II',glb,12);assert kind==0x4e4f534a;doc=json.loads(glb[20:20+n]);blob_start=28+n
embedded={}
for mat in doc['materials']:
    extras=mat.get('extras',{});assert extras['texture_source'].endswith('/Tplane.ofs')
    ti=mat['pbrMetallicRoughness']['baseColorTexture']['index'];im=doc['images'][doc['textures'][ti]['source']];bv=doc['bufferViews'][im['bufferView']]
    pic=Image.open(BytesIO(glb[blob_start+bv.get('byteOffset',0):blob_start+bv.get('byteOffset',0)+bv['byteLength']])).convert('RGBA')
    embedded[(extras['texture'],extras.get('palette',''))]=pic

textures={};draws=[];geometry=bytearray();all_pos=[];source_models=[]
for model in models:
    # This optional upper-floor prop's visibility is source-unresolved; omit
    # rather than invent a placement (as the old prototype did).
    if model.name=='uma_ryu_denpo':continue
    matrix=placements[model.name];assert len(matrix)==12
    source_models.append({'model':model.name,'placement_fx12':matrix,'meshes':len(model.meshes)})
    for i,mesh in enumerate(model.meshes):
        if not mesh.positions or not mesh.triangles:continue
        mat=model.materials[model.mesh_to_material[i]];key=(mat.texture_name,mat.palette_name);name=re.sub(r'[^A-Za-z0-9_.-]','_',key[0]+'__'+key[1]);assert mat.texture_name
        if name not in textures:
            if key in embedded:pic=embedded[key];decode='original-ds archive palette'
            elif mat.texture_name in decoded:pic=decoded[mat.texture_name][0].convert('RGBA');decode='native BTX decoder'
            else:raise ValueError(f'Missing G3 texture, no fallback allowed: {key}')
            ref=write(out/'textures'/f'{name}.rgba',pic.tobytes());textures[name]={**ref,'width':pic.width,'height':pic.height,'source_game':'g3','source':str(tex_path.relative_to(online)),'entry':14,'decode':decode,'texture':key[0],'palette':key[1]}
        vo=len(geometry);assert len(mesh.positions)==len(mesh.texcoords)
        for j,(pos,uv) in enumerate(zip(mesh.positions,mesh.texcoords)):
            p=[sum(pos[a]*matrix[a*3+b]/4096 for a in range(3))+matrix[9+b]/4096 for b in range(3)];all_pos.append(p)
            lit=mesh.lit[j] if j<len(mesh.lit) else True;col=(255,255,255) if lit else mesh.colors[j]
            tint=[c/255 for c in col]+[mat.alpha/31]
            geometry.extend(struct.pack('<9f',*p,*uv,*tint))
        io=len(geometry)
        for tri in mesh.triangles:geometry.extend(struct.pack('<3I',*tri))
        transparent=mat.alpha<31 or mat.tex_format in (1,6)
        draws.append({'model':model.name,'mesh':mesh.name,'material':mat.name,'texture':name,'vertex_offset':vo,'vertex_count':len(mesh.positions),'index_offset':io,'index_count':len(mesh.triangles)*3,'wrap_u':3 if mat.repeat_s and mat.flip_s else 2 if mat.repeat_s else 0,'wrap_v':3 if mat.repeat_t and mat.flip_t else 2 if mat.repeat_t else 0,'blend':transparent,'alpha_test_raw':[1 if mat.color0_transparent and not transparent else 0],'cull':'None','source_tint':True})
asset={'schema':1,'id':'gateway_hall','source_game':'g3','source_unit':'scene.gateway_hall_world','source_scene':{'model_archive':str(model_path.relative_to(online)),'sha256':sha(model_path.read_bytes()),'members':[14,0],'texture_archive':str(tex_path.relative_to(online)),'texture_sha256':sha(tex_path.read_bytes()),'texture_member':14,'placements':str(placement_path.relative_to(online)),'placements_sha256':sha(placement_path.read_bytes())},'geometry':write(out/'geometry.bin',bytes(geometry)),'textures':textures,'draws':draws,'source_models':source_models,'counts':{'models':len(source_models),'draws':len(draws),'triangles':sum(d['index_count']//3 for d in draws),'textures':len(textures)},'bounds':[[min(v[i] for v in all_pos) for i in range(3)],[max(v[i] for v in all_pos) for i in range(3)]],'scope':'Game 3 original geometry and textures, original runtime instance placements. Scene lighting, native dynamic doors, and optional upper prop visibility still require visual verification. No G4 art.'}
write(out/'scene.json',json.dumps(asset,indent=2).encode('utf8'));print(json.dumps(asset['counts']))
