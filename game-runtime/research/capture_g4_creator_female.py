"""Trace the native female enrollment branch from a verified isolated pre-gender state."""
from pathlib import Path,PurePosixPath
from tempfile import TemporaryDirectory
import argparse,ctypes as C,json,shutil,sys,zipfile
from PIL import Image

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);a=p.parse_args();online=a.online.resolve()
    out=Path(__file__).resolve().parents[1]/'tests/recordings/g4-enrollment-ui/native-creator-female';out.mkdir(parents=True,exist_ok=True)
    sys.path.insert(0,str(online/'Engineering/Research'))
    from probe_g4_runtime import Frontend,GameInfo,inventory
    from workflow import hash_file
    r=json.loads((online/'Checks/G4_Runtime_ae452ef7540648a098a0d6abbc1612ba.json').read_text(encoding='utf8'))
    state=online/r['output_state']['path'];assert hash_file(state)==r['output_state']['sha256']=='82a2d1458e55f2cd7b993841f33b5e95ca1a1c3dfc1924cf8a024541c06543c4'
    archive=online/r['user_after_archive']['path'];assert hash_file(archive)==r['user_after_archive']['sha256']
    rom=Path(r['source']['location']);assert hash_file(rom)==r['source']['digest']
    core=next(e for e in r['emulator']['files'] if e['path'].endswith('.dll'));dll=Path(core['path']);assert hash_file(dll)==core['sha256']
    seq=[('NONE',1),('DOWN',6),('NONE',10),('A',6),('NONE',360),('A',6),('NONE',180),('A',6),('NONE',180)]+[('A',6),('NONE',120)]*5
    captures=[]
    with TemporaryDirectory(prefix='tbo-female-enrollment-') as tmp:
        work=Path(tmp);user=work/'user';user.mkdir()
        with zipfile.ZipFile(archive) as z:
            assert set(z.namelist())==set(r['user_after'])
            for name in z.namelist():
                pp=PurePosixPath(name);assert not pp.is_absolute() and '..' not in pp.parts and chr(92) not in name and ':' not in name
                dst=user.joinpath(*pp.parts);dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(z.read(name))
        assert inventory(user)==r['user_after']
        for folder in ('system','save'):(user/folder).mkdir(exist_ok=True)
        original=work/'original.3ds';shutil.copy2(rom,original);assert hash_file(original)==r['source']['digest']
        front=Frontend(dll,user,'OpenGL','enabled');loaded=False;initialized=False
        try:
            assert front.dll.retro_api_version()==1;front.dll.retro_init();initialized=True
            game=GameInfo(str(original).encode(),None,0,None);loaded=bool(front.dll.retro_load_game(C.byref(game)));assert loaded
            if front.hw_reset:front.hw_reset();front.hw_started=True
            blob=state.read_bytes();buffer=C.create_string_buffer(blob);assert front.dll.retro_unserialize(buffer,len(blob))
            for index,(key,frames) in enumerate(seq):
                front.buttons=set() if key=='NONE' else {key}
                for _ in range(frames):
                    front.dll.retro_run();front.frame+=1;assert not front.errors and not front.shutdown,(front.errors,front.messages)
                w,h,pitch,data=front.latest;assert (w,h)==(400,480)
                im=Image.frombytes('RGB',(w,h),data,'raw','BGRX',pitch,1);name=f'{index:02d}-{key}-{frames}.png';im.save(out/name);captures.append({'png':name,'sha256':hash_file(out/name),'key':key,'frames':frames})
                print(name,flush=True)
                if index==8:
                    n=front.dll.retro_serialize_size();assert 0<n<=512*1024**2
                    witness=C.create_string_buffer(n);assert front.dll.retro_serialize(witness,n)
                    (out/'mirror.state').write_bytes(witness.raw)
            size=front.dll.retro_serialize_size();assert 0<size<=512*1024**2
            serial=C.create_string_buffer(size);assert front.dll.retro_serialize(serial,size)
            (out/'creator.state').write_bytes(serial.raw)
        finally:
            if front.hw_started and front.hw_destroy:front.hw_destroy()
            if loaded:front.dll.retro_unload_game()
            if initialized:front.dll.retro_deinit()
            if front.gl:front.gl.close()
    assert hash_file(rom)==r['source']['digest'] and hash_file(state)==r['output_state']['sha256']
    proof={'source_state_sha256':r['output_state']['sha256'],'core_sha256':core['sha256'],'rom_sha256':r['source']['digest'],'archive_sha256':r['user_after_archive']['sha256'],'creator_state_sha256':hash_file(out/'creator.state'),'mirror_state_sha256':hash_file(out/'mirror.state'),'captures':captures,'audio':'discarded by source callbacks; no playback'}
    (out/'source-hashes.json').write_text(json.dumps(proof,indent=2),encoding='utf8')
if __name__=='__main__':main()
