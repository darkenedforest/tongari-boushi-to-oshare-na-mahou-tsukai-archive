"""Reconstruct original 400x240 upper creator UI from authored layout/source art.
The center is transparent to the actual live model overlay, not a screenshot.
"""
from pathlib import Path
import json,hashlib
from PIL import Image,ImageOps
import numpy as np
sha=lambda b:hashlib.sha256(b).hexdigest()
def main():
    root=Path(__file__).resolve().parents[1];base=root/'tests/recordings/g4-enrollment-ui';folder=base/'menu_charmake'
    arc=json.loads((base/'source-layouts.json').read_text(encoding='utf8'))['menu_charmake.tarc'];layout=arc['layouts']['charmake_bg.bclyt']
    canvas=Image.new('RGBA',(400,240));positions=[];anchors={}
    def tex(name):
        p=folder/(name+'.png');im=Image.open(p).convert('RGBA');assert sha(im.tobytes())==arc['textures'][name+'.bclim']['rgba_sha256'];return im
    def paste(im,x,y):
        canvas.alpha_composite(im,(round(x-im.width/2),round(y-im.height/2)))
    def outline(w,h):
        a=tex('bg_line_17');q,r=a.size;c=Image.new('RGBA',(w,h))
        for im,xy in [(a,(0,0)),(ImageOps.mirror(a),(w-q,0)),(ImageOps.flip(a),(0,h-r)),(ImageOps.flip(ImageOps.mirror(a)),(w-q,h-r))]:c.alpha_composite(im,xy)
        for edge,xy in [(a.crop((q-1,0,q,r)).resize((w-2*q,r)),(q,0)),(ImageOps.flip(a.crop((q-1,0,q,r))).resize((w-2*q,r)),(q,h-r)),(a.crop((0,r-1,q,r)).resize((q,h-2*r)),(0,r)),(ImageOps.mirror(a.crop((0,r-1,q,r))).resize((q,h-2*r)),(w-q,r))]:c.alpha_composite(edge,xy)
        return c
    for p in layout['panes']:
        x,y=p['translate'][:2]
        if p['parent'] is not None:px,py=positions[p['parent']];x+=px;y+=py
        positions.append((x,y));x,y=200+x,120-y
        if not p['flags']&1:continue
        w,h=map(int,p['size'])
        if p['kind']=='pic1':
            assert p['origin']==4 and p['vertex_rgba']==[255]*16 and p['rotate'][:2]==[0.,0.] and abs(p['scale'][0])==abs(p['scale'][1])==1
            im=tex(Path(p['texture']).stem);tw,th=im.size;u,v,ur,vr,ul,vl,ub,vb=p['uv'];assert v==vr and u==ul and ur==ub and vl==vb
            xx=np.floor((u+(ur-u)*(np.arange(w)+.5)/w)*tw).astype(int)%tw;yy=np.floor((v+(vb-v)*(np.arange(h)+.5)/h)*th).astype(int)%th
            arr=np.array(im)[yy[:,None],xx[None,:]].copy();arr[:,:,3]=(arr[:,:,3].astype('uint32')*p['alpha']+127)//255
            if p['scale'][0]<0:arr=arr[:,::-1]
            if p['scale'][1]<0:arr=arr[::-1]
            im=Image.fromarray(arr,'RGBA')
            if p['rotate'][2]:im=im.rotate(p['rotate'][2],resample=Image.Resampling.BILINEAR,expand=True)
            paste(im,x,y)
        elif p['kind']=='wnd1':
            if p['name']=='Win_bg_frame_00':paste(outline(w,h),x,y)
            else:
                assert p['name']=='Win_bg_frame_01' and (w,h)==(400,240)
                a=tex('corde_frame');assert a.size==(64,64)
                for im,xy in [(ImageOps.flip(a),(0,0)),(ImageOps.flip(ImageOps.mirror(a)),(336,0)),(a,(0,176)),(ImageOps.mirror(a),(336,176))]:canvas.alpha_composite(im,xy)
        elif p['kind']=='txt1' or p['name'].startswith(('Nul_','Pos_')):anchors[p['name']]={'x':x,'y':y,'width':w,'height':h}
    canvas.save(base/'creator-upper-shell.png')
    (base/'creator-upper-anchors.json').write_text(json.dumps(anchors,indent=2),encoding='utf8')
    # Verify opaque source yellow corner art in all four native locations.
    b=np.array(Image.open(base/'native-creator/10-NONE-120.png').convert('RGB'))[:240];a=tex('corde_frame')
    for im,(x,y) in [(ImageOps.flip(a),(0,0)),(ImageOps.flip(ImageOps.mirror(a)),(336,0)),(a,(0,176)),(ImageOps.mirror(a),(336,176))]:
        c=np.array(im);m=c[:,:,3]==255;assert np.array_equal(b[y:y+64,x:x+64][m],c[:,:,:3][m])
    print('upper creator authored shell and exact four corner pixel witnesses verified')
if __name__=='__main__':main()
