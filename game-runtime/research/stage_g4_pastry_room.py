"""Stage actual source-backed G4 pastry-room shell with native wallpaper and floor.
Original source furnishings and verified doorway placement are adapted to the private preview.
"""
from pathlib import Path
import argparse,json,hashlib,sys,subprocess
from PIL import Image
import numpy as np
from render_g4_startroom_inspection import source_room
from package_g4_player import matrix,local
R=Path(__file__).resolve().parents[1];OUT=R/'assets/scenes/mall_pastry';SRC=R/'assets/scenes/player_store_88'
WITNESSES={'r_wall00':('item_wall_tex.tarc','entry_0147','361b788ef7199bc612db1c44e091efe406fd04451eef95958996bdb9f97dd02a','d475ae4f0edffb4dbc689f049a61c1457b117bd460441db5984e9f545fe808ef',48538818),'r_floor00':('item_carpet_tex.tarc','entry_0114','89171f7111834a0e24f5d88b475e23febf50dbae9915318fee460fa4d569d2a4','6226f52315b46f27aed220962c0d95dd51318898cf35284743afd82f37ddb47c',48530498)}
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);a=p.parse_args();on=a.online.resolve();sys.path[:0]=[str(on/'Engineering/Research'),str(on/'Engineering/Convert')];from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
 from cgfx_bind_geometry import geometry
 from cgfx_animation_curves import CharacterAnimationCgfx
 sha=lambda b:hashlib.sha256(b).hexdigest();OUT.mkdir(exist_ok=True);work=R/'tests/recordings/g4-pastry-source';work.mkdir(exist_ok=True);s=json.loads((SRC/'scene.json').read_text(encoding='utf8'));assert s['source_models'][0]['model']=='sh_pc_s00' and s['source_models'][0]['source']['native']['sha256'];s['id']='scene.mall_pastry';s['source_game']='g4';s['work_in_progress']=True;s['scope']='Original G4 player-store shell, native wallpaper/floor and source furnishings with observed native room transforms; owner services pending.';s['source_texture_witnesses']={}
 for name,(archive,key,arsha,rawsha,base) in WITNESSES.items():
  raw,e=tbaf_members(G4/'model/item'/archive);assert sha(raw)==arsha;b=member(raw,e[key]);b=decompress_lz11(b) if b[0]==17 else b;assert sha(b)==rawsha;f=work/(name+'.bctex');f.write_bytes(b);j=work/(name+'.json');subprocess.run([str(on/'Checks/InspectCgfxTextures.exe'),str(f),str(j)],check=True,stdout=subprocess.DEVNULL);report=json.loads(j.read_text(encoding='utf-8-sig'));assert report['source_sha256']==rawsha;t=report['textures'][0];assert t['Name']==name
  im=Image.frombytes('RGBA',(t['Width'],t['Height']),Path(t['levels'][0]['decoded_path']).read_bytes(),'raw','BGRA');pixels=im.tobytes();dst=OUT/(name+'.rgba');dst.write_bytes(pixels);s['textures']['sh_pc_s00/'+name]=dict(path=dst.relative_to(R).as_posix(),sha256=sha(pixels),bytes=len(pixels),width=im.width,height=im.height);s['source_texture_witnesses'][name]=dict(archive=archive,entry=key,source_sha256=rawsha,original_state_memory_base=base,witness_count=5)
 # Native room source resource witnesses and rigid matrix positions (5–6 copies).
 # Model-to-position binding proposed from native camera and exact shape matching.
 specs=[
 ('furniture_B.tarc','entry_0345','ea154e5e52f4e77056af8d13346fc8f80197cdc982d0760e76360699051a50f6','kg_sh0_01',[2,.0049,1.5],0),
 ('furniture_C.tarc','entry_0031','241dc40a86e681b7ad09915b8711bb24f94acb7efc8ed6265aee73c9e19fa937','sh_tana00',[2,.0049,3.5],0),
 ('furniture_C.tarc','entry_0031','241dc40a86e681b7ad09915b8711bb24f94acb7efc8ed6265aee73c9e19fa937','sh_tana00',[4,.0049,3.5],0),
 ('furniture_A.tarc','entry_0387','48c8ac3260e7b534722dff0f53d0f4e0a01cda2255e438be00cde6065259a4dc','imrl04_15',[6,.0049,3.5],180),
 ('furniture_B.tarc','entry_0350','cd295fb81f48029184a13817aface9502061d8673443aa004004aebbf752781b','kg_sh0_06',[6.5,.4497,3.5],180),
 ('furniture_A.tarc','entry_0324','30a1ef67da443f111e1c414effb72928e633d4a75b6338b220d82335589aba23','impt01_02',[8.5,.0049,6.5],0)]
 c=json.loads((SRC/'collision.json').read_text(encoding='utf8'));c['scene']=1002;blob=bytearray((R/s['geometry']['path']).read_bytes());assert sha(blob)==s['geometry']['sha256'];s['source_furnishings']=[];archives={};decoded={}
 for archive,key,rawsha,name,origin,yaw in specs:
  if archive not in archives:archives[archive]=tbaf_members(G4/'model/item'/archive)
  raw,e=archives[archive];b=member(raw,e[key]);b=decompress_lz11(b) if b[0]==17 else b;assert sha(b)==rawsha
  if key+archive not in decoded:
   f=work/(archive.removesuffix('.tarc')+'_'+key+'.bcres');f.write_bytes(b);j=f.with_suffix('.json');subprocess.run([str(on/'Checks/InspectCgfx.exe'),str(f),str(j)],check=True,stdout=subprocess.DEVNULL);m=json.loads(j.read_text(encoding='utf-8-sig'));assert m['source_sha256']==rawsha and m['models'][0]['Name']==name;decoded[key+archive]=source_room(m,geometry)
  rot=np.array([[1,0,0],[0,1,0],[0,0,1]]) if yaw==0 else np.diag([-1,1,-1]);pts=[]
  for d in decoded[key+archive]:
   v=np.asarray(d['vertices'],dtype='<f4').copy();v[:,:3]=v[:,:3]@rot+np.asarray(origin);pts.append(v[:,:3]);pixels=np.rint(d['tex']*255).astype('uint8');h,w,_=pixels.shape;data=pixels.tobytes();hash=sha(data);tk='furnishing/'+hash
   if tk not in s['textures']:
    dest=OUT/(hash+'.rgba');dest.write_bytes(data);s['textures'][tk]=dict(path=dest.relative_to(R).as_posix(),sha256=hash,bytes=len(data),width=w,height=h)
   vo=len(blob);blob.extend(v.tobytes());ix=np.asarray(d['indices'],dtype='<u4');io=len(blob);blob.extend(ix.tobytes());s['draws'].append(dict(model=name,mesh=d['mesh_node'],material=d['name'],texture=tk,vertex_stride=9,vertex_offset=vo,vertex_count=len(v),index_offset=io,index_count=ix.size,wrap_u=d['wrap_u'],wrap_v=d['wrap_v'],blend=d['blend'],cull=d['cull'],alpha_test_raw=[int(d['alpha_test'])],source_tint=False))
  V=np.concatenate(pts);lo=V.min(0);hi=V.max(0);s['source_furnishings'].append(dict(model=name,source_sha256=rawsha,origin=origin,yaw=yaw,bounds=[lo.tolist(),hi.tolist()]))
  if origin[1]<.1:
   # Contact around actual source fixture footprint; tabletop props use parent contact.
   a0,b0=lo[[0,2]];a1,b1=hi[[0,2]];corners=[[float(a0),float(b0)],[float(a1),float(b0)],[float(a1),float(b1)],[float(a0),float(b1)]];c['edges'] += [dict(a=a,b=b,group=0) for a,b in zip(corners,corners[1:]+corners[:1])]
 # Source black cat's native stand at (5,0.0601,7). Keep contact around it
 # while interactions await the user's script approval.
 corners=[[4.75,6.75],[5.25,6.75],[5.25,7.25],[4.75,7.25]];c['edges'] += [dict(a=a,b=b,group=0) for a,b in zip(corners,corners[1:]+corners[:1])]
 dest=OUT/'geometry.bin';dest.write_bytes(blob);s['geometry']=dict(path=dest.relative_to(R).as_posix(),sha256=sha(blob),bytes=len(blob));(OUT/'scene.json').write_text(json.dumps(s,indent=2),encoding='utf8');(OUT/'collision.json').write_text(json.dumps(c,indent=2),encoding='utf8')
 # Original 15-frame open and close CANM, using the native baked bind and the
 # west storefront transform; original door leaf scales/translates along z.
 mall=R/'assets/scenes/shopping_mall';door=R/'tests/recordings/g4-mall-source-models/ShopDoor';b=(door/'ShopDoor.bcres').read_bytes();report=json.loads((door/'geometry-inspection.json').read_text(encoding='utf-8-sig'));m=report['models'][0];bone=m['bones'][0];cg=CharacterAnimationCgfx(b);anims={v['name']:cg.animation(v) for v in cg.dictionary(cg.ptr(32+9*8))};assert set(anims)=={'door_open','door_close'} and all(a['frame_endpoint']==15 for a in anims.values());W=np.eye(4);W[:3,:3]=[[0,0,-1],[0,1,0],[1,0,0]];W[3,:3]=[-12,0,-8.5];bind=matrix(bone['local']);poses=[]
 for name in ('door_open','door_close'):
  track=anims[name]['tracks'][0];assert track['name']=='door'
  for i in range(31):poses.append((np.linalg.inv(W)@np.linalg.inv(bind)@local(bone,track,i/2)@W).reshape(-1).tolist())
 assert np.max(np.abs(np.array(poses[0]).reshape(4,4)-np.eye(4)))<1e-4 and np.max(np.abs(np.array(poses[-1]).reshape(4,4)-np.eye(4)))<1e-4
 (mall/'pastry_door_motion.json').write_text(json.dumps(dict(source_sha256=sha(b),source_frame_endpoint=15,samples=poses),indent=2),encoding='utf8');m=json.loads((mall/'scene.json').read_text(encoding='utf8'));blob=(R/m['geometry']['path']).read_bytes();matched=0
 for d in m['draws']:
  if d.get('source_model')!='ShopDoor':continue
  v=np.frombuffer(blob,'<f4',count=d['vertex_count']*9,offset=d['vertex_offset']).reshape(-1,9)[:,:3];
  if abs(v[:,0].mean()+12)<.3 and abs(v[:,2].mean()+8.5)<.1:d['pastry_door']=True;matched+=1
 assert matched==1;(mall/'scene.json').write_text(json.dumps(m,indent=2),encoding='utf8')
 # Register the authentic first west Patisserie storefront/room and both fades.
 cat=R/'assets/world/town_scenes.json';catalog=json.loads(cat.read_text(encoding='utf8'));catalog['scenes']=[r for r in catalog['scenes'] if r['id']!=1002];catalog['scenes'].append(dict(id=1002,name='mall_pastry',asset='assets/scenes/mall_pastry/scene.json',collision='assets/scenes/mall_pastry/collision.json',bounds=c['bounds'],camera_bounds=[0,10,0,12],spawn=[5,0,8.5],objects=[],work_in_progress=True));cat.write_text(json.dumps(catalog,indent=2),encoding='utf8')
 n=R/'assets/world/npcs.json';reg=json.loads(n.read_text(encoding='utf8'));reg['actors']=[r for r in reg['actors'] if not r['id'].startswith('mall_pastry.clerk.')];reg['actors'].append(dict(id='mall_pastry.clerk.npc2018',scene=1002,model='assets/characters/residents/npc2018/model.json',position=[5,0,7],heading=0,ambient_only=True,source_record='native-mall-pastry7.state source NPC2018 PurrTimer, verified original NpcData, and native 5,0.0601,7 transform'));n.write_text(json.dumps(reg,indent=2),encoding='utf8')
 p=R/'assets/world/town_routes.json';rr=json.loads(p.read_text(encoding='utf8'));rr['routes']=[r for r in rr['routes'] if r['id'] not in ('mall_to_pastry','pastry_to_mall')]
 def stage(scene,duration,points,gait=1,**extra):return dict(scene=scene,duration=duration,points=points,gait=gait,**extra)
 rr['routes'] += [dict(id='mall_to_pastry',**{'from':1001,'to':1002},mode='interact',rect=[-11.5,-10.0,-9.65,-7.35],level=[-.2,.3],spawn=[5,0,8.5],door_bounds=dict(min=[-12.14,0,-9.5],max=[-12.13,2.47,-7.5],model='ShopDoor'),checkpoint_before=[-10.5,0,-8.5],stages=[stage(1001,.28,[[0,-10.5,0,-8.5],[.28,-10.8,0,-8.5]],dynamic_start=True,heading=-1.5707963),stage(1001,.5,[[0,-10.8,0,-8.5]],gait=0,heading=-1.5707963,pastry_door_frames=[0,30]),stage(1001,.4,[[0,-10.8,0,-8.5],[.4,-11.7,0,-8.5]],heading=-1.5707963,pastry_door_frames=[30,30],fade=[0,1]),stage(1002,.55,[[0,5,0,9.1],[.55,5,0,8.5]],heading=3.14159265,fade=[1,0])]),dict(id='pastry_to_mall',**{'from':1002,'to':1001},mode='walk_down',rect=[3.65,6.35,9.2,11.1],level=[-.2,.3],spawn=[-10.45,0,-8.5],checkpoint_before=[5,0,8.5],stages=[stage(1002,.38,[[0,5,0,9.2],[.38,5,0,10.2]],dynamic_start=True,heading=0,fade=[0,1]),stage(1001,.55,[[0,-11.7,0,-8.5],[.55,-10.45,0,-8.5]],heading=1.5707963,pastry_door_frames=[30,30],fade=[1,0]),stage(1001,.5,[[0,-10.45,0,-8.5]],gait=0,heading=1.5707963,pastry_door_frames=[31,61])])];# Orbit into the recovered native side view while travel locks normal input.
 for route in rr['routes']:
  if route['id']=='mall_to_pastry':
   a=route['stages'][0];a['duration']=.55;a['points'][-1][0]=.55;a['camera']=[[0,0,1.5,8,0,-.04,-1],[.275,5.66,1.5,5.66,-.707,-.02,-.707],[.55,8,1.5,0,-1,0,0]]
   for st in route['stages'][1:3]:st['camera']=[[0,8,1.5,0,-1,0,0]]
  if route['id']=='pastry_to_mall':
   route['stages'][1]['camera']=[[0,8,1.5,0,-1,0,0]];a=route['stages'][2];a['camera']=[[0,8,1.5,0,-1,0,0],[.25,5.66,1.5,5.66,-.707,-.02,-.707],[.5,0,1.5,8,0,-.04,-1]]
 p.write_text(json.dumps(rr,indent=2),encoding='utf8');print('Staged six native fixtures, cat, exact 15-frame shop door and private two-way room access')
if __name__=='__main__':main()
