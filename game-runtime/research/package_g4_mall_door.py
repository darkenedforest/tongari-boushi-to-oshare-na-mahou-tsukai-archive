"""Decode original G4 mall CANM's segmented 105-frame double-leaf rotation."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse,hashlib,json,sys,subprocess,math,struct
import numpy as np
from package_g4_player import matrix
R=Path(__file__).resolve().parents[1];AREA=R/'assets/scenes/dorm_exterior'
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);a=p.parse_args();on=a.online.resolve();sys.path[:0]=[str(on/'Engineering/Research'),str(on/'Engineering/Convert')]
 from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
 from cgfx_animation_curves import CharacterAnimationCgfx
 sha=lambda b:hashlib.sha256(b).hexdigest();r,e=tbaf_members(G4/'model/map/object/season/map_field_object_anime.tarc');v=member(r,e['anime.bcres']);v=decompress_lz11(v) if v[0]==17 else v;c=CharacterAnimationCgfx(v);o=next(x['object_offset'] for x in c.dictionary(c.ptr(32+9*8)) if x['name']=='shopping_mall_out');assert c.f(o+20)==105 and c.u(o+24)==2
 mr,me=tbaf_members(G4/'model/map/object/season/map_field_object_model.tarc');mraw=member(mr,me['shopping_mall_out.bcmdl']);mraw=decompress_lz11(mraw) if mraw[0]==17 else mraw;assert sha(mraw)=='fb64a6fc66aeb68450ad44062069470b946e566d16bec685df8acaa594aa782d'
 with TemporaryDirectory(prefix='g4-mall-door-') as d:
  f=Path(d)/'m.bcmdl';f.write_bytes(mraw);rep=Path(d)/'m.json';subprocess.run([str(on/'Checks/InspectCgfx.exe'),str(f),str(rep)],check=True,stdout=subprocess.DEVNULL);m=json.loads(rep.read_text(encoding='utf-8-sig'))['models'][0]
 result=dict(source_animation_sha256=sha(v),source_archive_sha256=sha(r),source_model_sha256=sha(mraw),source_frame_endpoint=105,leaves={});origin=[75.5,3,6.5];tr=np.eye(4);tr[3,:3]=origin
 for t in c.dictionary(c.ptr(o+28)):
  name=t['name'];assert name in ('L_1','R_1');at=t['object_offset'];assert c.u(at)==0x3ef0000 and c.u(at+8)==5;q=c.ptr(at+12+4*4);assert c.f(q)==0 and c.f(q+4)==105 and c.u(q+12)==0 and c.u(q+16)==3
  segments=[]
  for j in range(3):
   seg=c.ptr(q+20+4*j);start,end=c.f(seg),c.f(seg+4);fmt,n=c.u(seg+8),c.u(seg+12);scale,offset,frame_scale=c.f(seg+20),c.f(seg+24),c.f(seg+28);keys=[];assert ((fmt,n)==(168,3) and j!=1) or ((fmt,n)==(228,2) and j==1 and scale==0)
   for i in range(n):
    word=c.u(seg+32+4*i);frame=word&255;value=(word>>8)&4095;slope=word>>20;slope-=4096 if slope>=2048 else 0;assert slope==0;keys.append([start+frame*frame_scale,value*scale+offset]);
   assert keys[0][0]==start and keys[-1][0]==end;assert all(x[0]<=y[0] for x,y in zip(keys,keys[1:]));segments.append(dict(start=start,end=end,format=fmt,keys=keys,raw=c.raw(seg,32+4*n).hex()))
  def angle(frame):
   s=next(s for s in segments if frame<=s['end']);keys=s['keys'];
   if frame<=keys[0][0]:return keys[0][1]
   for a,b in zip(keys,keys[1:]):
    if a[0]<frame<=b[0]:
     u=(frame-a[0])/(b[0]-a[0]);return a[1]+(b[1]-a[1])*(u if s['format']==228 else u*u*(3-2*u))
   return keys[-1][1]
  bone=next(x for x in m['bones'] if x['Name']==name);assert bone['ParentIndex']==1;assert all(x['skinning']['symbol']=='None' and x['bone_indices']==[bone['Index']] for d in m['meshes'] if d['MeshNodeName']==name for x in d['submeshes']);parent=matrix(m['bones'][1]['local'])@matrix(m['bones'][0]['local'])@matrix(m['transform']['local']);bind=matrix(bone['local'])@parent
  def pose(ry):
   co,si=math.cos(ry),math.sin(ry);local=np.diag([bone['scale'][k] for k in 'XYZ']+[1.])@np.array([[co,0,-si,0],[0,1,0,0],[si,0,co,0],[0,0,0,1]]);local[3,:3]=[bone['translation'][k] for k in 'XYZ'];return local@parent
  assert np.max(np.abs(pose(0)-bind))<1e-5;assert abs(angle(0))<1e-6 and abs(angle(105))<1e-6;assert abs(abs(angle(49))-math.pi/6)<2e-6
  matrices=[(np.linalg.inv(tr)@np.linalg.inv(bind)@pose(angle(i/2))@tr).reshape(-1).tolist() for i in range(211)];assert np.max(np.abs(np.array(matrices[0]).reshape(4,4)-np.eye(4)))<1e-5;assert np.max(np.abs(np.array(matrices[-1]).reshape(4,4)-np.eye(4)))<1e-5;result['leaves'][name]=dict(segments=segments,matrices=matrices,opening_degrees=math.degrees(angle(49)))
 assert set(result['leaves'])=={'L_1','R_1'};(AREA/'mall_door_motion.json').write_text(json.dumps(result,indent=2),encoding='utf8');print('Original double leaves 211 half-frame samples, full open +/-30deg, source segment ranges 0–49,49–56,56–105')
def stage_routes():
 p=R/'assets/world/town_routes.json';data=json.loads(p.read_text(encoding='utf8'));routes={v['id']:v for v in data['routes']}
 if 'field_to_shopping_mall' not in routes:return
 def stage(scene,duration,points,gait=1,**extra):return dict(scene=scene,duration=duration,points=points,gait=gait,**extra)
 routes['field_to_shopping_mall']['stages']=[stage(1000,.35,[[0,76,3,8],[.35,76,3,7.4]],dynamic_start=True,heading=3.14159265),stage(1000,49/30,[[0,76,3,7.4]],gait=0,heading=3.14159265,mall_door_frames=[0,49]),stage(1000,7/30,[[0,76,3,7.4],[7/30,76,3,6.8]],heading=3.14159265,mall_door_frames=[49,56],fade=[0,1]),stage(1001,.55,[[0,0,0,-2.5]],gait=0,heading=3.14159265,fade=[1,0])]
 routes['shopping_mall_to_field']['stages']=[stage(1001,.42,[[0,0,0,-2.5],[.42,0,0,-2.15]],dynamic_start=True,heading=0,fade=[0,1]),stage(1000,.45,[[0,76,3,6.8],[.45,76,3,8]],heading=0,mall_door_frames=[49,56],fade=[1,0]),stage(1000,49/30,[[0,76,3,8]],gait=0,heading=0,mall_door_frames=[56,105])]
 p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
if __name__=='__main__':main();stage_routes()
