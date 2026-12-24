"""Replace the overlapping inherited shop strip with verified G4 mall and plaza props.
Local source-only adaptation: no invented merchant identities or G3 interior links.
"""
from pathlib import Path
import hashlib,json,shutil,argparse
import numpy as np
R=Path(__file__).resolve().parents[1];F=R/'assets/scenes/dorm_exterior';L='g4_native_mall_plaza'
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf8'))
def dump(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('plaza',type=Path);a=p.parse_args();src=a.plaza;source=read(src/'scene.json');native=source['native_camera'];assert native['mall_origin']==[75.5,3.,6.5] and len(native['mall_transform_witnesses'])>=3
 sp=F/'scene.json';cp=F/'collision.json';rp=R/'assets/world/town_routes.json';gp=F/'geometry.bin';s=read(sp);c=read(cp);routes=read(rp);blob=bytearray(gp.read_bytes());assert sha(blob)==s['geometry']['sha256']
 if L in s:print('native plaza already staged');return
 assert len(source['prop_instances'])==9
 # Eliminate the DS retail strip in the witnessed G4 plaza, plus the old
 # decorative wall/lamps that occupy the same site. Keep the west-side magic
 # shop, school and civic buildings unchanged until their own source mapping.
 removed_models={'shop_zakka0','shop_zakka1','shop_bar','shop_flower','shop_hair','shop_cloth','sh_kabe2'}
 def remove(o):return (o.get('model') in removed_models and o['origin'][0]>=64 and o['origin'][2]<27) or (o.get('model')=='obj_light00' and o['origin'][0]>=64 and o['origin'][2]<27)
 old=[o for o in s['object_instances'] if remove(o)];assert len(old)==10,len(old);keys={(o['model'],tuple(o['origin'])) for o in old};s['object_instances']=[o for o in s['object_instances'] if not remove(o)];s['draws']=[d for d in s['draws'] if (d.get('model'),tuple(d.get('origin',[]))) not in keys]
 # Source ground is already the same original G4 tile geometry in the current
 # field. Keep it rather than layering duplicate tile meshes over the plaza.
 sb=(src/source['geometry']['path']).read_bytes();assert sha(sb)==source['geometry']['sha256'];texdir=F/'textures';texdir.mkdir(exist_ok=True)
 def add(d,name,origin):
  key=d['texture'];row=source['textures'][key];b=(src/row['path']).read_bytes();assert sha(b)==row['sha256'];dst=texdir/('g4mall-'+row['sha256']+'.rgba');dst.write_bytes(b);k='g4mall/'+row['sha256'];s['textures'][k]=dict(row,path=dst.relative_to(R).as_posix());vo=len(blob);blob.extend(sb[d['vertex_offset']:d['vertex_offset']+d['vertex_count']*36]);io=len(blob);blob.extend(sb[d['index_offset']:d['index_offset']+d['index_count']*4]);s['draws'].append(dict(d,model=name,origin=origin,field_curve=2,vertex_offset=vo,index_offset=io,texture=k,source_tint=False))
 for d in source['draws'][:11]:add(d,'shopping_mall_out',native['mall_origin'])
 s['object_instances'].append(dict(model='shopping_mall_out',origin=native['mall_origin'],cell=[71,2],type=72,yaw=0,source_placement='G4 native repeated world transform'))
 props=[d for d in source['draws'][11:] if d.get('source_model') in ('obj_light00','tree_mall','obj_poll_00')];i=0
 for o in source['prop_instances']:
  name=o['name'];count={'tree_mall':8,'obj_light00':10,'obj_poll_00':5}[name];ds=props[i:i+count];assert all(d['source_model']==name for d in ds);i+=count;origin=o['origin'];
  for d in ds:add(d,name,origin)
  s['object_instances'].append(dict(model=name,origin=origin,cell=[int(origin[0]-4.5),int(origin[2]-4.5)],type=o['native_grid_type'],yaw=0,source_placement='G4 repeated native object-grid'))
 assert i==len(props),(i,len(props))
 # Original first-floor entrance is centered at x76,z6.5; front wall contact
 # follows the source facade, and its doorway is reached via normal E input.
 def obsolete(e):return e['mask']==0 and all(64<=x and z<27 for x,z in (e['a'],e['b']))
 dropped=[e for e in c['edges'] if obsolete(e)];assert len(dropped)==52,len(dropped);c['edges']=[e for e in c['edges'] if not obsolete(e)];corners=[[64,0],[87.95,0],[87.95,6.3],[64,6.3]];c['edges'] += [dict(a=x,b=y,group=0,mask=0) for x,y in zip(corners,corners[1:]+corners[:1])];c['circles']=[o for o in c['circles'] if not(o['center'][0]>=64 and o['center'][1]<27)]
 for o in source['prop_instances']:
  x,y,z=o['origin'];c['circles'].append(dict(center=[x,z],radius={'tree_mall':.85,'obj_light00':.45,'obj_poll_00':.55}[o['name']],source=['g4mesh-preview',o['name']]))
 # Preserve removed route definitions in review metadata but do not leave
 # invisible portals behind. Native interior identities are not yet matched.
 obsolete_routes={'bar','flower_shop','hair_salon','department_store','clothing_shop','beach'};removed=[r for r in routes['routes'] if (r['id'].startswith('field_to_') and r['id'][9:] in obsolete_routes) or (r['id'].endswith('_to_field') and r['id'][:-9] in obsolete_routes)];assert len(removed)==12,len(removed);routes['routes']=[r for r in routes['routes'] if r not in removed];
 def stage(scene,duration,points,fade,gait=1,**extra):return dict(scene=scene,duration=duration,points=points,fade=fade,gait=gait,**extra)
 routes['routes'] += [dict(id='field_to_shopping_mall',**{'from':1000,'to':1001},mode='interact',rect=[74.9,77.1,6.7,8.15],level=[2.8,3.2],spawn=[0,0,-2.5],door_bounds=dict(min=[75.05,3,6.25],max=[76.95,5.21,6.5],model='shopping_mall_out/L_1+R_1'),door_origin=native['mall_origin'],checkpoint_before=[76,3,8.0],stages=[stage(1000,.42,[[0,76,3,8],[.42,76,3,7.1]],[0,1],dynamic_start=True,heading=3.14159265),stage(1001,.55,[[0,0,0,-2.5]],[1,0],gait=0,heading=3.14159265)]),dict(id='shopping_mall_to_field',**{'from':1001,'to':1000},mode='interact',rect=[-1.2,1.2,-2.9,-1.6],level=[-.2,.3],spawn=[76,3,8.0],checkpoint_before=[0,0,-2.5],stages=[stage(1001,.42,[[0,0,0,-2.5],[.42,0,0,-2.15]],[0,1],dynamic_start=True,heading=0),stage(1000,.55,[[0,76,3,7.1],[.55,76,3,8]],[1,0],heading=0)])]
 s[L]=dict(removed_models=old,source_native_mall_transform=native['mall_origin'],props=source['prop_instances'],source_sha256=source['geometry']['sha256']);c[L]=dict(removed_edge_count=len(dropped),scope='source mall and native prop contact adaptation, not exact original collision');routes[L]=dict(removed_route_ids=[r['id'] for r in removed],scope='temporarily retired old DS storefront and beach entrances; actual native shop mapping pending');s['geometry'].update(sha256=sha(blob),bytes=len(blob));gp.write_bytes(blob);dump(sp,s);dump(cp,c);dump(rp,routes);print('replaced',len(old),'obsolete instances; removed',len(dropped),'old contact segments and',len(removed),'incompatible routes; actual G4 mall portal added')
if __name__=='__main__':main()

