"""Stage the geometry/collision assets for the native mall in the runtime schema.
Register a private playable preview; no exterior portal until verified.
"""
from pathlib import Path
import argparse,json,hashlib,shutil
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('inspection',type=Path);a=p.parse_args();source=a.inspection;out=ROOT/'assets/scenes/shopping_mall';out.mkdir(parents=True,exist_ok=True);s=json.loads((source/'scene.json').read_text());
 def copy(row):
  b=(source/row['path']).read_bytes();assert hashlib.sha256(b).hexdigest()==row['sha256'];name=Path(row['path']).name;t=out/name;t.write_bytes(b);return dict(row,path=t.relative_to(ROOT).as_posix())
 geom=copy(s['geometry']);blob=(ROOT/geom['path']).read_bytes();s['geometry']=geom;s['textures']={k:copy(v) for k,v in s['textures'].items()};s['id']='scene.shopping_mall';s['source_game']='g4';s['work_in_progress']=True;s['bounds']=[[-14.8353,-6.1357,-88.14438],[14.8353,19.7556,.51567]];s['scope']='Original G4 mall geometry and candidate source sign assignments. First-floor contact only; exterior portal, upper/basement access, native animation and unspecified storefronts not yet implemented.'
 # A hanging source sign is a one-sided texture on a double-sided plane.
 # In the browser, make the reverse legible using the identical source texture
 # and reversed UV orientation, instead of showing backwards lettering.
 sign_blob=bytearray(blob);backs=[]
 for d in s['draws']:
  d['source_tint']=True
  if d['source_model'] not in ('Board_L','Board_R'):continue
  d['cull']='BackFace';v=np.frombuffer(blob,'<f4',count=d['vertex_count']*9,offset=d['vertex_offset']).copy().reshape(-1,9);v[:,3]=1-v[:,3];idx=np.frombuffer(blob,'<u4',count=d['index_count'],offset=d['index_offset']).reshape(-1,3)[:,[0,2,1]].copy();vo=len(sign_blob);sign_blob.extend(v.tobytes());io=len(sign_blob);sign_blob.extend(idx.tobytes());backs.append(dict(d,vertex_offset=vo,index_offset=io,source_board_reverse=True))
 s['draws']+=backs;blob=bytes(sign_blob);(ROOT/geom['path']).write_bytes(blob);geom.update(sha256=hashlib.sha256(blob).hexdigest(),bytes=len(blob))
 d=next(v for v in s['draws'] if v['source_model']=='Concourse' and v['mesh']=='floor1');v=np.frombuffer(blob,'<f4',count=d['vertex_count']*9,offset=d['vertex_offset']).reshape(-1,9)[:,:3];tri=v[np.frombuffer(blob,'<u4',count=d['index_count'],offset=d['index_offset']).reshape(-1,3)];normal=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]);floor=[t.tolist() for t,n in zip(tri,normal) if abs(n[1])>1e-5 and np.ptp(t[:,1])<.002 and abs(t[0,1])<.02];assert len(floor)==240,len(floor)
 # Preserve the actual source floor triangles. The existing InteriorSurface
 # rejects unsupported floor, thus the central atrium void is not traversable.
 # Conservative outside rails, no invented collision inside the atrium.
 bounds=[-11.5,11.5,-87.55,.5];x0,x1,z0,z1=bounds;corners=[[x0,z0],[x1,z0],[x1,z1],[x0,z1]];edge=[dict(a=a,b=b,group=0) for a,b in zip(corners,corners[1:]+corners[:1])];# Derive the first-floor edge guards from the actual floor surface. Test both
 # sides of each segment to discard internal triangle seams, including T-junctions.
 xy=np.asarray(floor)[:,:,[0,2]]
 def supported(pt):
  a,b,c=xy[:,0],xy[:,1],xy[:,2];ab=b-a;ac=c-a;ap=pt-a
  det=ab[:,0]*ac[:,1]-ab[:,1]*ac[:,0];u=(ap[:,0]*ac[:,1]-ap[:,1]*ac[:,0])/det;v=(ab[:,0]*ap[:,1]-ab[:,1]*ap[:,0])/det
  return bool(np.any((u>=-1e-5)&(v>=-1e-5)&(u+v<=1.00001)))
 for t in xy:
  for a,b in zip(t,np.roll(t,-1,axis=0)):
   span=b-a;length=np.linalg.norm(span)
   if length<.025:continue
   n=np.array([-span[1],span[0]])/length*.025
   if all(supported(a+span*u+n)!=supported(a+span*u-n) for u in (.15,.5,.85)):
    edge.append(dict(a=a.tolist(),b=b.tolist(),group=0))
 # Source-mesh connected components for freestanding first-floor fixtures.
 # Fit contact to their base extents, not to the leaves or entire hall mesh.
 props=[]
 for draw in s['draws']:
  if draw['source_model']!='Concourse' or draw['mesh']!='deco':continue
  v=np.frombuffer(blob,'<f4',count=draw['vertex_count']*9,offset=draw['vertex_offset']).reshape(-1,9)[:,:3];idx=np.frombuffer(blob,'<u4',count=draw['index_count'],offset=draw['index_offset']).reshape(-1,3);unique,inverse=np.unique(v.round(3),axis=0,return_inverse=True);parent=list(range(len(unique)))
  def root(i):
   while i!=parent[i]:parent[i]=parent[parent[i]];i=parent[i]
   return i
  for tri in inverse[idx]:
   for other in tri[1:]:parent[root(other)]=root(tri[0])
  groups={}
  for i,a in enumerate(unique):groups.setdefault(root(i),[]).append(a)
  for pts in groups.values():
   pts=np.array(pts);lo=pts.min(0);hi=pts.max(0);sz=hi-lo
   if not (-.08<=lo[1]<.15 and .35<hi[1]<2.5 and .15<sz[0]<3 and .15<sz[2]<3 and lo[0]>-10 and hi[0]<10):continue
   corners=[[float(lo[0]),float(lo[2])],[float(hi[0]),float(lo[2])],[float(hi[0]),float(hi[2])],[float(lo[0]),float(hi[2])]];edge.extend(dict(a=a,b=b,group=0) for a,b in zip(corners,corners[1:]+corners[:1]));props.append([lo.tolist(),hi.tolist()])
 c=dict(schema=1,scene=1001,radius=.60009765625,bounds=bounds,edges=edge,floor_triangles=floor,source_fixture_bounds=props,work_in_progress=True,scope='Game 4 source floor1 triangles at y0 or y0.01 only; separate stairs and props pending. Not original collision extraction.')
 (out/'scene.json').write_text(json.dumps(s,indent=2),encoding='utf8');(out/'collision.json').write_text(json.dumps(c,indent=2),encoding='utf8');catalog=ROOT/'assets/world/town_scenes.json'; rows=json.loads(catalog.read_text(encoding='utf8'));rows['scenes']=[r for r in rows['scenes'] if r['id']!=1001];rows['scenes'].append(dict(id=1001,name='shopping_mall',asset='assets/scenes/shopping_mall/scene.json',collision='assets/scenes/shopping_mall/collision.json',bounds=bounds,spawn=[0,0,-2.5],objects=[],work_in_progress=True));catalog.write_text(json.dumps(rows,indent=2),encoding='utf8')
 print('staged scene',len(s['draws']),'draws',len(floor),'exact main-floor triangles',len(edge),'guard edges')
if __name__=='__main__':main()
