"""Fit a source mall mesh's rooftop to the native title silhouette; no image backdrop."""
from pathlib import Path
import sys,json,hashlib,argparse,math
import numpy as np,cv2
from PIL import Image,ImageDraw
from scipy.optimize import differential_evolution

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);a=p.parse_args();on=a.online.resolve();sys.path.insert(0,str(on/'Engineering/Convert'));from cgfx_bind_geometry import geometry
 root=Path(__file__).resolve().parents[1]/'tests/recordings/g4-enrollment-ui/title-camera';rec=json.loads((root/'models/shopping_mall_out.json').read_text(encoding='utf-8-sig'));verts,tris,_,_=geometry(rec['models'][0]);verts=np.asarray(verts);tris=np.asarray(tris,dtype=np.int32);source=on/'Checks/G4_Runtime_8c19dc8383634628b7200c37de449c19_Step1.png';screen=np.asarray(Image.open(source).convert('RGB'))[:240];sky=(screen[:,0].astype(float)+screen[:,-1].astype(float))/2;diff=np.abs(screen.astype(float)-sky[:,None,:]).max(2)>15;diff[:3]=False;target=np.full(400,100.,float)
 for x in range(400):
  hits=np.where(diff[3:100,x])[0];
  if len(hits): target[x]=hits[0]+3
 # Exclude sides likely covered by trees; sample rooftop between x60 and340.
 xs=np.arange(60,341,3);target=target[xs];cams=json.loads((root/'camera-source.json').read_text());pose=np.array(cams['CamU.bcres']['animations']['title_cam00u']['samples'][-1]).reshape(4,4);view=np.linalg.inv(pose)
 # Min rooftop y of edges as projected; the complete mesh supplies every edge.
 edges=np.unique(np.sort(np.concatenate([tris[:,[0,1]],tris[:,[1,2]],tris[:,[2,0]]]),axis=1),axis=0)
 def project(z):
  ox,oy,oz,fov=z;v=np.column_stack([verts+np.array([ox,oy,oz]),np.ones(len(verts))])@view;depth=-v[:,2];f=120/math.tan(math.radians(fov/2));xy=np.column_stack([200+f*v[:,0]/depth,120-f*v[:,1]/depth]);return xy,depth
 def contour(z):
  xy,depth=project(z)
  if (depth<=.05).any():return np.full(len(xs),500.)
  l=xy[edges[:,0]];r=xy[edges[:,1]];xl=l[:,0,None];xr=r[:,0,None];lo=np.minimum(xl,xr);hi=np.maximum(xl,xr);delta=xr-xl;dx=xs[None,:]-xl
  f=np.divide(dx,delta,out=np.zeros_like(dx),where=np.abs(delta)>1e-8);yy=l[:,1,None]+f*(r[:,1,None]-l[:,1,None]);return np.min(np.where((xs[None,:]>=lo)&(xs[None,:]<=hi),yy,500.),axis=0)
 def cost(z):
  pred=contour(z);return float(np.mean(np.abs(pred-target)))
 res=differential_evolution(cost,[(30,38),(0,5),(34,46),(25,65)],popsize=6,maxiter=45,seed=42,polish=True);z=res.x.tolist();pred=contour(z);xy,depth=project(z);print('fit',z,'MAE',res.fun,flush=True)
 result={'native_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'model_sha256':rec['source_sha256'],'camera':'CamU/title_cam00u endpoint','fit':{'origin':z[:3],'fov':z[3],'mae_px':res.fun},'scope':'source rooftop silhouette fit only; source camera active selection and placement still require visual reconstruction','samples':[{"x":int(x),"native":float(t),"projected":float(q)} for x,t,q in zip(xs,target,pred)]};(root/'mall-camera-fit.json').write_text(json.dumps(result,indent=2),encoding='utf8');im=Image.fromarray(screen).resize((800,480));draw=ImageDraw.Draw(im);draw.line([(int(x)*2,float(y)*2) for x,y in zip(xs,target)],fill='yellow',width=2);draw.line([(int(x)*2,float(y)*2) for x,y in zip(xs,pred)],fill='cyan',width=2);im.save(root/'mall-rooftop-overlay.png')
if __name__=='__main__':main()
