"""Package only source title draws that can intersect its exact recovered camera."""
from pathlib import Path
import json,hashlib,shutil
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'tests/recordings/g4-enrollment-ui/title-camera/plaza-webgl';OUT=ROOT/'assets/title'
def main():
 OUT.mkdir(parents=True,exist_ok=True);j=json.loads((SRC/'scene.json').read_text());data=(SRC/j['geometry']['path']).read_bytes();m=np.array(j['camera_mvp_matrices'][0]).reshape(4,4);blob=bytearray();draws=[];textures={}
 def save(name,b):
  p=OUT/name;p.write_bytes(b);return {'path':p.relative_to(ROOT).as_posix(),'sha256':hashlib.sha256(b).hexdigest(),'bytes':len(b)}
 for d in j['draws']:
  count=d['vertex_count'];v=np.frombuffer(data,dtype='<f4',count=count*9,offset=d['vertex_offset']).reshape(-1,9).copy();q=np.column_stack((v[:,:3],np.ones(count)))@m
  if any(np.all(q[:,a]*sign>q[:,3]) for a in range(3) for sign in (-1,1)):continue
  # Native title source mall and autumn tree objects are darker than the raw
  # materials. Calibrated vertex modulation affects only objects, not source floor.
  if not d.get('source_model') or d.get('source_model')=='tree_mall':v[:,5:8]*=[.80,.84,.90]
  vo=len(blob);blob.extend(v.tobytes());io=len(blob);blob.extend(data[d['index_offset']:d['index_offset']+d['index_count']*4]);key=d['texture']
  if key not in textures:
   t=j['textures'][key];textures[key]={**save(t['path'],(SRC/t['path']).read_bytes()),'width':t['width'],'height':t['height']}
  draws.append({**d,'vertex_offset':vo,'index_offset':io})
 scene={'schema':2,'source_game':'g4','source_camera':j['native_camera'],'geometry':save('geometry.bin',bytes(blob)),'textures':textures,'draws':draws,'camera_mvp_matrices':j['camera_mvp_matrices'],'shaders':{k:save(k+'.glsl',(SRC/(k+'.glsl')).read_bytes()) for k in ('vs','fs')},'logo':save('logo.png',(SRC/'title-source-overlay.png').read_bytes()),'sky_gradient':['#1d3165','#5b79aa'],'scope':'Original G4 title camera, terrain and object positions. Calibrated sky and object lighting; dynamic classmates and native star animation still pending.'}
 (OUT/'scene.json').write_text(json.dumps(scene,indent=2),encoding='utf8');print('title pack',len(draws),'visible candidate draws;',len(blob),'geometry bytes;',sum(x['bytes'] for x in textures.values()),'texture bytes')
if __name__=='__main__':main()
