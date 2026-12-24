"""Reconstruct the native lower creator shell from source BCLYT/BCLIM art.
No captured screenshot is used to construct any pixels. Native capture is only
the visual reference; text, cursor and common confirmation button are separate.
"""
from pathlib import Path
import json, hashlib
from PIL import Image,ImageOps
import numpy as np

def main(female=False):
    root=Path(__file__).resolve().parents[1];base=root/'tests/recordings/g4-enrollment-ui'
    layout=json.loads((base/'source-layouts.json').read_text(encoding='utf8'))
    arc=layout['menu_charmake.tarc'];l=arc['layouts']['charmake_under_bg.bclyt'];folder=base/'menu_charmake'
    canvas=Image.new('RGBA',(320,240)); coords=[]
    def tex(name):
        ref=arc['textures'][name+'.bclim'];im=Image.open(folder/(name+'.png')).convert('RGBA')
        assert hashlib.sha256(im.tobytes()).hexdigest()==ref['rgba_sha256']
        if ref['format']==7:
            a=np.array(im);v=a[:,:,:3];assert not (v&7).any();a[:,:,:3]=v|(v>>5);im=Image.fromarray(a,'RGBA')
        return im
    # The source contains a single quadrant window-frame texture; mirrored
    # corners and edge/centre extension preserve the authored source pixels.
    def frame(name,w,h,fill):
        a=tex(name);q,r=a.size;assert w>=q*2 and h>=r*2
        c=Image.new('RGBA',(w,h),a.getpixel((q-1,r-1)) if fill else (0,0,0,0))
        c.alpha_composite(a,(0,0));c.alpha_composite(ImageOps.mirror(a),(w-q,0))
        c.alpha_composite(ImageOps.flip(a),(0,h-r));c.alpha_composite(ImageOps.mirror(ImageOps.flip(a)),(w-q,h-r))
        for edge,position in [(a.crop((q-1,0,q,r)).resize((w-2*q,r)),(q,0)),(ImageOps.flip(a.crop((q-1,0,q,r))).resize((w-2*q,r)),(q,h-r)),(a.crop((0,r-1,q,r)).resize((q,h-2*r)),(0,r)),(ImageOps.mirror(a.crop((0,r-1,q,r))).resize((q,h-2*r)),(w-q,r))]:
            c.alpha_composite(edge,position)
        return c
    def paste(im,x,y):
        canvas.alpha_composite(im,(round(x-im.width/2),round(y-im.height/2)))
    positions={}
    for p in l['panes']:
        x,y=p['translate'][:2]
        if p['parent'] is not None:
            px,py=coords[p['parent']];x+=px;y+=py
        coords.append((x,y));x,y=160+x,120-y
        if not p['flags']&1:continue
        w,h=map(int,p['size'])
        if p['kind']=='pic1':
            assert p['origin']==4 and p['scale'] in ([1.,1.],[1.,-1.]) and p['rotate']==[0.,0.,0.] and p['vertex_rgba']==[255]*16
            src=tex(Path(p['texture']).stem);tw,th=src.size;u,v,ur,vr,ul,vl,ub,vb=p['uv'];assert v==vr and u==ul and ur==ub and vl==vb
            xx=np.floor((u+(ur-u)*(np.arange(w)+.5)/w)*tw).astype(int)%tw;yy=np.floor((v+(vb-v)*(np.arange(h)+.5)/h)*th).astype(int)%th
            arr=np.array(src)[yy[:,None],xx[None,:]].copy();arr[:,:,3]=(arr[:,:,3].astype('uint32')*p['alpha']+127)//255
            paste(Image.fromarray(arr if p['scale'][1]>0 else arr[::-1],'RGBA'),x,y)
        elif p['kind']=='wnd1':
            if p['name']=='Win_bg_frame':paste(frame('bg_line_17',w,h,False),x,y)
            else:assert p['name'] in ('Win_00','Win_01','Win_02');paste(frame('frame_00',w,h,True),x,y)
        elif p['name'].startswith('Pos_'):
            positions[p['name']]={'x':x,'y':y,'width':w,'height':h}
    canvas.save(base/('creator-female-lower-shell.png' if female else 'creator-lower-shell.png'))
    # Each actual selection uses an authored button texture, not drawn iconography.
    controls={}
    for group,pre,selected in [('hair','hair_g' if female else 'hair_b','face_hair_pink'),('face','face_g' if female else 'face_b','face_hair_pink'),('hcolor','haircolor','color_pink'),('fcolor','facecolor','color_pink'),('song','song','song_pink')]:
        group_pos={n:p for n,p in positions.items() if n.startswith('Pos_'+group+'_')}
        for n,p in group_pos.items():
            number=int(n.rsplit('_',1)[1]);name=f'{pre}_{number:02d}';piece=tex(name);assert piece.size==(32,32)
            paste(piece,p['x'],p['y'])
            if number==0:paste(tex(selected),p['x'],p['y'])
            controls[n]={'texture':name,'selected':selected,**p}
    canvas.save(base/('creator-female-lower-native-art.png' if female else 'creator-lower-native-art.png'))
    (base/('creator-female-lower-controls.json' if female else 'creator-lower-controls.json')).write_text(json.dumps(controls,indent=2),encoding='utf8')
    native=Image.open(base/('native-creator-female/18-NONE-120.png' if female else 'native-creator/10-NONE-120.png')).convert('RGB').crop((40,240,360,480))
    a=np.array(canvas.convert('RGB'));b=np.array(native);mask=np.zeros((240,320),bool)
    for n,p in controls.items():
        if n.endswith('_00'):continue
        t=np.array(tex(p['texture']));x,y=int(p['x'])-16,int(p['y'])-16
        # Ignore overlapping selection borders and native cursor; compare only opaque original icon pixels.
        mask[y:y+32,x:x+32]|=t[:,:,3]==255
    exact=float((a[mask]==b[mask]).all(1).mean());assert exact>.999
    print('opaque source icon pixels exact native match:',int(mask.sum()),round(exact*100,4),'percent')
    print('controls',len(controls),'source-derived only; text, cursor, confirmation not included')
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--female',action='store_true');main(p.parse_args().female)
