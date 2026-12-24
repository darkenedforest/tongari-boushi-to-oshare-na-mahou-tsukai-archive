"""Pack independent source-native appearance assets for the source creator.
A selected hair geometry is combined with existing stock body meshes; independent
faces, skin and hair color textures avoid multiplying full avatar combinations.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse,hashlib,json,shutil,struct,subprocess,sys
import numpy as np
import fit_g4_creator_projection
from PIL import Image
sha=lambda b:hashlib.sha256(b).hexdigest()
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);p.add_argument('--female',action='store_true');a=p.parse_args();on=a.online.resolve()
    root=Path(__file__).resolve().parents[1];base=root/'tests/recordings/g4-enrollment-ui';out=root/'assets/creator';folder=out/'textures';folder.mkdir(parents=True,exist_ok=True)
    mapping=json.loads((base/('creator-female-source-options.json' if a.female else 'creator-male-source-options.json')).read_text(encoding='utf8'));player_path=root/('assets/creator/female-body/player.json' if a.female else 'assets/characters/player/player.json');player=json.loads(player_path.read_text(encoding='utf8'));default_hair='hair_03_00' if a.female else 'hair_02_00'
    sys.path.insert(0,str(on/'Engineering/Research'))
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
    archives={}
    def read(arc,name):
        if arc not in archives:archives[arc]=tbaf_members(G4/'model/char'/arc)
        raw,entries=archives[arc];b=member(raw,entries[name]);return decompress_lz11(b) if b[0]==0x11 else b
    def record(name,im,source):
        data=im.tobytes();path=folder/(name+'.rgba');path.write_bytes(data)
        return {'path':path.relative_to(root).as_posix(),'sha256':sha(data),'width':im.width,'height':im.height,'source_sha256':sha(source)}
    textures={}
    with TemporaryDirectory(prefix='creator-appearance-') as tmp:
        work=Path(tmp);dll=work/'CGFXModel.dll';shutil.copy2(on/'Checks/CGFXModel.dll',dll);dec=work/'DecodeTchnk.exe'
        subprocess.run([r'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe','/nologo','/target:exe',f'/reference:{dll}',f'/out:{dec}',str(root/'research/decode_g4_tchnk.cs')],check=True,stdout=subprocess.DEVNULL)
        for group in ('face','skin','haircolor'):
            textures[group]={}
            for item in mapping[group].values():
                name=item['source'];ext='.bctex' if group=='face' else '.tchnk';src=read('pc_model_facetex.tarc' if group=='face' else 'char_wearchnk.tarc',name+ext);path=work/(name+ext);path.write_bytes(src)
                if group=='face':
                    rep=work/(name+'.json');subprocess.run([str(on/'Checks/InspectCgfxTextures.exe'),str(path),str(rep)],check=True,stdout=subprocess.DEVNULL)
                    info=json.loads(rep.read_text(encoding='utf-8-sig'))['textures'][0];print(name,info['Name'],flush=True);assert info['Name'].startswith('c00_face00');im=Image.frombytes('RGBA',(info['Width'],info['Height']),Path(info['levels'][0]['decoded_path']).read_bytes(),'raw','BGRA')
                else:
                    subprocess.run([str(dec),str(path)],check=True,stdout=subprocess.DEVNULL);_,w,h,_=struct.unpack_from('<4I',src);im=Image.frombytes('RGBA',(w,h),Path(str(path)+'.bgra').read_bytes(),'raw','BGRA');assert im.size==((64,64) if group=='skin' else (32,32))
                textures[group][name]=record(name,im,src)
    def data(ref):
        b=(root/ref['path']).read_bytes();assert sha(b)==ref['sha256'];return b
    assert data(textures['face']['faceSetPC000'])==data(player['textures']['face'])
    skin=Image.frombytes('RGBA',(64,64),data(textures['skin']['ch00_skin_01']));hair=Image.frombytes('RGBA',(32,32),data(textures['haircolor']['ch00_hair_00']));skin.paste(hair,(32,32));assert skin.tobytes()==data(player['textures']['skin'])
    hair_refs={}
    for c in mapping['hair'].values():
        name=c['source'];path=out/'hair'/name/'player.json';meta=json.loads(path.read_text(encoding='utf8'))
        assert meta['source_world_scale']==player['source_world_scale'] and all(d['mesh']==name for d in meta['draws'])
        for clip,c in meta['motion']['clips'].items():
            ref=player['motion']['clips'][clip]
            assert all(c[k]==ref[k] for k in ('source_sha256','sample_count','loop_samples','new_runtime_samples_per_second')) and c['source_endpoint_error']==0
        geom=data(meta['geometry']);motion=data(meta['motion']);assert len(motion)==sum(c['sample_count'] for c in meta['motion']['clips'].values())*meta['motion']['sample_stride_bytes']
        if name==default_hair:
            # Verify every default hair vertex/index and every gait sample
            # exactly against the already shipped-in-preview stock avatar.
            old_geom=data(player['geometry']);old_motion=data(player['motion']);offsets=[];offset=0;old_draw=[]
            for d in player['draws']:
                if d['mesh']==name:offsets.extend(range(offset,offset+d['vertex_count']));old_draw.append(d)
                offset+=d['vertex_count']
            assert len(old_draw)==len(meta['draws']) and len(offsets)==meta['motion']['vertex_count']
            for old,new in zip(old_draw,meta['draws']):
                for k in ('vertex_count','index_count','vertex_stride'):assert old[k]==new[k]
                for off,n in [('vertex_offset',new['vertex_count']*new['vertex_stride']*4),('index_offset',new['index_count']*4)]:
                    assert old_geom[old[off]:old[off]+n]==geom[new[off]:new[off]+n]
            for gait,c in meta['motion']['clips'].items():
                ref=player['motion']['clips'][gait];n=c['sample_count'];full=np.frombuffer(old_motion,dtype='<f4',count=n*player['motion']['vertex_count']*6,offset=ref['offset_bytes']).reshape(n,player['motion']['vertex_count'],6)
                subset=np.frombuffer(motion,dtype='<f4',count=n*len(offsets)*6,offset=c['offset_bytes']).reshape(n,len(offsets),6)
                assert np.array_equal(full[:,offsets,:],subset),gait
        hair_refs[name]={'path':path.relative_to(root).as_posix(),'sha256':sha(path.read_bytes()),'vertices':meta['motion']['vertex_count'],'triangles':meta['counts']['triangles']}
    fit_g4_creator_projection.main(a.female);projection=json.loads((base/('creator-female-projection-fit.json' if a.female else 'creator-projection-fit.json')).read_text(encoding='utf8'))
    manifest={'schema':1,'projection':projection,'hair':hair_refs,'textures':textures,'body_scale':player['source_world_scale'],'skin_atlas':{'size':[64,64],'hair_patch':[32,32,32,32]},'voice_controller':'not implemented; UI selection only'}
    if a.female:
        # The default hair is already an independent source model; avoid packing
        # its same geometry and gait samples a second time in the female base.
        import copy
        body=copy.deepcopy(player);geometry=bytearray();indices=[];offset=0;draws=[];old_geom=data(player['geometry']);old_motion=data(player['motion'])
        for d in player['draws']:
            n=d['vertex_count'];
            if not d['mesh'].startswith('hair_'):
                indices.extend(range(offset,offset+n));new=copy.deepcopy(d);new['vertex_offset']=len(geometry);geometry.extend(old_geom[d['vertex_offset']:d['vertex_offset']+n*d['vertex_stride']*4]);new['index_offset']=len(geometry);geometry.extend(old_geom[d['index_offset']:d['index_offset']+d['index_count']*4]);draws.append(new)
            offset+=n
        motions=bytearray();body['draws']=draws;body['counts']['meshes']=len(draws);body['counts']['triangles']=sum(d['index_count']//3 for d in draws)
        for gait,c in body['motion']['clips'].items():
            ref=player['motion']['clips'][gait];n=c['sample_count'];full=np.frombuffer(old_motion,dtype='<f4',count=n*player['motion']['vertex_count']*6,offset=ref['offset_bytes']).reshape(n,player['motion']['vertex_count'],6);subset=full[:,indices,:].copy();c['offset_bytes']=len(motions);motions.extend(subset.tobytes())
        def store(name,b):
            path=out/'female-body'/name;path.write_bytes(b);return {'path':path.relative_to(root).as_posix(),'sha256':sha(b),'bytes':len(b)}
        body['geometry']=store('runtime-geometry.bin',bytes(geometry));body['motion'].update(store('runtime-motion.bin',bytes(motions)),vertex_count=len(indices),sample_stride_bytes=len(indices)*6*4)
        # Base face/skin are byte-identical to the already packaged male stock;
        # retain source-cloth only as distinct female asset.
        stock=json.loads((root/'assets/characters/player/player.json').read_text(encoding='utf8'))
        for name in ('face','skin'):
            assert data(stock['textures'][name])==data(player['textures'][name]);body['textures'][name]=stock['textures'][name]
        path=out/'female-body/runtime.json';path.write_text(json.dumps(body,indent=2),encoding='utf8');manifest['body']={'path':path.relative_to(root).as_posix(),'sha256':sha(path.read_bytes())};assert len(indices)<player['motion']['vertex_count']
        print('Female body excluding duplicate hair:',len(indices),'vertices',len(motions),'motion bytes')
    (out/('female-appearance.json' if a.female else 'appearance.json')).write_text(json.dumps(manifest,indent=2),encoding='utf8')
    print('PASS: independent',len(hair_refs),'hairstyles',sum(len(v) for v in textures.values()),'textures; default geometry and all gait frames identical, default face/skin bytes identical')
if __name__=='__main__':main()
