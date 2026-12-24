"""Extend the title inspection with the recovered G4 ground block geometry.

Source placements use the identical original area table and the existing world
block transform. Rendering is a diagnostic, not a completed title UI.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse,sys,hashlib,subprocess,json,shutil
import numpy as np
from render_g4_startroom_inspection import source_room

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);a=p.parse_args();on=a.online.resolve();sys.path[:0]=[str(on/'Engineering/Research'),str(on/'Engineering/Convert')]
 from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
 from cgfx_bind_geometry import geometry
 rt=Path(__file__).resolve().parents[1];root=rt/'tests/recordings/g4-enrollment-ui/title-camera';old=root/'mall-webgl';out=root/'terrain-webgl';out.mkdir(exist_ok=True);sha=lambda b:hashlib.sha256(b).hexdigest()
 scene=json.loads((old/'scene.json').read_text());blob=bytearray((old/'geometry.bin').read_bytes());textures=scene['textures'];draws=scene['draws']
 for f in ('vs.glsl','fs.glsl','index.html'):shutil.copyfile(old/f,out/f)
 for t in textures.values():shutil.copyfile(old/t['path'],out/t['path'])
 def put(name,data):
  (out/name).write_bytes(data);return {'path':name,'sha256':sha(data),'bytes':len(data)}
 def add(d,origin,model):
  pixels=np.round(d['tex']*255).astype('uint8');h,w,_=pixels.shape;raw=pixels.tobytes();key=sha(raw)
  if key not in textures:textures[key]={**put(key+'.rgba',raw),'width':w,'height':h}
  v=d['vertices'].astype('<f4').copy();v[:,:3]+=np.asarray(origin);vo=len(blob);blob.extend(v.tobytes());io=len(blob);indices=np.asarray(d['indices'],dtype='<u4');assert indices.max()<len(v);blob.extend(indices.tobytes())
  draws.append({'material':d['name'],'mesh':d['mesh_node'],'source_model':model,'texture':key,'vertex_stride':9,'vertex_offset':vo,'vertex_count':len(v),'index_offset':io,'index_count':indices.size,'source_tint':True,'wrap_u':d['wrap_u'],'wrap_v':d['wrap_v'],'blend':d['blend'],'cull':d['cull'],'alpha_test_raw':[int(d['alpha_test'])]})
 def read(path,name):
  raw,e=tbaf_members(G4/path);b=member(raw,e[name]);return decompress_lz11(b) if b[0]==0x11 else b
 area=bytes.fromhex(json.loads((root/'title-map.json').read_text())['ground']['area_hex'])[:56];sources={};instances=[]
 with TemporaryDirectory(prefix='g4-title-ground-') as tmp:
  work=Path(tmp);tex=read('model/map/ground/season/map_field_ground_tex.tarc','04_autumn_day.bctex');path=work/'autumn_ground.bctex';path.write_bytes(tex);rep=work/'autumn_ground.json';subprocess.run([str(on/'Checks/InspectCgfxTextures.exe'),str(path),str(rep)],check=True,stdout=subprocess.DEVNULL);t=json.loads(rep.read_text(encoding='utf-8-sig'));assert t['source_sha256']==sha(tex);texrefs={x['Name']:dict(x,decoded_path=x['levels'][0]['decoded_path']) for x in t['textures']};models={}
  # The title camera in title_cam00u looks north, from (34,10.64,55.06).
  # Retain all original area0 authored blocks for camera comparisons, not a painted floor.
  for z in range(8):
   for x in range(7):
    name=f'area{area[x+z*7]:03}';origin=[x*16-4,0,z*16+4]
    if name not in models:
     source=read('model/map/ground/season/map_field_ground_model.tarc',name+'.bcmdl');p=work/(name+'.bcmdl');p.write_bytes(source);r=work/(name+'.json');subprocess.run([str(on/'Checks/InspectCgfx.exe'),str(p),str(r)],check=True,stdout=subprocess.DEVNULL);m=json.loads(r.read_text(encoding='utf-8-sig'));assert m['source_sha256']==sha(source)
     needed={x['TextureReference']['ReferenceName'] for m0 in m['models'][0]['materials'] for x in m0['TextureMappers'] if x};local={x['Name']:x for x in m['textures']};local.update({n:texrefs[n] for n in needed if n in texrefs});assert needed<=set(local),(name,needed-set(local));m['textures']=list(local.values());models[name]=source_room(m,geometry);sources[name]=sha(source)
    for d in models[name]:add(d,origin,name)
    instances.append({'name':name,'origin':origin})
 scene.update(id='title.terrain.inspection.g4',geometry=put('geometry.bin',bytes(blob)),textures=textures,draws=draws,source_ground_models=sources,ground_texture_archive_sha256=sha(tex),ground_instances=instances,scope='source title mall fit and original witnessed G4 area ground, camera comparison candidate, no final sky or trees.')
 (out/'scene.json').write_text(json.dumps(scene,indent=2),encoding='utf8');print('packaged',len(instances),'blocks,',len(draws),'draws',sum(x['index_count']//3 for x in draws),'triangles')
if __name__=='__main__':main()


