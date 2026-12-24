"""Capture manual creator option changes using original local source, muted and isolated.
Only screenshots and hashed source-witness observations are written to ignored outputs.
"""
from pathlib import Path,PurePosixPath
from tempfile import TemporaryDirectory
import argparse,ctypes as C,hashlib,json,shutil,sys,zipfile
from PIL import Image
import zstandard as zstd

sha=lambda b:hashlib.sha256(b).hexdigest()
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);p.add_argument('--groups',default='hair,face,haircolor,skin,song');p.add_argument('--female',action='store_true');a=p.parse_args();online=a.online.resolve()
    root=Path(__file__).resolve().parents[1];base=root/'tests/recordings/g4-enrollment-ui';out=base/('native-creator-female-options' if a.female else 'native-creator-options');out.mkdir(parents=True,exist_ok=True)
    sys.path.insert(0,str(online/'Engineering/Research'))
    from probe_g4_runtime import Frontend,GameInfo,inventory
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
    from workflow import hash_file
    r=json.loads((online/('Checks/G4_Runtime_ae452ef7540648a098a0d6abbc1612ba.json' if a.female else 'Checks/G4_Runtime_8701feb461e449b2b9f5f12c9438f9b0.json')).read_text(encoding='utf8'))
    state=base/('native-creator-female/creator.state' if a.female else 'native-creator/creator.state');expected_state=json.loads((state.parent/'source-hashes.json').read_text(encoding='utf8'))['creator_state_sha256'] if a.female else '5055e472995bf95a981e4a6c977d5dc1a4e68750f74ccabbde151f25fa5f5fb9';assert hash_file(state)==expected_state
    archive=online/r['user_after_archive']['path'];assert hash_file(archive)==r['user_after_archive']['sha256']
    rom=Path(r['source']['location']);assert hash_file(rom)==r['source']['digest']
    core=next(e for e in r['emulator']['files'] if e['path'].endswith('.dll'));dll=Path(core['path']);assert hash_file(dll)==core['sha256']
    archives={}
    def read(arc,name):
        if arc not in archives:archives[arc]=tbaf_members(G4/'model/char'/arc)
        raw,entries=archives[arc];data=member(raw,entries[name]);return decompress_lz11(data) if data[0]==0x11 else data
    source={};group={}
    def add(g,n,b):
        source[n]=b;group[n]=g
    # Exact nontrivial source data. Use several separate hair witnesses in model data;
    # names alone may be in retained assets or lookup tables.
    for i in range(20):
        name=f'hair_{i:02d}_00';b=read('pc_model_base.tarc',name+'.bcmdl')
        for j,f in enumerate((.55,.65,.75,.85,.90)):
            off=int(len(b)*f);chunk=b[off:off+128]
            if len(set(chunk))>30:add('hair',f'{name}/{j}',chunk)
    import subprocess
    with TemporaryDirectory(prefix='g4-creator-faces-') as tmp:
        work=Path(tmp)
        _,entries=tbaf_members(G4/'model/char/pc_model_facetex.tarc')
        for name in sorted(entries):
            if not name.startswith('faceSetPC') or not name.endswith('.bctex'):continue
            path=work/name;path.write_bytes(read('pc_model_facetex.tarc',name));rep=path.with_suffix('.json')
            subprocess.run([str(online/'Checks/InspectCgfxTextures.exe'),str(path),str(rep)],check=True,stdout=subprocess.DEVNULL)
            info=json.loads(rep.read_text(encoding='utf-8-sig'))['textures'][0];data=Path(info['levels'][0]['native_path']).read_bytes()
            add('face',path.stem,data)
    for g,prefix in [('haircolor','ch00_hair_'),('skin','ch00_skin_')]:
        _,entries=tbaf_members(G4/'model/char/char_wearchnk.tarc')
        for n in sorted(entries):
            if n.startswith(prefix) and n.endswith('.tchnk'):add(g,Path(n).stem,read('char_wearchnk.tarc',n)[16:])
    # Exclude ambiguous identical source witnesses.
    duplicate={sha(b) for b in source.values() if sum(sha(x)==sha(b) for x in source.values())>1}
    source={n:b for n,b in source.items() if sha(b) not in duplicate}
    coords={
        'hair':[(178+x*28,282+y*29) for y in range(2) for x in range(5)],
        'face':[(178+x*28,354+y*29) for y in range(2) for x in range(6)],
        'haircolor':[(84+x*21,295+y*20) for y in range(2) for x in range(4)],
        'skin':[(84+x*21,369+y*20) for y in range(2) for x in range(4)],
        'song':[(178+x*28,425) for x in range(4)]}
    rows={}
    def matches(blob,g):
        assert blob[256:260]==bytes.fromhex('28b52ffd')
        size=zstd.frame_content_size(blob[256:]);assert 0<size<800*1024**2
        data=zstd.ZstdDecompressor().decompress(blob[256:],max_output_size=size)
        return {n:pos for n,b in source.items() if group[n]==g and (pos:=data.find(b))>=0}
    with TemporaryDirectory(prefix='tbo-native-creator-options-') as tmp:
        work=Path(tmp);user=work/'user';user.mkdir()
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():
                pp=PurePosixPath(name);assert not pp.is_absolute() and '..' not in pp.parts and chr(92) not in name and ':' not in name
                dst=user.joinpath(*pp.parts);dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(z.read(name))
        for folder in ('system','save'):(user/folder).mkdir(exist_ok=True)
        original=work/'original.3ds';shutil.copy2(rom,original);assert hash_file(original)==r['source']['digest']
        front=Frontend(dll,user,'OpenGL','enabled');loaded=False;initialized=False
        def frames(n):
            for _ in range(n):
                front.dll.retro_run();front.frame+=1;assert not front.errors and not front.shutdown,(front.errors,front.messages)
        def snapshot(g,key):
            w,h,pitch,data=front.latest;assert (w,h)==(400,480)
            im=Image.frombytes('RGB',(w,h),data,'raw','BGRX',pitch,1);name=f'{g}-{key}.png';im.save(out/name)
            n=front.dll.retro_serialize_size();assert 0<n<512*1024**2
            buf=C.create_string_buffer(n);assert front.dll.retro_serialize(buf,n);blob=buf.raw
            return {'screen':name,'screen_sha256':hash_file(out/name),'state_sha256':sha(blob),'source_matches':matches(blob,g)}
        try:
            assert front.dll.retro_api_version()==1;front.dll.retro_init();initialized=True
            game=GameInfo(str(original).encode(),None,0,None);loaded=bool(front.dll.retro_load_game(C.byref(game)));assert loaded
            if front.hw_reset:front.hw_reset();front.hw_started=True
            blob=state.read_bytes();buffer=C.create_string_buffer(blob)
            for g in a.groups.split(','):
                assert front.dll.retro_unserialize(buffer,len(blob));front.touch=None;frames(20)
                prev=snapshot(g,'baseline');rows[g]=[prev]
                for i,(x,y) in enumerate(coords[g]):
                    front.touch={'x':x,'y':y};frames(4);front.touch=None;frames(46)
                    row=snapshot(g,f'{i:02d}');row['option']=i;row['xy']=[x,y];row['new_witnesses']=sorted(set(row['source_matches'])-set(prev['source_matches']));rows[g].append(row);prev=row
                    print(g,i,row['new_witnesses'],flush=True)
                (out/'evidence.json').write_text(json.dumps({'source_state_sha256':hash_file(state),'source_witnesses':{n:sha(b) for n,b in source.items()},'rows':rows},indent=2),encoding='utf8')
        finally:
            if front.hw_started and front.hw_destroy:front.hw_destroy()
            if loaded:front.dll.retro_unload_game()
            if initialized:front.dll.retro_deinit()
            if front.gl:front.gl.close()
    assert hash_file(rom)==r['source']['digest'] and hash_file(state)==expected_state
if __name__=='__main__':main()
