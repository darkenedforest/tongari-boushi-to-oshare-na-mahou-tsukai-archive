from pathlib import Path
import sys,subprocess,json,hashlib
from PIL import Image,ImageDraw
import argparse
parser=argparse.ArgumentParser();parser.add_argument('online',type=Path);parser.add_argument('kind',choices=['signs','doors']);args=parser.parse_args();on=args.online.resolve();sys.path.insert(0,str(on/'Engineering/Research'));from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
root=Path('game-runtime/tests/recordings/g4-mall-source-models');kind=args.kind;out=root/kind;out.mkdir(exist_ok=True); archive=G4/'model/map/shoppingmall'/('shop_kanban_tex.tarc' if kind=='signs' else 'shop_door_tex.tarc');raw,e=tbaf_members(archive); c=Image.new('RGB',(7*160,8*100),'white');d=ImageDraw.Draw(c);rows={}
for i,n in enumerate(e):
 b=member(raw,e[n]);b=decompress_lz11(b) if b[0]==17 else b;p=out/n;p.write_bytes(b);j=p.with_suffix('.json');subprocess.run([str(on/'Checks/InspectCgfxTextures.exe'),str(p.resolve()),str(j.resolve())],check=True,stdout=subprocess.DEVNULL);m=json.loads(j.read_text(encoding='utf-8-sig'));assert m['source_sha256']==hashlib.sha256(b).hexdigest();t=m['textures'][0];img=Image.frombytes('RGBA',(t['Width'],t['Height']),Path(t['levels'][0]['decoded_path']).read_bytes(),'raw','BGRA');v=img.tobytes();key=hashlib.sha256(v).hexdigest();(out/(key+'.rgba')).write_bytes(v);rows[n]={'sha256':key,'path':(out/(key+'.rgba')).relative_to(root).as_posix(),'width':img.width,'height':img.height,'bytes':len(v),'source_sha256':m['source_sha256']};img=img.transpose(Image.Transpose.FLIP_TOP_BOTTOM);img.thumbnail((155,75));x=i%7*160;y=i//7*100;c.paste(img,(x,y+20),img);d.text((x,y),n,fill='black')
c.save(out/'signs.png');(out/'catalog.json').write_text(json.dumps({'archive_sha256':hashlib.sha256(raw).hexdigest(),'textures':rows},indent=2));print('signs',len(rows))


