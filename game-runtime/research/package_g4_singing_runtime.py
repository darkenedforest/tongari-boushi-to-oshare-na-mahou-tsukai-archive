"""Package the actual G4 song control artwork and exact local source event data.

No original media belongs in Git. The caller must supply the authorized local
source checkout and previously decoded/source-hash-validated native UI. The
source song is confirmed by a full byte match in the native singing state.
"""
from pathlib import Path
import argparse, hashlib, json, struct, sys
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);a=p.parse_args();sys.path.insert(0,str(a.online/'Engineering/Research'))
 from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
 src=ROOT/'tests/recordings/g4-skill-ui';manifest=json.loads((src/'source-layouts.json').read_text(encoding='utf8'))['singminigame.arc'];assert manifest['archive_sha256']=='dc14c4037e2feec4c365857094eefedf4a24f612b2794ac40fba8fb827c9971d'
 out=ROOT/'assets/singing';out.mkdir(parents=True,exist_ok=True)
 def save(n,data):
  path=out/n;path.write_bytes(data);return {'path':path.relative_to(ROOT).as_posix(),'bytes':len(data),'sha256':sha(data)}
 textures={}
 for key,meta in manifest['textures'].items():
  name=Path(key).stem;im=Image.open(src/'singminigame'/f'{name}.png').convert('RGBA');assert sha(im.tobytes())==meta['rgba_sha256'] and im.size==(meta['width'],meta['height']);textures[name]={**save(name+'.rgba',im.tobytes()),'width':im.width,'height':im.height}
 raw,entries=tbaf_members(G4/'minigame/sing/minigame_sing.tarc');archive_sha=sha(raw);assert archive_sha=='28848c482adcceaa7ea9c9afcac3cbd048bec3056272789cfb11ca4d8b60dd50'
 def get(name):
  b=member(raw,entries[name]);return decompress_lz11(b) if b[0]==0x11 else b
 chart=get('sound01.dat');info=get('info1.dat');assert len(chart)==1096 and len(info)==432;records=list(struct.iter_unpack('<IHH',chart));assert len(records)==137 and all(0<=lane<5 and 0<duration and gap>0 for lane,duration,gap in records[:-1]) and records[-1][-1]==0
 tempo,tpb,intro,_=struct.unpack_from('<HHII',info);assert (tempo,tpb,intro)==(140,48,1464)
 spec={'schema':1,'source_game':'g4','source_ui_sha256':manifest['archive_sha256'],'source_song_archive_sha256':archive_sha,'source_binding':'sound01.dat entire 1096 bytes verified resident in native singing state school-sing4; no authored or reconstructed chart.','song':save('sound01.dat',chart),'tempo':tempo,'ticks_per_beat':tpb,'intro_ticks':intro,'textures':textures,'layout':{'background':manifest['layouts']['singminigame_bg.bclyt']['panes'],'note':manifest['layouts']['singminigame_onpu.bclyt']['panes']},'scope':'Original source UI and event bytes, native matching timing hypothesis. Quest scoring and gameplay completion are not approved or verified.'}
 if (out/'native-singing-audio.json').is_file():
  audio=json.loads((out/'native-singing-audio.json').read_text(encoding='utf8'));b=(ROOT/audio['path']).read_bytes();assert sha(b)==audio['sha256'] and len(b)==audio['bytes'];spec['audio']=audio
 actor=ROOT/'assets/title/actors/npc1155/model.json'
 if actor.is_file():
  b=actor.read_bytes();model=json.loads(b);assert model['source']['member']=='npc1155.bcmdl'
  spec['audience']={'path':actor.relative_to(ROOT).as_posix(),'sha256':sha(b),'bytes':len(b),'position':[5.24,0,10.33],'heading':-1.05,'scope':'Exact original resident model witnessed in native singing state; position from native foot projection, heading visual approximation.'}
 (out/'source.json').write_text(json.dumps(spec,indent=2),encoding='utf8');print('Original singing source package:',len(textures),'textures,',len(records)-1,'active source event records, unchanged binary')
if __name__=='__main__':main()
