"""Package verified original G4 creator lower UI for a lazy browser preview.
Assets come only from local source textures, native layout and verified option mapping.
No native screenshots, raw source archives or game audio are included.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse,hashlib,json,struct,subprocess,shutil,sys
import numpy as np
from PIL import Image,ImageOps
import render_g4_creator_lower, render_g4_creator_upper
from package_g4_skill_ui import parse_layout
sha=lambda b:hashlib.sha256(b).hexdigest()
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);a=p.parse_args();on=a.online.resolve()
    root=Path(__file__).resolve().parents[1];base=root/'tests/recordings/g4-enrollment-ui';out=root/'assets/creator';out.mkdir(exist_ok=True)
    render_g4_creator_lower.main();render_g4_creator_lower.main(True);render_g4_creator_upper.main()
    controls=json.loads((base/'creator-lower-controls.json').read_text(encoding='utf8'));mapping=json.loads((base/'creator-male-source-options.json').read_text(encoding='utf8'))
    female_controls=json.loads((base/'creator-female-lower-controls.json').read_text(encoding='utf8'));female_mapping=json.loads((base/'creator-female-source-options.json').read_text(encoding='utf8'))
    layouts=json.loads((base/'source-layouts.json').read_text(encoding='utf8'));arc=layouts['menu_charmake.tarc']
    source_art={}
    def texture(name):
        ref=arc['textures'][name+'.bclim'];im=Image.open(base/'menu_charmake'/(name+'.png')).convert('RGBA')
        assert sha(im.tobytes())==ref['rgba_sha256']
        if ref['format']==7:
            arr=np.array(im);v=arr[:,:,:3];assert not (v&7).any();arr[:,:,:3]=v|(v>>5);im=Image.fromarray(arr,'RGBA')
        source_art[name]=ref['source_sha256'];return im
    pieces={}
    aliases={'hair':'hair','face':'face','hcolor':'haircolor','fcolor':'skin','song':'song'}
    for control_set,source_map in [(controls,mapping),(female_controls,female_mapping)]:
        for key,row in control_set.items():
            _,group,index=key.split('_');assert group in aliases and len(index)==2
            row.update(group=aliases[group],index=int(index),source=source_map[aliases[group]][index]['source'])
            for name in (row['texture'],row['selected']):
                if name not in pieces:pieces[name]=texture(name)
    sys.path.insert(0,str(on/'Engineering/Research'))
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
    from formats import darc
    raw,entries=tbaf_members(G4/'ui/menu_common.tarc');assert sha(raw)=='0a75ab0d4e226276334c5a2f100bb3083705604537fd969f5f3e1952fcbddbe2'
    b=member(raw,entries['common.arc']);b=decompress_lz11(b) if b[0]==0x11 else b;assert sha(b)=='d05eccc2a886b240e40e051438f529bb122373517998539d978533f4710afbf3'
    entries={e['name']:bytes.fromhex(e['original_payload_hex']) for e in darc.parse(b)['entries'] if not e['is_dir']}
    button=parse_layout(entries['button_yel.bclyt']);assert [(p['texture'],p['translate'][:2],p['size']) for p in button['panes'] if p['kind']=='pic1' and p['flags']&1]==[('button_yel.bclim',(-0.,0.),(64.,32.)),('button_yel_txt_00.bclim',(0.,1.),(32.,16.))]
    with TemporaryDirectory(prefix='creator-ui-common-') as tmp:
        work=Path(tmp);dll=work/'CGFXModel.dll';shutil.copy2(on/'Checks/CGFXModel.dll',dll);dec=work/'DecodeBclim.exe'
        subprocess.run([r'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe','/nologo','/target:exe',f'/reference:{dll}',f'/out:{dec}',str(root/'research/decode_g4_bclim.cs')],check=True,stdout=subprocess.DEVNULL)
        jobs=[]
        for name in ('button_yel','button_yel_txt_00','button_yel_high','button_yel_txt_01','win_cursol_00','win_cursol_01'):
            data=entries[name+'.bclim'];source_art[name]=sha(data);w,h,fmt,_=struct.unpack_from('<HHII',data,len(data)-12);assert fmt==11
            p=work/(name+'.bclim');p.write_bytes(data);jobs.append((name,p,w,h))
        subprocess.run([str(dec),*[str(p) for _,p,_,_ in jobs]],check=True,stdout=subprocess.DEVNULL)
        for name,p,w,h in jobs:pieces[name]=ImageOps.flip(Image.frombytes('RGBA',(w,h),Path(str(p)+'.bgra').read_bytes(),'raw','BGRA'))
    cursor_layout=parse_layout(entries['win_cursor.bclyt'])
    assert [p['texture'] for p in cursor_layout['panes'] if p['kind']=='pic1' and p['flags']&1]==['win_cursol_00.bclim']
    native_screen=np.array(Image.open(base/'native-creator/10-NONE-120.png').convert('RGB'))[240:480,40:360]
    pieces['win_cursol_00']=ImageOps.mirror(pieces['win_cursol_00']);pieces['win_cursol_01']=ImageOps.mirror(pieces['win_cursol_01'])
    cursor=np.array(pieces['win_cursol_00']);mask=cursor[:,:,3]==255
    first=controls['Pos_hair_00'];sx,sy=int(first['x']),int(first['y'])
    candidates=[]
    for dy in range(-22,23):
        for dx in range(-22,23):
            x,y=sx+dx-16,sy+dy-16
            if x<0 or y<0 or x+32>320 or y+32>240:continue
            a=native_screen[y:y+32,x:x+32];score=float((a[mask]==cursor[:,:,:3][mask]).all(1).mean());candidates.append((score,dx,dy))
    candidates.sort(reverse=True);score,dx,dy=candidates[0];assert (dx,dy)==(-16,16) and score>.35 and score>candidates[1][0],candidates[:3]
    # Native cursor animation scale/alpha is not yet decoded; source art and anchor are verified visually.
    # All sprites fit one small atlas, no combinatorial avatar variants.
    atlas=Image.new('RGBA',(256,((len(pieces)+3)//4)*32));sprites={}
    for i,(name,im) in enumerate(sorted(pieces.items())):
        assert im.width<=64 and im.height<=32;x=i%4*64;y=i//4*32
        atlas.alpha_composite(im,(x,y));sprites[name]={'x':x,'y':y,'width':im.width,'height':im.height}
    def write(path,im):
        im.save(path,optimize=True);return {'path':path.relative_to(root).as_posix(),'sha256':sha(path.read_bytes()),'width':im.width,'height':im.height}
    shell=Image.open(base/'creator-lower-shell.png').convert('RGBA')
    meta={'schema':1,'native_size':[320,240],'shell':write(out/'shell.png',shell),'upper':write(out/'upper.png',Image.open(base/'creator-upper-shell.png').convert('RGBA')),'upper_anchors':json.loads((base/'creator-upper-anchors.json').read_text(encoding='utf8')),'atlas':write(out/'atlas.png',atlas),'sprites':sprites,'controls':list(controls.values()),'female_controls':list(female_controls.values()),'confirm':{'x':285,'y':222,'normal':['button_yel','button_yel_txt_00'],'highlight':['button_yel_high','button_yel_txt_01']},'cursor':{'sprite':'win_cursol_00','offset':[dx,dy],'source_layout_sha256':cursor_layout['sha256'],'native_opaque_match':score},'source_layout_sha256':arc['layouts']['charmake_under_bg.bclyt']['sha256'],'source_common_layout_sha256':button['sha256'],'source_art_sha256':source_art}
    (out/'ui.json').write_text(json.dumps(meta,indent=2),encoding='utf8')
    # Verify native confirmation button art with the actual recorded creator.
    button_image=Image.new('RGBA',(64,32));button_image.alpha_composite(pieces['button_yel']);button_image.alpha_composite(pieces['button_yel_txt_00'],(16,7))
    native=np.array(Image.open(base/'native-creator/10-NONE-120.png').convert('RGB'))[446:478,293:357]
    btn=np.array(button_image);mask=btn[:,:,3]==255;exact=float((native[mask]==btn[:,:,:3][mask]).all(1).mean());assert exact>.95,exact
    print('original confirmation opaque pixel match',round(exact*100,4),'percent; atlas sprites',len(pieces),'controls',len(controls))
if __name__=='__main__':main()
