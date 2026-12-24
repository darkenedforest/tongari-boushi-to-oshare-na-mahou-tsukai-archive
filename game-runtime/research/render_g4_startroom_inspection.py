"""Isolated, offline source-room raster inspection (not the actual browser scene).

Uses native room geometry, source camera matrix, texture coordinates/sampler
wrap and authored vertex color. Dynamic effects, exact PICA blending/lighting,
actor staging and game UI are separate acceptance gates.
"""
from pathlib import Path
import argparse, json, math, sys, subprocess, hashlib
import numpy as np
from PIL import Image
from tempfile import TemporaryDirectory


def clip_near(tri,near=.05):
    poly=[]
    for a,b in zip(tri,np.roll(tri,-1,axis=0)):
        da=-a[2]-near;db=-b[2]-near
        if da>=0:poly.append(a)
        if (da>=0)!=(db>=0):poly.append(a+(b-a)*da/(da-db))
    return [np.array([poly[0],poly[i],poly[i+1]]) for i in range(1,len(poly)-1)]


def coord_wrap(x,mode):
    if mode==0:return np.clip(x,0,1)
    if mode==2:return x-np.floor(x)
    if mode==3:return 1-np.abs(1-np.mod(x,2))
    raise ValueError(('unsupported wrap',mode))


def raster(draws,pose,w=400,h=240):
    img=np.zeros((h,w,4),dtype=np.float64);img[:,:,3]=1;depth=np.full((h,w),np.inf);f=(h/2)/math.tan(math.radians(30)/2);view=np.linalg.inv(pose)
    for d in sorted(draws,key=lambda d:d['blend']):
        v=d['vertices'];p=np.column_stack([v[:,:3],np.ones(len(v))])@view;p=p[:,:3];att=np.column_stack([p,v[:,3:]])
        for ind in d['indices']:
            for a in clip_near(att[ind]):
                z=-a[:,2];x=w/2+f*a[:,0]/z;y=h/2-f*a[:,1]/z
                den=(y[1]-y[2])*(x[0]-x[2])+(x[2]-x[1])*(y[0]-y[2]);
                if abs(den)<1e-9 or d['cull']=='BackFace' and den>0 or d['cull']=='FrontFace' and den<0:continue
                x0=max(0,int(np.floor(x.min())));x1=min(w-1,int(np.ceil(x.max())));y0=max(0,int(np.floor(y.min())));y1=min(h-1,int(np.ceil(y.max())))
                if x0>x1 or y0>y1:continue
                yy,xx=np.mgrid[y0:y1+1,x0:x1+1];xx=xx+.5;yy=yy+.5
                l0=((y[1]-y[2])*(xx-x[2])+(x[2]-x[1])*(yy-y[2]))/den;l1=((y[2]-y[0])*(xx-x[2])+(x[0]-x[2])*(yy-y[2]))/den;l2=1-l0-l1
                weights=np.stack([l0,l1,l2],axis=-1);m=np.all(weights>=-1e-7,axis=-1);recip=weights/z;invz=recip.sum(-1);iz=1/np.maximum(invz,1e-9);localdepth=depth[y0:y1+1,x0:x1+1];m&=(iz<=localdepth+1e-5)
                if not m.any():continue
                c=(recip@a[:,3:])/np.maximum(invz[:,:,None],1e-9);u=coord_wrap(c[:,:,0],d['wrap_u']);v=coord_wrap(c[:,:,1],d['wrap_v']);tex=d['tex'];th,tw,_=tex.shape
                # Raw source upload is bottom-first like the existing runtime GL
                # texture representation. Preserve that convention (no extra flip).
                uf=u*(tw-1);vf=v*(th-1);ua=np.floor(uf).astype(int);va=np.floor(vf).astype(int);ub=np.minimum(tw-1,ua+1);vb=np.minimum(th-1,va+1);du=(uf-ua)[:,:,None];dv=(vf-va)[:,:,None]
                pix=(tex[va,ua]*(1-du)+tex[va,ub]*du)*(1-dv)+(tex[vb,ua]*(1-du)+tex[vb,ub]*du)*dv
                pix=np.clip(pix*c[:,:,2:],0,1);m&=(pix[:,:,3]>=.5 if d['alpha_test'] else pix[:,:,3]>.0)
                if not m.any():continue
                target=img[y0:y1+1,x0:x1+1]
                if d['blend']:
                    alpha=pix[:,:,3:4];target[m]=(pix*alpha+target*(1-alpha))[m]
                else:target[m]=pix[m];target[:,:,3][m]=1;localdepth[m]=iz[m]
    return Image.fromarray((np.clip(img,0,1)*255+.5).astype(np.uint8),'RGBA')


