"""Stage actual source-backed G4 pastry-room shell with native wallpaper and floor.
Not yet registered as a playable scene: source furnishings/actual portal remain to be wired.
"""
from pathlib import Path
import argparse,json,hashlib,sys,subprocess
from PIL import Image
R=Path(__file__).resolve().parents[1];OUT=R/'assets/scenes/mall_pastry';SRC=R/'assets/scenes/player_store_88'
WITNESSES={'r_wall00':('item_wall_tex.tarc','entry_0147','361b788ef7199bc612db1c44e091efe406fd04451eef95958996bdb9f97dd02a','d475ae4f0edffb4dbc689f049a61c1457b117bd460441db5984e9f545fe808ef',48538818),'r_floor00':('item_carpet_tex.tarc','entry_0114','89171f7111834a0e24f5d88b475e23febf50dbae9915318fee460fa4d569d2a4','6226f52315b46f27aed220962c0d95dd51318898cf35284743afd82f37ddb47c',48530498)}
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);a=p.parse_args();on=a.online.resolve();sys.path[:0]=[str(on/'Engineering/Research'),str(on/'Engineering/Convert')];from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
 sha=lambda b:hashlib.sha256(b).hexdigest();OUT.mkdir(exist_ok=True);work=R/'tests/recordings/g4-pastry-source';work.mkdir(exist_ok=True);s=json.loads((SRC/'scene.json').read_text(encoding='utf8'));assert s['source_models'][0]['model']=='sh_pc_s00' and s['source_models'][0]['source']['native']['sha256'];s['id']='scene.mall_pastry';s['source_game']='g4';s['work_in_progress']=True;s['scope']='Original G4 player-store shell and native source wallpaper/floor witnessed in pastry shop; furnishings and owner service pending.';s['source_texture_witnesses']={}
 for name,(archive,key,arsha,rawsha,base) in WITNESSES.items():
  raw,e=tbaf_members(G4/'model/item'/archive);assert sha(raw)==arsha;b=member(raw,e[key]);b=decompress_lz11(b) if b[0]==17 else b;assert sha(b)==rawsha;f=work/(name+'.bctex');f.write_bytes(b);j=work/(name+'.json');subprocess.run([str(on/'Checks/InspectCgfxTextures.exe'),str(f),str(j)],check=True,stdout=subprocess.DEVNULL);report=json.loads(j.read_text(encoding='utf-8-sig'));assert report['source_sha256']==rawsha;t=report['textures'][0];assert t['Name']==name
  im=Image.frombytes('RGBA',(t['Width'],t['Height']),Path(t['levels'][0]['decoded_path']).read_bytes(),'raw','BGRA');pixels=im.tobytes();dst=OUT/(name+'.rgba');dst.write_bytes(pixels);s['textures']['sh_pc_s00/'+name]=dict(path=dst.relative_to(R).as_posix(),sha256=sha(pixels),bytes=len(pixels),width=im.width,height=im.height);s['source_texture_witnesses'][name]=dict(archive=archive,entry=key,source_sha256=rawsha,original_state_memory_base=base,witness_count=5)
 (OUT/'scene.json').write_text(json.dumps(s,indent=2),encoding='utf8');c=json.loads((SRC/'collision.json').read_text(encoding='utf8'));c['scene']=1002;(OUT/'collision.json').write_text(json.dumps(c,indent=2),encoding='utf8');print('Staged source room shell, exact black/gold wall and dark parquet floor, no invented furniture.')
if __name__=='__main__':main()
