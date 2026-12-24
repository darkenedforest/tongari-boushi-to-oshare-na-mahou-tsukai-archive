from pathlib import Path
from tempfile import TemporaryDirectory
import argparse,sys,json,subprocess,hashlib,struct,math
from package_g4_player import matrix,local
import numpy as np

def main():
 p=argparse.ArgumentParser();p.add_argument('online',type=Path);a=p.parse_args();on=a.online.resolve();sys.path[:0]=[str(on/'Engineering/Research'),str(on/'Engineering/Convert')]
 from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
 from cgfx_animation_curves import CharacterAnimationCgfx
 class TitleCamera(CharacterAnimationCgfx):
  def curve(self,field):
   group=self.ptr(field);flags=self.u(group+12)
   if flags==2:return {'kind':'inline_constant','value':self.f(group+16)}
   assert flags==4 and self.u(group+16)==1
   seg=self.ptr(group+20);fmt,count=self.u(seg+8),self.u(seg+12)
   if fmt!=8:return super().curve(field)
   keys=[]
   for i in range(count):
    raw=self.raw(seg+20+16*i,16);frame,value,si,so=struct.unpack('<4f',raw);assert struct.pack('<4f',frame,value,si,so)==raw and all(math.isfinite(x) for x in (frame,value,si,so))
    keys.append({'frame':frame,'value':value,'source_in_slope':si,'source_out_slope':so,'raw_hex':raw.hex()})
   assert all(a['frame']<=b['frame'] for a,b in zip(keys,keys[1:]))
   return {'kind':'curve','format_flags_raw':fmt,'quantization':'Hermite128','keys':keys,'is_linear_bit':False,'parsed_key_field_roundtrip':True}
 out=Path(__file__).resolve().parents[1]/'tests/recordings/g4-enrollment-ui/title-camera';out.mkdir(parents=True,exist_ok=True)
 raw,e=tbaf_members(G4/'model/title_model.tarc');assert hashlib.sha256(raw).hexdigest()=='691824c6d9af5913a46f176338f4f59b329dcce65476dbec5ade8fc986f1717c';report={}
 with TemporaryDirectory(prefix='title-camera-') as tmp:
  work=Path(tmp)
  for name in ('CamU.bcres','CamD.bcres'):
   b=member(raw,e[name]);b=decompress_lz11(b) if b[0]==0x11 else b;src=work/name;src.write_bytes(b);dest=work/(name+'.json');subprocess.run([str(on/'Checks/InspectCgfx.exe'),str(src),str(dest)],check=True,stdout=subprocess.DEVNULL);m=json.loads(dest.read_text(encoding='utf-8-sig'))['models'][0];bone=m['bones'][0];assert len(m['bones'])==1
   cg=TitleCamera(b);animations={}
   for row in cg.dictionary(cg.ptr(32+9*8)):
    anim=cg.animation(row);track=next((t for t in anim['tracks'] if t['name']==bone['Name']),None);
    if track is None:print('NO BONE MATCH',m['Name'],bone['Name'],row['name'],[t['name'] for t in anim['tracks']],flush=True);continue
    end=anim['frame_endpoint'];assert end==int(end)
    samples=[]
    for i in range(int(end)*2+1):
     pose=local(bone,track,i/2);norm=np.linalg.norm(pose[:3,:3],axis=1);assert np.all(norm>0);pose[:3,:3]/=norm[:,None];samples.append(pose.reshape(-1).tolist())
    animations[row['name']]={'frames':end,'track':track,'samples':samples};print(name,row['name'],'end',end,'from',samples[0][12:15],'to',samples[-1][12:15],flush=True)
   report[name]={'sha256':hashlib.sha256(b).hexdigest(),'bone':bone,'animations':animations}
 (out/'camera-source.json').write_text(json.dumps(report,indent=2),encoding='utf8')
if __name__=='__main__':main()
