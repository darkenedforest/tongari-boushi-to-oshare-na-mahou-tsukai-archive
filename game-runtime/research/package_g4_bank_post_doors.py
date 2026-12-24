"""Bake original G4 bank and post office 50-frame door animations at corrected origins."""
from pathlib import Path
import argparse,json,hashlib,sys
import numpy as np
from package_g4_player import local,matrix
ROOT=Path(__file__).resolve().parents[1];AREA=ROOT/'assets/scenes/dorm_exterior'
def main():
 p=argparse.ArgumentParser();p.add_argument('online',type=Path);a=p.parse_args();on=a.online.resolve();sys.path[:0]=[str(on/'Engineering/Research'),str(on/'Engineering/Convert')]
 from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
 from cgfx_animation_curves import CharacterAnimationCgfx
 sha=lambda b:hashlib.sha256(b).hexdigest();raw,e=tbaf_members(G4/'model/map/object/season/map_field_object_anime.tarc');b=member(raw,e['anime.bcres']);b=decompress_lz11(b) if b[0]==17 else b;c=CharacterAnimationCgfx(b);rows=c.dictionary(c.ptr(32+9*8));scene=json.loads((AREA/'scene.json').read_text(encoding='utf8'));assert 'g4_bank_post_native_grid' in scene
 result={'source_archive_sha256':sha(raw),'member_sha256':sha(b),'source_frame_endpoint':50,'doors':[]}
 for name,mesh in [('shop_bank','door05'),('shop_post','door08_09')]:
  anim=c.animation(next(x for x in rows if x['name']==name));assert anim['frame_endpoint']==50 and len(anim['tracks'])==1;track=anim['tracks'][0];assert track['name']==mesh
  mpath=on/f'Checks/G4_Exterior_{name}.json';m=json.loads(mpath.read_text(encoding='utf-8-sig'))['models'][0];bone=next(v for v in m['bones'] if v['Name']==mesh);assert bone['ParentIndex']==0
  meshes=[v for v in m['meshes'] if v['MeshNodeName']==mesh];assert meshes and all(q['skinning']['symbol']=='None' and q['bone_indices']==[bone['Index']] for v in meshes for q in v['submeshes'])
  origin=next(x['origin'] for x in scene['object_instances'] if x['model']==name);tr=np.eye(4);tr[3,:3]=origin;parent=matrix(m['bones'][0]['local']);model=matrix(m['transform']['local']);bind=matrix(bone['local'])@parent@model;assert np.max(np.abs(local(bone,track,0)@parent@model-bind))<1e-5
  poses=[(np.linalg.inv(tr)@np.linalg.inv(bind)@local(bone,track,i/2)@parent@model@tr).reshape(-1).tolist() for i in range(101)];assert np.max(np.abs(np.array(poses[-1]).reshape(4,4)-np.eye(4)))<1e-5
  result['doors'].append({'model':name,'mesh':mesh,'origin':origin,'inspection_sha256':sha(mpath.read_bytes()),'matrices':poses})
 (AREA/'bank_post_door_motion.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8');print('Original bank/post doors: 101 half-frame transforms each; source binds verified.')
if __name__=='__main__':main()