def source_room(report,geometry):
    model=report['models'][0];textures={t['Name']:np.array(Image.frombytes('RGBA',(t['Width'],t['Height']),Path(t['decoded_path']).read_bytes(),'raw','BGRA')).astype(np.float64)/255 for t in report['textures']};out=[]
    for mesh in model['meshes']:
        if not mesh['IsVisible']:continue
        part=dict(model);part['meshes']=[mesh];points,indices,_,_=geometry(part)
        attrs={a['AttrName']['symbol']:a for a in mesh['attributes']};fixed={a['AttrName']['symbol']:a['Vector'][:a['Elements']] for a in mesh['fixed_buffers']}
        def value(v,k,n,default):return fixed[k] if k in fixed else [v[k][c] for c in 'XYZW'[:n]] if k in attrs else default
        uv=np.asarray([value(v,'TexCoord0',2,[0,0]) for v in mesh['decoded_interleaved_vertices']],float);color=np.asarray([value(v,'Color',4,[1,1,1,1]) for v in mesh['decoded_interleaved_vertices']],float);uv=np.tile(uv,(len(mesh['submeshes']),1));color=np.tile(color,(len(mesh['submeshes']),1))
        mat=model['materials'][mesh['MaterialId']];map_=mat['TextureMappers'][0]
        if map_ is None:
            assert mat['Name']=='lambert1';print('Unbound untextured source material omitted:',mat['Name']);continue
        assert map_['TextureReference']['ReferenceName'] in textures
        # Same source-coordinate conversion as the connected room asset packer.
        coord=mat['TextureCoords'][0];assert coord['SourceCoordIndex']==0 and coord['MappingType']['symbol']=='UvCoordinateMap'
        uv*=np.array([coord['Scale']['X'],coord['Scale']['Y']]);angle=coord['Rotation']
        if angle:uv=uv@np.array([[math.cos(angle),math.sin(angle)],[-math.sin(angle),math.cos(angle)]])
        uv+=[coord['Translation']['X'],coord['Translation']['Y']];color[:,3]*=mat['MaterialColor']['DiffuseF']['A'];parm=map_['SourcePicaCommands'][5]
        out.append({'name':mat['Name'],'mesh_node':mesh['MeshNodeName'],'vertices':np.column_stack([points,uv,color]),'indices':indices,'tex':textures[map_['TextureReference']['ReferenceName']],'wrap_u':(parm>>12)&3,'wrap_v':(parm>>8)&3,'blend':mat['FragmentOperation']['BlendMode']['symbol']=='Blend','alpha_test':bool(mat['FragmentShader']['AlphaTestRawCommands'][0]&1),'cull':mat['Rasterization']['FaceCulling']['symbol']})
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);a=p.parse_args();online=a.online.resolve();out=Path(__file__).resolve().parents[1]/'tests/recordings/g4-enrollment-ui/room-camera'
    out.mkdir(parents=True,exist_ok=True)
    sys.path[:0]=[str(online/'Engineering/Research'),str(online/'Engineering/Convert')]
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
    from cgfx_bind_geometry import geometry
    sha=lambda b:hashlib.sha256(b).hexdigest()
    archive,entries=tbaf_members(G4/'model/CharaMake/chara_make_model.tarc')
    assert sha(archive)=='9b7b8f23ee15a131d878f67fefeced41d0d5bc2993e0188dbb6566b86dd1db10'
    room=member(archive,entries['startroom.bcres'])
    if room[0]==0x11:room=decompress_lz11(room)
    assert sha(room)=='db8af892cff1f839458dfc11534d002f77ffc36949b2064c74b13fc36df40e00'
    if not (out/'verification.json').exists():
        subprocess.run([sys.executable,str(Path(__file__).with_name('verify_g4_startroom_camera.py')),str(online)],check=True)
    proof=json.loads((out/'verification.json').read_text())
    assert proof['room_sha256']==sha(room) and proof['best_source']=='startroom_d' and proof['best_frame']==117
    with TemporaryDirectory(prefix='g4-room-raster-') as tmp:
        src=Path(tmp)/'startroom.bcres';dst=src.with_suffix('.json');src.write_bytes(room)
        subprocess.run([str(online/'Checks/InspectCgfx.exe'),str(src),str(dst)],check=True,stdout=subprocess.DEVNULL)
        report=json.loads(dst.read_text(encoding='utf-8-sig'));assert report['source_sha256']==sha(room)
        draws=source_room(report,geometry)
    counts={'draws':len(draws),'triangles':sum(len(d['indices']) for d in draws)}
    assert counts=={'draws':31,'triangles':393};print(counts,flush=True)
    rendered={}
    for frame in [0,117,150]:
        pose=np.array(proof['samples_every_half_frame']['startroom_d'][2*frame]).reshape(4,4);im=raster(draws,pose);im.save(out/f'room-static-{frame}.png');rendered[str(frame)]=sha(im.tobytes());print(frame,rendered[str(frame)],flush=True)
    actual=online/'Checks/G4_Runtime_54b8ab6812d24c6ca139c6b90fcb9574_Step0.png'
    assert sha(actual.read_bytes())=='cf060ded77bd00c79e854d71693a919680e6fd43bfb62f13128abddd3adc72e5'
    native=np.asarray(Image.open(actual).convert('RGB'))[:240].astype(float)
    still=np.asarray(Image.open(out/'room-static-117.png').convert('RGB')).astype(float)
    # Evaluate static architectural areas alone; actor and moving effects excluded.
    rois={'left_wall':(10,5,80,100),'right_wall':(290,10,380,145),'desk_front':(80,184,245,230),'right_floor':(310,190,395,235),'left_table_rim':(63,151,79,167)}
    results={}
    for name,(x0,y0,x1,y1) in rois.items():
        delta=np.abs(native[y0:y1,x0:x1]-still[y0:y1,x0:x1]);mean=float(delta.mean());within=float((delta.max(-1)<=8).mean())
        assert mean<5 and within>=.85,(name,mean,within)
        results[name]={'region':[x0,y0,x1,y1],'mean_abs_rgb':mean,'fraction_all_channels_within_8':within}
    evidence={'room_sha256':sha(room),'native_ref_sha256':sha(actual.read_bytes()),'counts':counts,'rgba_sha256_by_frame':rendered,'static_roi_results':results}
    (out/'static-render-verification.json').write_text(json.dumps(evidence,indent=2),encoding='utf8')
    print(json.dumps(results),flush=True)


if __name__=='__main__':main()
