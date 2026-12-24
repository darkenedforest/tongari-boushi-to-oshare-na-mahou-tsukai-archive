"""Conform exact shared vertical-in-plan field edges to their source samples.

An x-constant edge with equal authored y and z endpoints is a common boundary
in the ground mesh. If one adjacent triangle samples the cylindrical transform
more finely than its neighbor, their projected edges separate. Insert only
existing adjacent edge endpoints in the coarse triangle, preserving all source
positions, UV/color interpolation, signed area, and collision. No arbitrary
overlap, fill texture, or change to a nonmatching/raised source edge.
"""
from pathlib import Path
from collections import defaultdict
import hashlib,json
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
AREA=ROOT/'assets/scenes/dorm_exterior'
LABEL='g4_flat_edge_conformance'
SHOP={'area210','area211','area212','area230','area232'}
def sha(b):return hashlib.sha256(b).hexdigest()
def area(t):
    p=t.astype(np.float64)
    return float(np.cross(p[1,:3]-p[0,:3],p[2,:3]-p[0,:3])[1])*.5

def main():
    sf=AREA/'scene.json';gf=AREA/'geometry.bin';scene=json.loads(sf.read_text(encoding='utf8'));old=gf.read_bytes()
    assert sha(old)==scene['geometry']['sha256']
    if LABEL in scene:
        print('Ground edge conformance already applied');return
    assert 'g4_shopping_layer_curve_sampling' in scene
    meshes={};buckets=defaultdict(list)
    for di,d in enumerate(scene['draws']):
        if d.get('field_curve')!=1:continue
        v=np.frombuffer(old,dtype='<f4',count=d['vertex_count']*9,offset=d['vertex_offset']).reshape(-1,9)
        ix=np.frombuffer(old,dtype='<u4',count=d['index_count'],offset=d['index_offset']).reshape(-1,3)
        meshes[di]=(v,ix)
        for ti,tri in enumerate(v[ix]):
            if np.ptp(tri[:,1])>1e-5 or abs(float(tri[0,1])-3)>.00001 or abs(area(tri))<1e-9:continue
            for ei in range(3):
                a,b,c=tri[ei],tri[(ei+1)%3],tri[(ei+2)%3]
                if abs(float(a[0]-b[0]))>1e-6 or abs(float(a[2]-b[2]))<1e-6 or abs(float(c[0]-a[0]))<1e-6:continue
                # Exact representable x and height, not an approximate weld.
                key=(float(a[0]),float(a[1]))
                lo,hi=sorted((float(a[2]),float(b[2])))
                side=1 if c[0]>a[0] else -1
                buckets[key].append((di,ti,ei,lo,hi,side))
    changes=defaultdict(dict);evidence=[]
    def shopping_draw(di):
        d=scene['draws'][di]
        return d.get('model') in SHOP and d.get('texture')=='ground/map04'

    for key,edges in buckets.items():
        for di,ti,ei,lo,hi,side in edges:
            points=set()
            for oi,ot,oe,ol,oh,oside in edges:
                if oside==side or min(hi,oh)-max(lo,ol)<1e-6 or not (shopping_draw(di) or shopping_draw(oi)):continue
                for z in (ol,oh):
                    if lo+1e-6<z<hi-1e-6:points.add(z)
            if points:
                changes[di].setdefault(ti,{})[ei]=sorted(points)
                evidence.append({'mesh':scene['draws'][di]['mesh'],'model':scene['draws'][di]['model'],'origin':scene['draws'][di].get('origin'),'source_triangle':ti,'x':key[0],'y':key[1],'z_interval':[lo,hi],'borrowed_z':sorted(points)})
    # The visible x72 seam was traced to this exact edge, on the grass side.
    witness=[x for x in evidence if x['model']=='area212' and x['mesh']=='sh_c01' and x['x']==72 and x['z_interval']==[20.,24.]]
    assert len(witness)==1 and any(abs(z-23.31220054626465)<1e-6 for z in witness[0]['borrowed_z']),witness
    blob=bytearray(old);stats=[]
    for di,tri_changes in changes.items():
        d=scene['draws'][di];v,ix=meshes[di];newv=list(v);newi=[];seen={x.tobytes():i for i,x in enumerate(v)}
        for ti,ids in enumerate(ix):
            if ti not in tri_changes:newi.append(ids.tolist());continue
            t=v[ids].astype(np.float64);point_ids=tri_changes[ti];original=area(t)
            boundary=[]
            for ei in range(3):
                a,b=t[ei],t[(ei+1)%3];boundary.append(a)
                if ei in point_ids:
                    zs=sorted(point_ids[ei],reverse=bool(a[2]>b[2]))
                    for z in zs:
                        q=a+(b-a)*((z-a[2])/(b[2]-a[2]));q[0]=a[0];q[1]=a[1];q[2]=z;boundary.append(q)
            # A centroid keeps every original boundary segment represented,
            # including if two source edges need added points.
            center=t.mean(0);pieces=[]
            for a,b in zip(boundary,boundary[1:]+boundary[:1]):
                piece=np.asarray([center,a,b],dtype='<f4');ar=area(piece)
                if abs(ar)<1e-10:continue
                assert ar*original>0
                pieces.append(piece)
            assert abs(sum(area(p) for p in pieces)-original)<max(1e-5,abs(original)*2e-5)
            for part in pieces:
                row=[]
                for point in part:
                    key=point.tobytes()
                    if key not in seen:seen[key]=len(newv);newv.append(point)
                    row.append(seen[key])
                newi.append(row)
        d['vertex_offset']=len(blob);d['vertex_count']=len(newv);blob.extend(np.asarray(newv,dtype='<f4').tobytes())
        d['index_offset']=len(blob);d['index_count']=len(newi)*3;blob.extend(np.asarray(newi,dtype='<u4').tobytes())
        stats.append({'model':d['model'],'mesh':d['mesh'],'origin':d.get('origin'),'source_triangles':len(ix),'changed_triangles':len(tri_changes),'result_triangles':len(newi)})
    # Replace the intermediate append-only geometry with just the current draw
    # ranges. All draw bytes remain identical, obsolete copies never ship.
    compact=bytearray()
    for d in scene['draws']:
        stride=d.get('vertex_stride',9)
        for off,count,size in [('vertex_offset','vertex_count',stride*4),('index_offset','index_count',4)]:
            start=d[off];length=d[count]*size
            chunk=blob[start:start+length];assert len(chunk)==length
            d[off]=len(compact);compact.extend(chunk)
    reclaimed=len(blob)-len(compact)
    assert reclaimed>=0
    blob=compact
    scene['counts']['triangles']=sum(d['index_count']//3 for d in scene['draws'])
    scene[LABEL]={'source_geometry_sha256':sha(old),'geometry_sha256':sha(blob),'witness':witness,'draws':stats,'matched_edges':len(evidence),'obsolete_geometry_bytes_removed':reclaimed,'scope':'Exact collinear flat y3 boundary samples adjacent to the five shopping-paving draws only. No terrain height or collision edit.'}
    scene['geometry'].update(sha256=sha(blob),bytes=len(blob))
    gf.write_bytes(blob);sf.write_text(json.dumps(scene,indent=2)+'\n',encoding='utf8')
    print(json.dumps(scene[LABEL],indent=2))

if __name__=='__main__':main()
