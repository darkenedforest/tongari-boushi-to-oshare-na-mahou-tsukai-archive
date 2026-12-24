"""Capture original G4 title scene cycle in an isolated muted native emulator.

Never writes to the sibling project's active task, save directory or ROM.
Only local (ignored) screenshots and exact sample-state witnesses are written.
"""
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
import argparse, ctypes as C, hashlib, json, shutil, sys, zipfile, struct, re, zstandard as zstd
from PIL import Image

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);p.add_argument('--intro',action='store_true');a=p.parse_args();online=a.online.resolve()
    out=Path(__file__).resolve().parents[1]/'tests/recordings/g4-enrollment-ui/title-camera/native-actor-trace';out.mkdir(parents=True,exist_ok=True);assert not a.intro
    sys.path.insert(0,str(online/'Engineering/Research'))
    from probe_g4_runtime import Frontend, GameInfo, inventory
    from workflow import hash_file
    original_report=online/'Checks/G4_Runtime_8c19dc8383634628b7200c37de449c19.json';r=json.loads(original_report.read_text(encoding='utf8'))
    state_key='input_state' if a.intro else 'output_state';user_key='user_before' if a.intro else 'user_after';state=online/r[state_key]['path']
    assert hash_file(state)==r[state_key]['sha256']==('b30e30eeb885d5d48e97f57653ee6b3fcb8de74c6c79b899e910874833a0c3e4' if a.intro else '6494a0b6877fa0941a92ac86fae6fbe94a520e82fc5c022ae1c2d6645997c3fb')
    archive=online/r[user_key+'_archive']['path'];assert hash_file(archive)==r[user_key+'_archive']['sha256']
    rom=Path(r['source']['location']);assert hash_file(rom)==r['source']['digest']
    core=next(e for e in r['emulator']['files'] if e['path'].endswith('.dll'));dll=Path(core['path']);assert hash_file(dll)==core['sha256']
    frames=([1,6]+list(range(30,1201,30)) if a.intro else [1]+list(range(120,3601,120)));states=set(frames);captures={}
    with TemporaryDirectory(prefix='tbo-title-native-motion-') as tmp:
        work=Path(tmp);user=work/'user';user.mkdir()
        with zipfile.ZipFile(archive) as z:
            assert set(z.namelist())==set(r[user_key])
            for name in z.namelist():
                pp=PurePosixPath(name);assert not pp.is_absolute() and '..' not in pp.parts and '\\' not in name and ':' not in name
                data=z.read(name);assert hashlib.sha256(data).hexdigest()==r[user_key][name]['sha256']
                dst=user.joinpath(*pp.parts);dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(data)
        assert inventory(user)==r[user_key]
        for folder in ('system','save'):(user/folder).mkdir(exist_ok=True)
        original=work/'original.cci';shutil.copy2(rom,original);assert hash_file(original)==r['source']['digest']
        front=Frontend(dll,user,'OpenGL','enabled');loaded=False;initialized=False
        try:
            assert front.dll.retro_api_version()==1;front.dll.retro_init();initialized=True
            game=GameInfo(str(original).encode(),None,0,None);loaded=bool(front.dll.retro_load_game(C.byref(game)));assert loaded
            if front.hw_reset:front.hw_reset();front.hw_started=True
            blob=state.read_bytes();buffer=C.create_string_buffer(blob);assert front.dll.retro_unserialize(buffer,len(blob))
            for n in range(1,frames[-1]+1):
                front.buttons={'A'} if a.intro and n<=6 else set();front.dll.retro_run();front.frame+=1;assert not front.errors and not front.shutdown,(front.errors,front.messages)
                if n in frames:
                    w,h,pitch,data=front.latest;assert (w,h)==(400,480)
                    im=Image.frombytes('RGB',(w,h),data,'raw','BGRX',pitch,1);name=f'native-{n:03d}.png';im.save(out/name);captures[str(n)]={'png':name,'sha256':hash_file(out/name)}
                if n in states:
                    size=front.dll.retro_serialize_size();assert 0<size<=512*1024**2
                    serial=C.create_string_buffer(size);assert front.dll.retro_serialize(serial,size)
                    raw=serial.raw; d=zstd.ZstdDecompressor().decompress(raw[256:]);anchor=d.find(b'npc1101.bcmdl');assert anchor>=0
                    models=sorted(set(m.group().decode() for m in re.finditer(rb'npc[0-9]{4}\.bcmdl',d)))
                    offsets=(-495016,-494952,-494904,-483780,-483240,-483176,-483128)
                    matrices={str(o):struct.unpack_from('<12f',d,anchor+o) for o in offsets}
                    captures[str(n)].update(state_sha256=hashlib.sha256(raw).hexdigest(),anchor=anchor,models=models,matrices=matrices)
                    (out/'actor-trace-partial.json').write_text(json.dumps(captures,indent=2),encoding='utf8')
                    print(n,models,matrices['-495016'][3::4],flush=True)
            assert front.video_count==frames[-1] and front.gl and not front.errors
        finally:
            if front.hw_started and front.hw_destroy:front.hw_destroy()
            if loaded:front.dll.retro_unload_game()
            if initialized:front.dll.retro_deinit()
            if front.gl:front.gl.close()
    assert hash_file(rom)==r['source']['digest'] and hash_file(state)==r[state_key]['sha256']
    proof={'original_state_sha256':r[state_key]['sha256'],'native_core_sha256':core['sha256'],'userdata_before_sha256':r[user_key+'_archive']['sha256'],'source_rom_unchanged':True,'frames':captures,'audio':'discarded by source frontend callbacks; no playback','buttons':'A for six frames then none' if a.intro else 'none'}
    (out/'capture-report.json').write_text(json.dumps(proof,indent=2),encoding='utf8');print('native title actor trace frames',len(captures),'states',len(states))
if __name__=='__main__':main()
