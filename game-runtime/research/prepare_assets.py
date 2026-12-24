"""Extract already-qualified original DS dialogue artwork into the local preview.
No screenshot art or generated logo; decode source palette and tilemap."""
from pathlib import Path
import argparse, hashlib, json, shutil, struct, sys, subprocess
from PIL import Image
parser=argparse.ArgumentParser()
parser.add_argument('online',type=Path)
args=parser.parse_args()
online=args.online.resolve()
root=Path(__file__).resolve().parents[1]
repo=root.parent
out=repo/'public/play-preview'
out.mkdir(parents=True,exist_ok=True)
shutil.copytree(online/'assets',root/'assets',dirs_exist_ok=True,ignore=shutil.ignore_patterns('magicians_quest_logo.png','magicians_quest_status_plate.png'))
subprocess.run([sys.executable,str(root/'research/resolve_g4_school_apron.py')],check=True)
subprocess.run([sys.executable,str(root/'research/resolve_g4_shopping_layers.py')],check=True)
subprocess.run([sys.executable,str(root/'research/conform_g4_flat_ground_edges.py')],check=True)
subprocess.run([sys.executable,str(root/'research/resolve_g4_bank_post_placement.py'),str(online)],check=True)
subprocess.run([sys.executable,str(root/'research/package_g4_bank_post_doors.py'),str(online)],check=True)
# Reuse the source G4 hall and convert the existing staff to original G4 models.
subprocess.run([sys.executable,str(root/'research/package_g4_npcs.py'),str(online)],check=True)
subprocess.run([sys.executable,str(root/'research/package_g4_player.py'),str(online)],check=True)
subprocess.run([sys.executable,str(root/'research/package_g4_dorm_door.py'),str(online)],check=True)
subprocess.run([sys.executable,str(root/'research/package_g4_school_door.py'),str(online)],check=True)
subprocess.run([sys.executable,str(root/'research/package_g4_magic_door.py'),str(online)],check=True)
subprocess.run([sys.executable,str(root/'research/package_g4_shadow.py'),str(online)],check=True)
subprocess.run([sys.executable,str(root/'research/package_g4_sky.py'),str(online)],check=True)
subprocess.run([sys.executable,str(root/'research/package_g4_residents.py'),str(online)],check=True)
shutil.copyfile(root/'research/resident-routes.json',root/'assets/world/residents.json')
# Optional source-backed mall preview; require its local verified composition.
if (out/'mall-source-inspection/scene.json').is_file():
    subprocess.run([sys.executable,str(root/'research/stage_g4_mall_runtime.py'),str(out/'mall-source-inspection')],check=True)
    plaza=root/'tests/recordings/g4-enrollment-ui/title-camera/plaza-webgl'
    if (plaza/'scene.json').is_file():subprocess.run([sys.executable,str(root/'research/stage_g4_mall_plaza.py'),str(plaza)],check=True)
    subprocess.run([sys.executable,str(root/'research/package_g4_mall_door.py'),str(online)],check=True)
    subprocess.run([sys.executable,str(root/'research/stage_g4_pastry_room.py'),str(online)],check=True)
