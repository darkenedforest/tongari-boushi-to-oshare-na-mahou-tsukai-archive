"""Project the two real sides of the observed x72 source boundary."""
from pathlib import Path
import argparse,json,math
import numpy as np
p=argparse.ArgumentParser();p.add_argument('original',type=Path);p.add_argument('adapted',type=Path);a=p.parse_args()
def edges(root,mesh):
 j=json.loads((root/'scene.json').read_text(encoding='utf8'));b=(root/'geometry.bin').read_bytes()
 d,=[x for x in j['draws'] if x.get('model')=='area212' and x.get('mesh')==mesh]
 v=np.frombuffer(b,dtype='<f4',count=d['vertex_count']*9,offset=d['vertex_offset']).reshape(-1,9)
 t=v[np.frombuffer(b,dtype='<u4',count=d['index_count'],offset=d['index_offset']).reshape(-1,3)][:,:,:3]
 result=set()
 for tri in t:
  for a,b in zip(tri,np.roll(tri,-1,axis=0)):
   if a[0]!=72 or b[0]!=72 or a[1]!=3 or b[1]!=3:continue
   lo,hi=sorted((float(a[2]),float(b[2])))
   if lo>=20 and hi<=24 and hi-lo>1e-6:result.add((lo,hi))
 return sorted(result)
def project(zs,cx,cz):
 eye=np.array([cx,3+35645/4096,cz+1.5]);radius=83148/4096;center=eye[2]+10444/4096
 ang=(center-zs)*math.pi/64
 q=np.stack([np.full(len(zs),72.),(radius+3)*np.cos(ang)-radius,center-(radius+3)*np.sin(ang)],1)
 delta=q-eye;forward=np.array([0,math.sin(-70*math.pi/180),-math.cos(-70*math.pi/180)])
 up=np.cross([1,0,0],forward);f=1/math.tan(math.radians(18));depth=delta@forward
 return np.stack([(1+delta[:,0]*f/((1280/720)*depth))*640,(1-(delta@up)*f/depth)*360],1)
for title,root in [('before',a.original),('after',a.adapted)]:
 left=edges(root,'sh_c01');right=edges(root,'sh_c02')
 print(title,'exact boundary segments left/right',len(left),len(right))
 assert left and right and left[0][0]==right[0][0]==20 and left[-1][1]==right[-1][1]==24
 for cx,cz in [(68.5,24.3),(69.9,23.6),(70.7,23.2)]:
  l=project(np.array(sorted({z for e in left for z in e})),cx,cz)
  r=project(np.array(sorted({z for e in right for z in e})),cx,cz)
  delta=r[:,0]-np.interp(r[:,1],l[:,1],l[:,0]);print('pose',cx,cz,'maximum visible opening px',round(float(max(delta)),6))
  if title=='before':assert max(delta)>1
  else:assert max(abs(delta))<1e-6 and left==right
