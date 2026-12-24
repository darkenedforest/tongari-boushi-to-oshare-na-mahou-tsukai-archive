"""Record existing authorized G4 native performance audio through the core callbacks.
Original local source only, never output to speakers; no synthesis/reconstruction.
Song selection checkpoint and native copy belong to the isolated local research run.
"""
from pathlib import Path
import argparse,ctypes as C,hashlib,json,sys,struct,wave
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);p.add_argument('research',type=Path);a=p.parse_args();online=a.online.resolve();research=a.research.resolve();sys.path.insert(0,str(online/'Engineering/Research'))
 from probe_g4_runtime import Frontend,GameInfo,AVInfo,AUDIO,BATCH,inventory
 source=json.loads((online/'Engineering/Research/records/g4.rom.json').read_text());original=Path(source['location']);rom=research/'native-copy.3ds';state=research/'school-sing3.state';assert digest(original)==digest(rom)==source['digest'];assert digest(state)=='5bba2d3c6672414e676888aaf812416ed8c4c24f82c9b6d0e5ec601282befe84'
 origuser=online/'Checks/G4_Emulator_User';original_user_hash=inventory(origuser);isolated_user=research/'emulator-user';assert isolated_user.resolve()!=origuser.resolve()
 dll=Path(r'C:\tools\azahar-libretro\azahar_libretro.dll');assert digest(dll)=='aa353985a1d3fd2d34593b419b21b82a62c58a945f3b11601bfeafe32e0b1813';chunks=[];frame_samples=[];count=0
 f=Frontend(dll,isolated_user,'OpenGL','enabled');loaded=initialized=False
 def sample(l,r):
  nonlocal count;chunks.append(struct.pack('<hh',l,r));count+=1
 def batch(ptr,n):
  nonlocal count;chunks.append(C.string_at(ptr,n*4));count+=n;return n
 cb1,cb2=AUDIO(sample),BATCH(batch);f.dll.retro_set_audio_sample(cb1);f.dll.retro_set_audio_sample_batch(cb2)
 try:
  assert f.dll.retro_api_version()==1;f.dll.retro_init();initialized=True
  game=GameInfo(str(rom).encode(),None,0,None);loaded=bool(f.dll.retro_load_game(C.byref(game)));assert loaded
  if f.hw_reset:f.hw_reset();f.hw_started=True
  av=AVInfo();f.dll.retro_get_system_av_info(C.byref(av));rate=round(av.timing.sample_rate);assert rate==32728 and av.timing.fps==60
  b=state.read_bytes();buf=C.create_string_buffer(b);assert f.dll.retro_unserialize(buf,len(b));print('native source playback',rate,av.timing.fps,flush=True)
  # Exact already witnessed selection input, then unassisted native playback.
  for i in range(6300):
   f.touch={'x':192,'y':316,'coordinate_space':'400x480 combined native framebuffer'} if i<6 else {'x':143,'y':457,'coordinate_space':'400x480 combined native framebuffer'} if 66<=i<72 else None
   f.buttons=set();f.dll.retro_run();f.frame+=1;assert not f.errors and not f.shutdown
   if (i+1)%60==0:frame_samples.append(count)
   if (i+1)%600==0:print(i+1,count,flush=True)
 finally:
  if f.hw_started and f.hw_destroy:f.hw_destroy()
  if loaded:f.dll.retro_unload_game()
  if initialized:f.dll.retro_deinit()
  if f.gl:f.gl.close()
 assert inventory(origuser)==original_user_hash and digest(original)==source['digest'] and digest(state)=='5bba2d3c6672414e676888aaf812416ed8c4c24f82c9b6d0e5ec601282befe84'
 pcm=b''.join(chunks);assert len(pcm)==count*4 and count>rate*90
 out=ROOT/'tests/recordings/g4-singing-audio';out.mkdir(parents=True,exist_ok=True)
 with wave.open(str(out/'native-singing-source.wav'),'wb') as w:w.setnchannels(2);w.setsampwidth(2);w.setframerate(rate);w.writeframes(pcm)
 proof={'source_state_sha256':digest(state),'source_rom_sha256':source['digest'],'frames':6300,'sample_rate':rate,'samples':count,'frame_samples_at_60_frame_steps':frame_samples,'duration_seconds':count/rate,'pcm_sha256':hashlib.sha256(pcm).hexdigest(),'source_unchanged':True,'scope':'Exact original local native recording; selected song in original game, source silence and effects preserved; no generated music.'};(out/'capture.json').write_text(json.dumps(proof,indent=2),encoding='utf8');print(proof['duration_seconds'],proof['pcm_sha256'],flush=True)
if __name__=='__main__':main()
