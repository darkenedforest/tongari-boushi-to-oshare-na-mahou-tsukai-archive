"""Reconstruct the title plaza using repeated exact resident native matrices and grid.
Source lighting and object type assignments still require visual verification.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse,sys,hashlib,subprocess,json,shutil,math
import numpy as np
from render_g4_startroom_inspection import source_room

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);a=p.parse_args();on=a.online.resolve();sys.path[:0]=[str(on/'Engineering/Research'),str(on/'Engineering/Convert')]
 from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
 from cgfx_bind_geometry import geometry
 rt=Path(__file__).resolve().parents[1];root=rt/'tests/recordings/g4-enrollment-ui/title-camera';old=root/'terrain-webgl';out=root/'plaza-webgl';out.mkdir(exist_ok=True);sha=lambda b:hashlib.sha256(b).hexdigest()
 scene=json.loads((old/'scene.json').read_text());blob=bytearray((old/'geometry.bin').read_bytes());textures=scene['textures'];draws=scene['draws'];fit=json.loads((root/'mall-camera-fit.json').read_text())['fit'];pose=np.array(json.loads((root/'camera-source.json').read_text())['CamU.bcres']['animations']['title_cam00u']['samples'][-1]).reshape(4,4)
 native=json.loads((root/'title-native-placement.json').read_text());pose=np.array(native['camera_pose_row']).reshape(4,4)
 shift=np.array(native['mall_origin'])-np.array(fit['origin'])
 for draw in draws[:11]:
  v=np.frombuffer(blob,dtype='<f4',count=draw['vertex_count']*9,offset=draw['vertex_offset']).reshape(-1,9);v[:,:3]+=shift;del v
 for f in ('vs.glsl','fs.glsl'):shutil.copyfile(old/f,out/f)
 for t in textures.values():shutil.copyfile(old/t['path'],out/t['path'])
 f=native['projection_fy'];n=1.;far=256.;proj=np.array([[native['projection_fx'],0,0,0],[0,f,0,0],[0,0,(far+n)/(n-far),-1],[0,0,2*far*n/(n-far),0]])
 view=np.linalg.inv(pose);mvp=(view@proj).astype('<f4').ravel().tolist()
 def put(name,data):
  (out/name).write_bytes(data);return {'path':name,'sha256':sha(data),'bytes':len(data)}
 def add(d,origin,scale,model):
  pixels=np.round(d['tex']*255).astype('uint8');h,w,_=pixels.shape;raw=pixels.tobytes();key=sha(raw)
  if key not in textures:textures[key]={**put(key+'.rgba',raw),'width':w,'height':h}
  v=d['vertices'].astype('<f4').copy();v[:,:3]=v[:,:3]*scale+origin;vo=len(blob);blob.extend(v.tobytes());io=len(blob);indices=np.asarray(d['indices'],dtype='<u4');assert indices.max()<len(v);blob.extend(indices.tobytes())
  draws.append({'material':d['name'],'mesh':d['mesh_node'],'source_model':model,'texture':key,'vertex_stride':9,'vertex_offset':vo,'vertex_count':len(v),'index_offset':io,'index_count':indices.size,'source_tint':True,'wrap_u':d['wrap_u'],'wrap_v':d['wrap_v'],'blend':d['blend'],'cull':d['cull'],'alpha_test_raw':[int(d['alpha_test'])]})
 def read(path,name):
  raw,e=tbaf_members(G4/path);b=member(raw,e[name]);return decompress_lz11(b) if b[0]==0x11 else b
 sources={};instances=[]
 with TemporaryDirectory(prefix='g4-title-plaza-') as tmp:
  work=Path(tmp);tex=read('model/map/object/season/map_field_object_tex.tarc','04_autumn_day.bctex');path=work/'autumn_object.bctex';path.write_bytes(tex);rep=work/'autumn_object.json';subprocess.run([str(on/'Checks/InspectCgfxTextures.exe'),str(path),str(rep)],check=True,stdout=subprocess.DEVNULL);t=json.loads(rep.read_text(encoding='utf-8-sig'));assert t['source_sha256']==sha(tex);texrefs={x['Name']:dict(x,decoded_path=x['levels'][0]['decoded_path']) for x in t['textures']};models={}
  # Object placement comes directly from both matching native title grids.
  # Type 4's original mapping is obj_light00. Other G4 mall replacements are
  # assigned by native source asset witnesses and verified visually.
  names={69:'tree_mall',70:'obj_poll_00',4:'obj_light00'}
  for inst in native['object_grid_positions']:
   if inst['type'] not in names:continue
   name=names[inst['type']]
   if name not in models:
    source=read('model/map/object/season/map_field_object_model.tarc',name+'.bcmdl');p=work/(name+'.bcmdl');p.write_bytes(source);r=work/(name+'.json');subprocess.run([str(on/'Checks/InspectCgfx.exe'),str(p),str(r)],check=True,stdout=subprocess.DEVNULL);m=json.loads(r.read_text(encoding='utf-8-sig'));assert m['source_sha256']==sha(source)
    needed={x['TextureReference']['ReferenceName'] for m0 in m['models'][0]['materials'] for x in m0['TextureMappers'] if x};local={x['Name']:x for x in m['textures']};local.update({n:texrefs[n] for n in needed if n in texrefs});assert needed<=set(local),(name,needed-set(local));m['textures']=list(local.values());models[name]=source_room(m,geometry);sources[name]=sha(source)
   orig=np.array(inst['origin']);scale=1.
   for d in models[name]:add(d,orig,scale,name)
   instances.append({'name':name,'origin':orig.tolist(),'scale':scale,'native_grid_type':inst['type']})
 scene.update(id='title.plaza.inspection.g4',geometry=put('geometry.bin',bytes(blob)),textures=textures,draws=draws,camera_mvp_matrices=[mvp],source_prop_models=sources,prop_instances=instances,native_camera=native,scope='Exact native resident camera and plaza placements, source mall and props. Sky gradient calibrated, original material lighting still under review.')
 (out/'scene.json').write_text(json.dumps(scene,indent=2),encoding='utf8')
 # Match the native observed title sky color gradient as a calibrated backdrop,
 # not a bitmap from the original screenshot or a new painted scene.
 html=(old/'index.html').read_text().replace('alpha:false','alpha:true').replace('gl.clearColor(0,0,0,1)','gl.clearColor(0,0,0,0)').replace('canvas{display:block}','canvas{display:block;background:linear-gradient(#1d3165,#6b8acd);position:absolute;inset:0} #title{position:absolute;left:0;top:0;pointer-events:none}')
 html=html.replace('</canvas><script','</canvas><img id="title" src="title-source-overlay.png" width="400" height="240"><script')
 shutil.copyfile(root.parent/'title-source-overlay.png',out/'title-source-overlay.png');(out/'index.html').write_text(html,encoding='utf8')
 print('packaged',len(draws),'draws;',instances)
if __name__=='__main__':main()

