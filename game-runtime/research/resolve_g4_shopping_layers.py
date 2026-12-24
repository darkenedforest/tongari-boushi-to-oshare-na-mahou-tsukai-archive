"""Preserve source paving layers when projecting them onto the curved field.

The GPU evaluates the nonlinear field curve only at vertices. Two authored
flat layers, 7mm apart, can cross after interpolation when tessellated at
different intervals. Subdivide only the flat shopping-square ground layers
on a common quarter-unit z grid; same planar positions, source UVs, colors,
winding and collision. No source material/height is replaced.
"""
from pathlib import Path
import hashlib,json,math
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
AREA=ROOT/'assets/scenes/dorm_exterior'
STEP=.25
LABEL='g4_shopping_layer_curve_sampling'
MODELS={'area230','area232','area210','area211','area212'}

def sha(data):return hashlib.sha256(data).hexdigest()

def split_clip(poly,z,keep_left):
    out=[]
    for a,b in zip(poly,np.roll(poly,-1,axis=0)):
        ia=a[2]<=z if keep_left else a[2]>=z
        ib=b[2]<=z if keep_left else b[2]>=z
        if ia:out.append(a)
        if ia!=ib:
            low,high=(a,b) if a[2]<b[2] else (b,a)
            q=low+(high-low)*((z-low[2])/(high[2]-low[2]));q[2]=z
            out.append(q)
    return np.asarray(out,dtype=np.float64)

def area(t):
    d=t[1,:3]-t[0,:3];e=t[2,:3]-t[0,:3]
    return float(np.cross(d,e)[1])*.5

def split_triangle(t):
    t=t.astype(np.float64)
    lo,hi=t[:,2].min(),t[:,2].max()
    first=math.floor(lo/STEP);last=math.ceil(hi/STEP)
    if last-first<=1:return [t.astype('<f4')]
    parts=[];original=area(t)
    if abs(original)<1e-10:return [t.astype('<f4')]
    for k in range(first,last):
        q=split_clip(t,k*STEP,False)
        if len(q)<3:continue
        q=split_clip(q,(k+1)*STEP,True)
        if len(q)<3:continue
        for n in range(1,len(q)-1):
            p=np.array([q[0],q[n],q[n+1]],dtype='<f4')
            a=area(p.astype(np.float64))
            if abs(a)<1e-10:continue
            assert a*original>0
            assert np.ptp(p[:,2])<=STEP+1e-5
            parts.append(p)
    assert parts and abs(sum(area(x.astype(np.float64)) for x in parts)-original)<max(1e-5,abs(original)*2e-5),(original,sum(area(x.astype(np.float64)) for x in parts),t[:,:3].tolist())
    return parts

def main():
    sf=AREA/'scene.json';gf=AREA/'geometry.bin';scene=json.loads(sf.read_text(encoding='utf8'));old=gf.read_bytes()
    assert sha(old)==scene['geometry']['sha256']
    if LABEL in scene:
        print('Shopping curve sampling already adapted',scene[LABEL]);return
    blob=bytearray(old);proof=[]
    for draw in scene['draws']:
        if draw.get('model') not in MODELS or draw.get('texture')!='ground/map04' or draw.get('field_curve')!=1:continue
        v=np.frombuffer(old,dtype='<f4',count=draw['vertex_count']*9,offset=draw['vertex_offset']).reshape(-1,9)
        ix=np.frombuffer(old,dtype='<u4',count=draw['index_count'],offset=draw['index_offset']).reshape(-1,3)
        t=v[ix]
        selected=(np.ptp(t[:,:,1],axis=1)<.0001)&(np.abs(t[:,:,1].mean(1)-3)<.1)&(np.ptp(t[:,:,2],axis=1)>STEP)
        newv=list(v);newi=[];seen={x.tobytes():i for i,x in enumerate(v)}
        count=0
        for i,triangle in enumerate(t):
            if not selected[i]:
                newi.append(ix[i].tolist());continue
            parts=split_triangle(triangle);count+=len(parts)
            for part in parts:
                row=[]
                for point in part:
                    key=point.tobytes()
                    if key not in seen:seen[key]=len(newv);newv.append(point)
                    row.append(seen[key])
                newi.append(row)
        old_tri=len(ix);draw['vertex_offset']=len(blob);draw['vertex_count']=len(newv);blob.extend(np.asarray(newv,dtype='<f4').tobytes())
        draw['index_offset']=len(blob);draw['index_count']=len(newi)*3;blob.extend(np.asarray(newi,dtype='<u4').tobytes())
        proof.append({'model':draw['model'],'origin':draw['origin'],'original_triangles':old_tri,'selected_flat_triangles':int(sum(selected)),'replacement_triangles':count,'result_triangles':len(newi)})
    assert {x['model'] for x in proof}==MODELS
    scene['counts']['triangles']=sum(d['index_count']//3 for d in scene['draws'])
    scene[LABEL]={'z_step':STEP,'source_geometry_sha256':sha(old),'new_geometry_sha256':sha(blob),'proof':proof,'scope':'Flat source surface subdivision only; original logical surface and collision unchanged.'}
    scene['geometry'].update(sha256=sha(blob),bytes=len(blob))
    gf.write_bytes(blob);sf.write_text(json.dumps(scene,indent=2)+'\n',encoding='utf8')
    print(json.dumps(scene[LABEL],indent=2))

if __name__=='__main__':main()
