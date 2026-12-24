"""Align bank/post office to the two independently recovered G4 native grids.
Adapt only the affected inherited collision row and corresponding portal controls.
"""
from pathlib import Path
import argparse,hashlib,json,subprocess,sys
import numpy as np
ROOT=Path(__file__).resolve().parents[1];AREA=ROOT/'assets/scenes/dorm_exterior';LABEL='g4_bank_post_native_grid'
def sha(b):return hashlib.sha256(b).hexdigest()
def dump(p,v):p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf8')
def main():
 ap=argparse.ArgumentParser();ap.add_argument('online',type=Path);a=ap.parse_args()
 folder=ROOT/'tests/recordings/g4-enrollment-ui/title-camera'; grids={'142210288':'d6557b5f69340ad92b5881ce94bf73b7d92f1b73fbad133e27d1e98b91858105','161127460':'c48d9507ab3f1d85c27973736e6efaf882acb8b8b53173f8e29af38600a0e545'}
 if not all((folder/f'item-grid-{n}.bin').is_file() for n in grids):subprocess.run([sys.executable,str(ROOT/'research/probe_g4_title_map.py'),str(a.online)],check=True)
 native={};
 for n,h in grids.items():
  raw=(folder/f'item-grid-{n}.bin').read_bytes();assert sha(raw)==h;ids=np.frombuffer(raw,dtype=np.dtype([('type','<u2'),('rest','V3')]))['type'];cells={t:[(int(i)%80,int(i)//80) for i in np.flatnonzero(ids==t)] for t in (30,31)};assert cells=={30:[(58,51)],31:[(51,52)]};native[n]=cells
 sp=AREA/'scene.json';cp=AREA/'collision.json';rp=ROOT/'assets/world/town_routes.json';gp=AREA/'geometry.bin';s=json.loads(sp.read_text(encoding='utf8'));c=json.loads(cp.read_text(encoding='utf8'));r=json.loads(rp.read_text(encoding='utf8'));blob=bytearray(gp.read_bytes());assert sha(blob)==s['geometry']['sha256']
 if LABEL in s:assert LABEL in c and LABEL in r;print('Bank/post placement already corrected');return
 specs=[('shop_bank','bank',31,[54,52],[51,52],[-3,0,0],['wall01','hashira02','hashira03','hashira04','hashira05','door05']),('shop_post','post_office',30,[57,52],[58,51],[1,0,-1],['wall02','wall03','wall04','hasira01','hasira10','door08_09'])]
 bounds={};shifts={};all_bounds={}
 for model,key,t,old,new,delta,body in specs:
  obj,=[v for v in s['object_instances'] if v['model']==model];assert obj['cell']==old and obj['origin']==[old[0]+4.5,0,old[1]+4.5] and obj['type']==t;obj['cell']=new;obj['origin']=[new[0]+4.5,0,new[1]+4.5];obj['source_placement']='independent matching G4 native title grids';points=[];wall=[]
  for d in [d for d in s['draws'] if d['model']==model]:
   v=np.frombuffer(blob,dtype='<f4',count=d['vertex_count']*9,offset=d['vertex_offset']).reshape(-1,9);v[:,:3]+=delta;d['origin']=[x+y for x,y in zip(d['origin'],delta)];points.append(v[:,:3].copy());
   if d['mesh'] in body:wall.append(v[:,:3].copy())
   del v
  V=np.concatenate(points);W=np.concatenate(wall);all_bounds[key]=[V.min(0).tolist(),V.max(0).tolist()];bounds[key]=[W.min(0).tolist(),W.max(0).tolist()];shifts[key]=delta
  incoming,=[q for q in r['routes'] if q['id']==f'field_to_{key}'];outgoing,=[q for q in r['routes'] if q['id']==f'{key}_to_field'];dx,dy,dz=delta
  incoming['rect']=[v+(dx if i<2 else dz) for i,v in enumerate(incoming['rect'])];incoming['door_origin']=[x+y for x,y in zip(incoming['door_origin'],delta)]
  for k in ('min','max'):incoming['door_bounds'][k]=[x+y for x,y in zip(incoming['door_bounds'][k],delta)]
  outgoing['spawn']=[x+y for x,y in zip(outgoing['spawn'],delta)];outgoing['control_point_adaptation']={'position':outgoing['spawn'],'decision':'Shift with matching G4 object origin; existing approach clearance retained.'}
 assert all_bounds['bank'][1][0]<all_bounds['post_office'][0][0],all_bounds
 # The inherited G3 row consists of precisely thirteen internal/outer edges in
 # x54.25..65.75,z55..58; remove only these and use current G4 body footprints.
 def old_row(e):return e['mask']==0 and all(54.25<=x<=65.75 and 55<=z<=58 for x,z in (e['a'],e['b']))
 removed=[e for e in c['edges'] if old_row(e)];assert len(removed)==13,len(removed);c['edges']=[e for e in c['edges'] if not old_row(e)]
 for key,(low,high) in bounds.items():
  x0,_,z0=low;x1,_,z1=high;corners=[[x0,z0],[x1,z0],[x1,z1],[x0,z1]];c['edges'] += [{'a':a,'b':b,'group':0,'mask':0} for a,b in zip(corners,corners[1:]+corners[:1])]
  door=next(q for q in r['routes'] if q['id']==f'field_to_{key}');assert low[0]<door['door_bounds']['min'][0]<door['door_bounds']['max'][0]<high[0];exit=next(q for q in r['routes'] if q['id']==f'{key}_to_field');assert exit['spawn'][2]-high[2]>.6
 s[LABEL]={'source_grid_sha256':grids,'native_cells':native,'shifts':shifts,'bounds':all_bounds,'scope':'Only original model positions moved; G4 grid evidence, original source UV and index bytes unchanged.'};c[LABEL]={'removed_inherited_edge_count':len(removed),'added_body_boundary_count':8,'bounds':bounds,'scope':'G4 model body-derived conservative preview contact, not a native collision trace.'};r[LABEL]={'shifts':shifts};s['geometry']['sha256']=sha(blob);gp.write_bytes(blob);dump(sp,s);dump(cp,c);dump(rp,r);print('Corrected bank/post:',all_bounds, 'gap',all_bounds['post_office'][0][0]-all_bounds['bank'][1][0])
if __name__=='__main__':main()
