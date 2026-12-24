"""Fit the original creator's observed silhouette to source-native actor geometry.
The result is a preview projection calibration, not an executable-camera trace.
"""
from pathlib import Path
import json,hashlib
import numpy as np
import cv2
from PIL import Image
from scipy.optimize import differential_evolution
def main(female=False):
    root=Path(__file__).resolve().parents[1];p=root/'tests/recordings/g4-enrollment-ui'
    m=json.loads((root/('assets/creator/female-body/player.json' if female else 'assets/characters/player/player.json')).read_text(encoding='utf8'))
    raw=(root/m['geometry']['path']).read_bytes();clip=m['motion']['clips']['idle'];n=m['motion']['vertex_count']
    motion=np.frombuffer((root/m['motion']['path']).read_bytes(),dtype='<f4',offset=clip['offset_bytes'],count=clip['sample_count']*n*6).reshape(clip['sample_count'],n,6)
    faces=[];at=0
    for d in m['draws']:
        triangles=np.frombuffer(raw,dtype='<u4',count=d['index_count'],offset=d['index_offset']).reshape(-1,3)+at;faces.extend(triangles);at+=d['vertex_count']
    faces=np.array(faces,dtype=np.int32)
    reference=p/('native-creator-female/18-NONE-120.png' if female else 'native-creator/10-NONE-120.png');native=Image.open(reference).convert('RGB');shell=Image.open(p/'creator-upper-shell.png').convert('RGB')
    d=np.abs(np.array(native)[:240].astype(int)-np.array(shell).astype(int)).max(2);target=d>30;target[:36]=False;target[214:]=False;target[:,:135]=False;target[:,265:]=False
    def render(z):
        scale,pitch,yaw,inv,cx,cy,phase=z;frame=int(phase);f=phase-frame;pos=motion[frame,:,:3]*(1-f)+motion[min(frame+1,56),:,:3]*f
        x,y,q=pos.T;y=y-1.;c,s=np.cos(yaw),np.sin(yaw);x,q=c*x+s*q,-s*x+c*q;c,s=np.cos(pitch),np.sin(pitch);y,q=c*y-s*q,s*y+c*q
        factor=scale/(1-inv*q)
        pts=np.round(np.column_stack((cx+x*factor,cy-y*factor))*256).astype(np.int32);im=np.zeros((240,400),np.uint8)
        for tri in pts[faces]:cv2.fillConvexPoly(im,tri,1,shift=8)
        return im.astype(bool)
    def cost(z):
        im=render(z);return 1-(im&target).sum()/(im|target).sum()
    guess=[88,0,0,0,200,120,0];base=cost(guess)
    res=differential_evolution(cost,[(82,94),(-.08,.42),(-.12,.12),(0,.55),(196,202),(116,124),(0,55.99)],popsize=6,maxiter=36,seed=42,polish=False)
    values=res.x.tolist();im=render(values)
    Image.fromarray((np.stack([target,im,im],axis=2)*255).astype('uint8')).save(p/('creator-female-projection-fit.png' if female else 'creator-projection-fit.png'))
    data={'reference_sha256':hashlib.sha256(reference.read_bytes()).hexdigest(),'scale':values[0],'pitch':values[1],'yaw':values[2],'inverse_distance':values[3],'cx':values[4],'cy':values[5],'pose_sample':values[6],'baseline_iou':1-base,'fit_iou':1-res.fun,'scope':'Silhouette fit against original default '+('female' if female else 'male')+' creator screenshot; actual camera controller, material and idle phase not proven.'}
    (p/('creator-female-projection-fit.json' if female else 'creator-projection-fit.json')).write_text(json.dumps(data,indent=2),encoding='utf8');print(json.dumps(data))
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--female',action='store_true');main(p.parse_args().female)