sys.path.insert(0,str(online/'Engineering/Research'))
from probe_gateway_window_composition import parse_szl_payload,parse_reso,checked_reso_entry,payload,bg_color
source=online/'Engineering/Source/g3/data/global.lzs'
raw=source.read_bytes()
assert hashlib.sha256(raw).hexdigest()=='7664a41afd2ed371000010779afcdf3391482af03cff0ae4b82325b7d7e9fca9'
decoded=parse_szl_payload(raw); entries=parse_reso(decoded)
members={i:checked_reso_entry(decoded,entries[i]) for i in (29,30,32)}
tiles=payload(members[29],b'RGCN',b'RAHC',0x30,3072)
screen=struct.unpack('<1024H',payload(members[32],b'RCSN',b'NRCS',0x24,2048))
palette=struct.unpack('<16H',members[30][0x28:0x48])
img=Image.new('RGBA',(256,192))
count=0
for y in range(192):
    for x in range(256):
        rgb=bg_color(tiles,screen,palette,x,y)
        if rgb is not None:
            img.putpixel((x,y),tuple(((rgb>>v)&31)*255//31 for v in (0,5,10))+(255,))
            count+=1
assert count==16419
bounds=img.getbbox(); img=img.crop(bounds); img.save(out/'original-dialogue.png')
proof={'source':'Game 3 data/global.lzs','source_sha256':hashlib.sha256(raw).hexdigest(),'members':[29,30,32],'nontransparent_pixels':count,'bounds':bounds,'sha256':hashlib.sha256((out/'original-dialogue.png').read_bytes()).hexdigest()}
(root/'research/dialogue-window.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf8')
print(proof)
# Source-linked roster names and observed original greeting text.
names={v['speaker_npc_id']:v for v in json.loads((repo/'public/data/npc_encoding.json').read_text(encoding='utf8'))['mapping_stored_to_npc'].values()}
lookup={v['file_path']:v for v in json.loads((repo/'public/data/translation_en_lookup.json').read_text(encoding='utf8'))['files']}
actors=json.loads((root/'assets/world/npcs.json').read_text(encoding='utf8'))['actors']
greetings={}
for actor in actors:
    if 'dialogue' not in actor: continue
    d=json.loads((root/actor['dialogue']).read_text(encoding='utf8'))
    msg=next((m for m in d.get('messages',d.get('pages',[])) if isinstance(m,dict) and m.get('ja')),None)
    if not msg: continue
    src=msg.get('source',{}); f=src.get('source',{}).get('path','').removeprefix('Engineering/Source/g3/data/')
    trans=lookup.get(f,{}).get('entries',{}).get(str(src.get('member')),{}).get('0',{}).get('en','')
    speaker=names.get(int(actor['id'][-4:]),{}).get('en_name',d['speaker'])
    greetings[actor['id']]={'speaker':speaker,'ja':msg['ja'],'en':trans,'source_file':f,'member':src.get('member')}
(out/'greetings.json').write_text(json.dumps(greetings,ensure_ascii=False,indent=2),encoding='utf8')
print(len(greetings),'source greetings')

# Original 1bpp Game 3 bitmap font; retain source glyphs and width metrics.
from g3_nftr import parse as parse_font,glyph_index,width_bytes,cell_samples
font_raw=checked_reso_entry(decoded,entries[0])
font=parse_font(font_raw)
geometry=next(b['fields'] for b in font['blocks'] if b['tag']=='PLGC')
assert (geometry['width'],geometry['height'],geometry['bits_per_sample'])==(9,12,1)
chars=set(chr(i) for i in range(32,127))
for row in greetings.values():
    chars.update(row.get('ja','')); chars.update(row.get('en','')); chars.update(row.get('speaker',''))
glyphs={}
for ch in chars:
    if not ch.isprintable() or ch in '▼§': continue
    i=glyph_index(font,ord(ch))
    if i==0xffff: continue
    offsets=struct.unpack('<bBb',width_bytes(font,i)[0])
    glyphs[ch]={'left':offsets[0],'width':offsets[1],'advance':offsets[2],'bits':''.join(map(str,cell_samples(font,i)['samples']))}
(out/'original-font.json').write_text(json.dumps({'width':9,'height':12,'glyphs':glyphs},ensure_ascii=False),encoding='utf8')
# Source arrow from same independently qualified window composition.
arrow_raw=checked_reso_entry(decoded,entries[23]);atiles=payload(arrow_raw,b'RGCN',b'RAHC',0x30,128)
apal=struct.unpack('<16H',checked_reso_entry(decoded,entries[24])[0x28:0x48])
arrow=Image.new('RGBA',(16,16))
for y in range(16):
    for x in range(16):
        n=atiles[((y//8)*2+x//8)*32+(y%8)*4+(x%8)//2]>>((x%2)*4)&15
        if n:
            c=apal[n]; arrow.putpixel((x,y),tuple(((c>>v)&31)*255//31 for v in (0,5,10))+(255,))
arrow.save(out/'original-arrow.png')
proof['font_member']=0;proof['font_sha256']=hashlib.sha256(font_raw).hexdigest();proof['arrow_members']=[23,24]
(root/'research/dialogue-window.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf8')
