"""Compose an isolated G4 mall inspection from the original geometry and native camera.
Storefront identities are a provisional visual matching assignment; no source music or new art.
"""
from pathlib import Path
import argparse,json,hashlib,shutil,re,math
import numpy as np
ROOT=Path(__file__).resolve().parents[1]

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--camera',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--spec',type=Path);p.add_argument('--bare',action='store_true');p.add_argument('--extra-camera',type=Path);a=p.parse_args();source=ROOT/'tests/recordings/g4-mall-source-models';out=a.out;out.mkdir(parents=True,exist_ok=True);sha=lambda b:hashlib.sha256(b).hexdigest()
 def put(name,b):
  (out/name).write_bytes(b);return dict(path=name,sha256=sha(b),bytes=len(b))
 camera=json.loads(a.camera.read_text(encoding='utf8'))[0];pose=np.array(camera['pose']);assert np.max(abs(pose[:3,:3]@pose[:3,:3].T-np.eye(3)))<1e-5
 blob=bytearray();textures={};draws=[];instances=[]
 def add(name,rotation,origin,options=None):
  options=options or {};override=None
  if options.get('texture'):
   kind,member=options['texture'];override=json.loads((source/kind/'catalog.json').read_text())['textures'][member];key=override['sha256'];v=(source/override['path']).read_bytes();assert sha(v)==key; textures[key]=dict(put(key+'.rgba',v),width=override['width'],height=override['height'])
  mo=json.loads((source/name/'model.json').read_text());b=(source/mo['geometry']['path']).read_bytes();assert sha(b)==mo['geometry']['sha256'];r=np.asarray(rotation);o=np.asarray(origin);assert np.max(abs(r@r.T-np.eye(3)))<1e-6
  for key,t in mo['textures'].items():
   if key not in textures:
    v=(source/t['path']).read_bytes();assert sha(v)==key; textures[key]=dict(put(key+'.rgba',v),width=t['width'],height=t['height'])
  for d in mo['draws']:
   if options.get('model') and d['model']!=options['model']:continue
   v=np.frombuffer(b,'<f4',count=d['vertex_count']*9,offset=d['vertex_offset']).reshape(-1,9).copy();v[:,:3]=v[:,:3]@r.T+o;vo=len(blob);blob.extend(v.tobytes());io=len(blob);blob.extend(b[d['index_offset']:d['index_offset']+4*d['index_count']]);draws.append(dict(d,vertex_offset=vo,index_offset=io,source_model=name,source_unlit=True,texture=override['sha256'] if override else d['texture']))
  instances.append(dict(name=name,rotation=rotation,origin=origin,source_sha256=mo['source_sha256']))
 identity=[[1,0,0],[0,1,0],[0,0,1]];east=[[0,0,-1],[0,1,0],[1,0,0]];west=[[0,0,1],[0,1,0],[-1,0,0]];add('Concourse',identity,[0,0,0])
 if not a.bare:
  assert a.spec;spec=json.loads(a.spec.read_text());rotations={'east':east,'west':west,'identity':identity,'back':[[-1,0,0],[0,1,0],[0,0,-1]]}
  for row in spec['instances']:add(row['name'],rotations[row['rotation']],row['origin'],row)
 def mvp(p):
  n=.05;far=256.;proj=np.array([[camera['fx'],0,0,0],[0,camera['fy'],0,0],[0,0,(far+n)/(n-far),-1],[0,0,2*far*n/(n-far),0]]);return (np.linalg.inv(p).T@proj).astype('<f4').ravel().tolist()
 # Native initial camera, and source-world look probes at actual main-floor grid positions.
 def look(eye,target):
  e=np.array(eye,float);f=np.array(target,float)-e;f/=np.linalg.norm(f);right=np.cross(f,[0,1,0]);right/=np.linalg.norm(right);up=np.cross(right,f);m=np.eye(4);m[:3,:3]=np.column_stack([right,up,-f]);m[:3,3]=e;return m
 cameras=[pose,look([0,3,-9],[0,1,-24]),look([0,3,-29],[0,0,-45]),look([0,3,-50],[0,0,-67]),look([0,7,-65],[0,0,-20]),look([0,2,-8.5],[12,2,-8.5]),look([0,2,-8.5],[-12,2,-8.5])]
 if a.extra_camera:cameras.append(np.array(json.loads(a.extra_camera.read_text())[0]['pose']))
 renderer=(ROOT/'src/client/renderer.cpp').read_text();shaders={k:re.search(r'const char\* '+k+r'=R"\((.*?)\)";',renderer,re.S).group(1) for k in ('vs','fs')}
 for k,v in shaders.items():put(k+'.glsl',v.encode())
 (out/'scene.json').write_text(json.dumps(dict(schema=2,id='native-mall.inspection',geometry=put('geometry.bin',bytes(blob)),textures=textures,draws=draws,camera_mvp_matrices=[mvp(c) for c in cameras],instances=instances,native_camera=camera,scope='Native geometry only; storefront assignment/lighting/navigation not final'),indent=2),encoding='utf8')
 (out/'index.html').write_text((ROOT/'research/g4_startroom_webgl_inspection.html').read_text().replace('gl.clearColor(0,0,0,1)','gl.clearColor(.20,.32,.49,1)'),encoding='utf8');print('packaged',len(instances),'instances',len(draws),'draws',len(blob),'geometry bytes')
if __name__=='__main__':main()

