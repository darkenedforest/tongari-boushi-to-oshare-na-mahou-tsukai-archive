"""Compare projected source ground layer depth ordering at the observed Emporium pose."""
from pathlib import Path
import argparse,json,math
import numpy as np
p=argparse.ArgumentParser()
p.add_argument('original',type=Path);p.add_argument('adapted',type=Path)
a=p.parse_args()
eye=np.array([60.85,3+35645/4096,7.4+1.5]);fwd=np.array([0,math.sin(-70*math.pi/180),-math.cos(-70*math.pi/180)])
right=np.array([1,0,0]);up=np.cross(right,fwd);focal=1/math.tan(math.radians(18));radius=83148/4096;center=eye[2]+10444/4096
def load(root):
 j=json.loads((root/'scene.json').read_text(encoding='utf8'));b=(root/'geometry.bin').read_bytes()
 d,=[x for x in j['draws'] if x.get('model')=='area210' and x.get('texture')=='ground/map04' and x.get('origin')==[60,0,20]]
 v=np.frombuffer(b,dtype='<f4',count=d['vertex_count']*9,offset=d['vertex_offset']).reshape(-1,9)
 tri=v[np.frombuffer(b,dtype='<u4',count=d['index_count'],offset=d['index_offset']).reshape(-1,3)][:,:,:3].astype(np.float64)
 tri=tri[(np.ptp(tri[:,:,1],axis=1)<.0001)&(np.abs(tri[:,:,1].mean(1)-3)<.1)&(tri[:,:,0].min(1)<64)&(tri[:,:,0].max(1)>60)&(tri[:,:,2].min(1)<11)&(tri[:,:,2].max(1)>5)]
 q=tri.copy();ang=(center-tri[:,:,2])*math.pi/64
 q[:,:,1]=(radius+tri[:,:,1])*np.cos(ang)-radius;q[:,:,2]=center-(radius+tri[:,:,1])*np.sin(ang)
 e1=q[:,1]-q[:,0];e2=q[:,2]-q[:,0];s=eye-q[:,0];cross=np.cross(s,e1)
 return tri,e1,e2,s,cross

def intersect(data,x,y):
 tri,e1,e2,s,cross=data
 direction=fwd+right*(2*x/1280-1)*(1280/720)/focal+up*(1-2*y/720)/focal
 h=np.cross(direction,e2);a=np.einsum('ij,ij->i',e1,h);mask=np.abs(a)>1e-8;den=np.where(mask,a,1)
 u=np.einsum('ij,ij->i',s,h)/den;w=np.einsum('j,ij->i',direction,cross)/den;t=np.einsum('ij,ij->i',e2,cross)/den
 idx=np.flatnonzero(mask&(u>=-1e-6)&(w>=-1e-6)&(u+w<=1+1e-6)&(t>0))
 if len(idx)<2:return None
 levels=tri[idx,:,1].mean(1)
 if levels.max()-levels.min()<.001:return None
 return float(levels[np.argmin(t[idx])]),float(levels.max())

before,after=load(a.original),load(a.adapted)
grid=[(x,y) for y in range(530,631,2) for x in range(700,901,4)]
stats=[]
for label,data in [('before',before),('after',after)]:
 rows=[intersect(data,*p) for p in grid];pairs=[(x,y) for v in rows if v is not None for x,y in [v]]
 bad=[(x,y) for x,y in pairs if y-x>.0005]
 print(label,'overlapping sample rays',len(pairs),'inverted layer samples',len(bad))
 stats.append(len(bad))
assert stats[0]>0 and stats[1]==0,stats
print('PASS curved surface sampling prevents observed lower-layer depth inversions')
