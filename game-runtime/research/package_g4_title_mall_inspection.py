"""Reconstruct original G4 title mall in the shared WebGL renderer, initially alone."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse,sys,hashlib,subprocess,json,re,math,shutil
import numpy as np
from render_g4_startroom_inspection import source_room

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);a=p.parse_args();on=a.online.resolve();sys.path[:0]=[str(on/'Engineering/Research'),str(on/'Engineering/Convert')]
 from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
 from cgfx_bind_geometry import geometry
 rt=Path(__file__).resolve().parents[1];root=rt/'tests/recordings/g4-enrollment-ui/title-camera';out=root/'mall-webgl';out.mkdir(exist_ok=True);sha=lambda b:hashlib.sha256(b).hexdigest();fit=json.loads((root/'mall-camera-fit.json').read_text())['fit'];cam=json.loads((root/'camera-source.json').read_text())['CamU.bcres']['animations']['title_cam00u']['samples'][-1];pose=np.asarray(cam).reshape(4,4)
 def read(path,name):
  raw,e=tbaf_members(G4/path);b=member(raw,e[name]);return decompress_lz11(b) if b[0]==0x11 else b
 with TemporaryDirectory(prefix='g4-title-mall-') as tmp:
  work=Path(tmp);source=read('model/map/object/season/map_field_object_model.tarc','shopping_mall_out.bcmdl');path=work/'mall.bcmdl';path.write_bytes(source);rep=work/'mall.json';subprocess.run([str(on/'Checks/InspectCgfx.exe'),str(path),str(rep)],check=True,stdout=subprocess.DEVNULL);m=json.loads(rep.read_text(encoding='utf-8-sig'));assert m['source_sha256']==sha(source)=='fb64a6fc66aeb68450ad44062069470b946e566d16bec685df8acaa594aa782d'
  tex=read('model/map/object/season/map_field_object_tex.tarc','04_autumn_day.bctex');path=work/'autumn.bctex';path.write_bytes(tex);rep=work/'autumn.json';subprocess.run([str(on/'Checks/InspectCgfxTextures.exe'),str(path),str(rep)],check=True,stdout=subprocess.DEVNULL);t=json.loads(rep.read_text(encoding='utf-8-sig'));assert t['source_sha256']==sha(tex)
  # Only external textures named by this source model, exact source artwork.
  texrefs={x['TextureReference']['ReferenceName'] for m0 in m['models'][0]['materials'] for x in m0['TextureMappers'] if x};m['textures']=[x for x in t['textures'] if x['Name'] in texrefs];assert set(x['Name'] for x in m['textures'])==texrefs
  for x in m['textures']:x['decoded_path']=x['levels'][0]['decoded_path']
  draws=source_room(m,geometry)
 def put(name,data):
  (out/name).write_bytes(data);return {'path':name,'sha256':sha(data),'bytes':len(data)}
 vertices=bytearray();textures={};md=[]
 for d in draws:
  pixels=np.round(d['tex']*255).astype('uint8');h,w,_=pixels.shape;raw=pixels.tobytes();key=sha(raw)
  if key not in textures:textures[key]={**put(key+'.rgba',raw),'width':w,'height':h}
  v=d['vertices'].astype('<f4').copy();v[:,:3]+=np.asarray(fit['origin']);vo=len(vertices);vertices+=v.tobytes();io=len(vertices);indices=np.asarray(d['indices'],dtype='<u4');assert indices.max()<len(v);vertices+=indices.tobytes()
  md.append({'material':d['name'],'mesh':d['mesh_node'],'texture':key,'vertex_stride':9,'vertex_offset':vo,'vertex_count':len(v),'index_offset':io,'index_count':indices.size,'source_tint':True,'wrap_u':d['wrap_u'],'wrap_v':d['wrap_v'],'blend':d['blend'],'cull':d['cull'],'alpha_test_raw':[int(d['alpha_test'])]})
 f=1/math.tan(math.radians(fit['fov']/2));n=.05;far=140.;proj=np.array([[f/(400/240),0,0,0],[0,f,0,0],[0,0,(far+n)/(n-far),-1],[0,0,2*far*n/(n-far),0]]);mvp=(np.linalg.inv(pose)@proj).astype('<f4').ravel().tolist();renderer=(rt/'src/client/renderer.cpp').read_text();shaders={k:re.search(r'const char\* '+k+r'=R"\((.*?)\)";',renderer,re.S).group(1) for k in ('vs','fs')};asset={'schema':2,'id':'title.mall.inspection.g4','source_model_sha256':sha(source),'source_texture_archive_sha256':sha(tex),'geometry':put('geometry.bin',vertices),'textures':textures,'draws':md,'camera_mvp_matrices':[mvp],'scope':'source mall alone; source fit candidate, no final ground, sky, residents or title overlay'};(out/'scene.json').write_text(json.dumps(asset,indent=2),encoding='utf8')
 for k,v in shaders.items():put(k+'.glsl',v.encode())
 html=(Path(__file__).with_name('g4_startroom_webgl_inspection.html')).read_text().replace('Local source room inspection','Local title mall geometry inspection');(out/'index.html').write_text(html,encoding='utf8');print('packaged',len(md),'source mall draws',sum(x['index_count']//3 for x in md),'triangles; local only')
if __name__=='__main__':main()
