"""Decode the original G4 shop_magic door_05 skeletal Y-rotation curve and bake
world-space affine transforms on the already source-packaged magic shop instance."""
from pathlib import Path
import argparse,hashlib,json,math,sys
import numpy as np

def main():
    ap=argparse.ArgumentParser();ap.add_argument('online',type=Path);args=ap.parse_args()
    online=args.online.resolve();root=Path(__file__).resolve().parents[1]
    sys.path[:0]=[str(online/'Engineering/Research'),str(online/'Engineering/Convert')]
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
    from cgfx_animation_curves import CharacterAnimationCgfx
    sha=lambda b:hashlib.sha256(b).hexdigest()
    archive=G4/'model/map/object/season/map_field_object_anime.tarc'
    raw,entries=tbaf_members(archive);stored=member(raw,entries['anime.bcres']);data=decompress_lz11(stored) if stored[0]==17 else stored
    c=CharacterAnimationCgfx(data);rows=c.dictionary(c.ptr(32+9*8))
    a=c.animation(next(x for x in rows if x['name']=='shop_magic'))
    assert a['frame_endpoint']==74 and len(a['tracks'])==1 and a['tracks'][0]['name']=='door_05'
    track=next(x for x in a['tracks'][0]['components'] if x['channel']=='ry')
    assert track['quantization']=='UnifiedHermite96' and not track['is_linear_bit']
    keys=track['keys'];assert len(keys)==9 and keys[-1]['frame']==74
    def curve(f):
        if f<=keys[0]['frame']:return keys[0]['value']
        if f>=keys[-1]['frame']:return keys[-1]['value']
        left,right=next((k,v) for k,v in zip(keys,keys[1:]) if k['frame']<=f<=v['frame'])
        dt=right['frame']-left['frame'];t=(f-left['frame'])/dt
        return (2*t**3-3*t*t+1)*left['value']+(t**3-2*t*t+t)*dt*left['source_out_slope']+(-2*t**3+3*t*t)*right['value']+(t**3-t*t)*dt*right['source_in_slope']
    mpath=online/'Checks/G4_Exterior_shop_magic.json';m=json.loads(mpath.read_text(encoding='utf-8-sig'))['models'][0]
    mat=lambda v:np.array([[v[f'M{i}{j}'] for j in range(1,5)] for i in range(1,5)],float)
    b=m['bones'][2];assert b['Name']=='door_05' and b['ParentIndex']==0
    parent=mat(m['bones'][0]['local']);model=mat(m['transform']['local'])
    def pose(ry):
        ax,az=b['rotation']['X'],b['rotation']['Z'];cx,sx=math.cos(ax),math.sin(ax);cy,sy=math.cos(ry),math.sin(ry);cz,sz=math.cos(az),math.sin(az)
        rx=np.array([[1,0,0,0],[0,cx,sx,0],[0,-sx,cx,0],[0,0,0,1]])
        y=np.array([[cy,0,-sy,0],[0,1,0,0],[sy,0,cy,0],[0,0,0,1]])
        rz=np.array([[cz,sz,0,0],[-sz,cz,0,0],[0,0,1,0],[0,0,0,1]])
        scale=np.diag([b['scale'][k] for k in 'XYZ']+[1.]);result=scale@rx@y@rz
        result[3,:3]=[b['translation'][k] for k in 'XYZ']
        return result
    native_bind=mat(b['local'])
    assert np.max(np.abs(pose(0)-native_bind))<1e-5
    mesh,=[v for v in m['meshes'] if v['MeshNodeName']=='door_05']
    assert all(s['skinning']['symbol']=='None' and s['bone_indices']==[2] for s in mesh['submeshes'])
    assert curve(22)>1.35 and curve(34)>1.27 and abs(curve(61))<1e-6
    scene=json.loads((root/'assets/scenes/dorm_exterior/scene.json').read_text(encoding='utf8'))
    matches=[x for x in scene['object_instances'] if x['model']=='shop_magic'];assert len(matches)==1 and matches[0]['yaw']==0
    origin=matches[0]['origin']
    tr=np.eye(4);tr[3,:3]=origin
    bind=native_bind@parent@model
    matrices=[]
    for i in range(149):
        current=pose(curve(i/2))@parent@model
        delta=np.linalg.inv(tr)@np.linalg.inv(bind)@current@tr
        matrices.append(delta.reshape(-1).tolist())
    assert np.max(np.abs(np.array(matrices[0]).reshape(4,4)-np.eye(4)))<1e-5
    assert np.max(np.abs(np.array(matrices[-1]).reshape(4,4)-np.eye(4)))<1e-5
    out=dict(source=archive.relative_to(online).as_posix(),archive_sha256=sha(raw),member_sha256=sha(data),animation='shop_magic',bone='door_05',model_inspection_sha256=sha(mpath.read_bytes()),origin=origin,source_frame_endpoint=74,frames_per_sample=.5,source_key_count=len(keys),matrices=matrices,scope='Original authoring curve; native event timing adapted to existing browser travel stages.')
    (root/'assets/scenes/dorm_exterior/magic_door_motion.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf8')
    print('Source magic-shop-door motion:',len(matrices),'half-frame samples;',len(keys),'native keys; bind matrices match')
if __name__=='__main__':main()
