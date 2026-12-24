"""Record existing authorized local game audio from the native core callbacks, with no speaker playback.
No music is generated, transcribed, reconstructed or fetched; no source file is published.
"""
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
import argparse,ctypes as C,hashlib,json,shutil,sys,zipfile,wave,struct
import numpy as np
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);p.add_argument('out',type=Path);p.add_argument('--frames',type=int,default=4200);a=p.parse_args();on=a.online.resolve();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
 sys.path.insert(0,str(on/'Engineering/Research'))
 from probe_g4_runtime import Frontend,GameInfo,AVInfo,AUDIO,BATCH,inventory
 from workflow import hash_file
 r=json.loads((on/'Checks/G4_Runtime_8c19dc8383634628b7200c37de449c19.json').read_text());state=on/r['input_state']['path'];archive=on/r['user_before_archive']['path'];rom=Path(r['source']['location']);dllrec=next(e for e in r['emulator']['files'] if e['path'].endswith('.dll'));dll=Path(dllrec['path'])
 assert hash_file(state)==r['input_state']['sha256']=='b30e30eeb885d5d48e97f57653ee6b3fcb8de74c6c79b899e910874833a0c3e4'
 assert hash_file(archive)==r['user_before_archive']['sha256'] and hash_file(rom)==r['source']['digest'] and hash_file(dll)==dllrec['sha256'];chunks=[];frames=[]
 with TemporaryDirectory(prefix='tbo-original-title-audio-') as td:
  work=Path(td);user=work/'user';user.mkdir()
  with zipfile.ZipFile(archive) as z:
   assert set(z.namelist())==set(r['user_before'])
   for name in z.namelist():
    pp=PurePosixPath(name);assert not pp.is_absolute() and '..' not in pp.parts and ':' not in name
    data=z.read(name);assert hashlib.sha256(data).hexdigest()==r['user_before'][name]['sha256']
    dst=user.joinpath(*pp.parts);dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(data)
  assert inventory(user)==r['user_before']
  for folder in ('system','save'):(user/folder).mkdir(exist_ok=True)
  original=work/'original.cci';shutil.copy2(rom,original);assert hash_file(original)==r['source']['digest']
  front=Frontend(dll,user,'OpenGL','enabled');loaded=initialized=False
  def sample(left,right):chunks.append(struct.pack('<hh',left,right))
  def batch(ptr,n):chunks.append(C.string_at(ptr,n*4));return n
  cb1,cb2=AUDIO(sample),BATCH(batch);front.dll.retro_set_audio_sample(cb1);front.dll.retro_set_audio_sample_batch(cb2)
  try:
   assert front.dll.retro_api_version()==1;front.dll.retro_init();initialized=True
   game=GameInfo(str(original).encode(),None,0,None);loaded=bool(front.dll.retro_load_game(C.byref(game)));assert loaded
   if front.hw_reset:front.hw_reset();front.hw_started=True
   info=AVInfo();front.dll.retro_get_system_av_info(C.byref(info));rate=round(info.timing.sample_rate);assert rate>0
   data=state.read_bytes();buffer=C.create_string_buffer(data);assert front.dll.retro_unserialize(buffer,len(data));print('native rate',rate,'fps',info.timing.fps,flush=True)
   for n in range(1,a.frames+1):
    front.buttons={'A'} if n<=6 else set();front.dll.retro_run();front.frame+=1;assert not front.errors and not front.shutdown
    if n%300==0:print(n,'samples',sum(len(c) for c in chunks)//4,flush=True)
  finally:
   if front.hw_started and front.hw_destroy:front.hw_destroy()
   if loaded:front.dll.retro_unload_game()
   if initialized:front.dll.retro_deinit()
   if front.gl:front.gl.close()
 assert hash_file(rom)==r['source']['digest'] and hash_file(state)==r['input_state']['sha256'] and hash_file(archive)==r['user_before_archive']['sha256']
 pcm=b''.join(chunks);samples=np.frombuffer(pcm,dtype='<i2').reshape(-1,2);assert len(samples)>rate*10
 result={'source_state_sha256':r['input_state']['sha256'],'source_rom_sha256':r['source']['digest'],'source_unchanged':True,'frames':a.frames,'sample_rate':rate,'channels':2,'samples':len(samples),'duration_seconds':len(samples)/rate,'peak':int(np.abs(samples.astype(np.int32)).max()),'nonzero_samples':int(np.count_nonzero(samples)),'pcm_sha256':hashlib.sha256(pcm).hexdigest(),'audio_output':'captured only from authorized local original emulator; no speaker playback'}
 assert result['peak']>0 and result['nonzero_samples']>rate
 with wave.open(str(out/'native-title-source.wav'),'wb') as f:f.setnchannels(2);f.setsampwidth(2);f.setframerate(rate);f.writeframes(pcm)
 (out/'capture.json').write_text(json.dumps(result,indent=2),encoding='utf8');print(result,flush=True)
if __name__=='__main__':main()
