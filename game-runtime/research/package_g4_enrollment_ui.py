"""Read original local G4 title and enrollment artwork; no game audio or public assets.

Reproduce authored layout metadata and decoded source textures in ignored recordings.
No dialogue, game state, title redesign, or creator implementation is implied.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse, collections, json, shutil, struct, subprocess, sys
from PIL import Image, ImageOps, ImageDraw
import numpy as np
from package_g4_skill_ui import digest, parse_layout, parse_anim

ARCHIVES = {
    'menu_title_d.tarc': ('title.arc','8d4b2a4926fa8fd56ec53407188102f7f54410c4939d7afd78203bad9a18a941','f09aaf09f4220688f2154949f697f56e50f82db76dadba1319eba4eb2eb0093b',4,2,2),
    'menu_title_u.tarc': ('title.arc','72097181a2d7f00f253c45896d40df20d6431a042815d3947bb4f27fd5810347','f09aaf09f4220688f2154949f697f56e50f82db76dadba1319eba4eb2eb0093b',4,2,2),
    'menu_charmake.tarc': ('charmake.arc','0ac30cd1f38985654a2502e4f1a30f4572852049373281b1c71829e714e85483','3b6ffca663dec8610092de55b6bece36264aa1bbcc40cab3b27d175fcbce7f50',149,9,14),
    'menu_charmake_icon.tarc': (None,'58b0e2b603fc6e57e7ffd3a96af968c30e3d29f39060bbc386aface07e004e4a',None,122,0,0),
    'menu_make_profile.tarc': ('makeprofile.arc','de47452fbcc62b2002e7c00fce72db608c677cfe4509993e89246bcadaa7ba84','8135029f40aa52d898af5c7fc62bbd2a6bbbb6a532a4cc13a18e04e0845deac9',53,5,1),
    'menu_input_str.tarc': ('inputstr.arc','398e2a0aba2cf19944c9892926c4c50cab0173a1657b647655b3364538d56deb','f97593974d55cc3165e0c0a21af43f2f2dec265456dfd86f2df5ace4c04ddc9e',20,7,16),
}

def picture_preview(layout,folder,out):
    """Fully visible static picture geometry only, not alpha animation."""
    w,h=map(int,layout['size']); canvas=Image.new('RGBA',(w,h)); positions=[]
    for pane in layout['panes']:
        x,y=pane['translate'][:2]
        if pane['parent'] is not None:
            px,py=positions[pane['parent']];x+=px;y+=py
        positions.append((x,y))
        if pane['kind']!='pic1':continue
        assert pane['origin']==4 and pane['scale']==(1.,1.) and pane['rotate']==(0.,0.,0.)
        assert pane['uv']==(0.,0.,1.,0.,0.,1.,1.,1.) and pane['vertex_rgba']==[255]*16
        tex=Image.open(folder/(Path(pane['texture']).stem+'.png')).convert('RGBA')
        tw,th=map(int,pane['size']);assert tex.size==(tw,th)
        canvas.alpha_composite(tex,(round(w/2+x-tw/2),round(h/2-y-th/2)))
    canvas.save(out)

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('online',type=Path);a=parser.parse_args()
    online=a.online.resolve();root=Path(__file__).resolve().parents[1];out=root/'tests/recordings/g4-enrollment-ui';out.mkdir(parents=True,exist_ok=True)
    sys.path.insert(0,str(online/'Engineering/Research'))
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11,parse_reso
    from formats import darc
    from probe_gateway_scene_assets import Cgfx
    unpack=lambda b:decompress_lz11(b) if b[0]==0x11 else b
    manifest={}
    with TemporaryDirectory(prefix='g4-enrollment-ui-') as tmp:
        work=Path(tmp);dll=work/'CGFXModel.dll';shutil.copy2(online/'Checks/CGFXModel.dll',dll)
        compiler=Path(r'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe');decoder=work/'DecodeBclim.exe'
        subprocess.run([str(compiler),'/nologo','/target:exe',f'/reference:{dll}',f'/out:{decoder}',str(root/'research/decode_g4_bclim.cs')],check=True)
        for archive,(inner,expected,inner_sha,tex_count,layout_count,anim_count) in ARCHIVES.items():
            raw,entries=tbaf_members(G4/'ui'/archive);assert digest(raw)==expected
            if inner:
                payload=unpack(member(raw,entries[inner]));assert digest(payload)==inner_sha
                records=[(Path(e['name']).name,bytes.fromhex(e['original_payload_hex'])) for e in darc.parse(payload)['entries'] if not e['is_dir']]
            else:records=[(name,unpack(member(raw,e))) for name,e in entries.items()]
            folder=out/Path(archive).stem;folder.mkdir(exist_ok=True);layout_records={};animations={};textures={};jobs=[];counts=collections.Counter()
            for name,b in records:
                ext=Path(name).suffix;counts[ext]+=1
                if ext=='.bclyt':assert name not in layout_records;layout_records[name]=parse_layout(b)
                elif ext=='.bclan':assert name not in animations;animations[name]=parse_anim(b)
                elif ext=='.bclim':
                    w,h,fmt,n=struct.unpack_from('<HHII',b,len(b)-12);p=work/(Path(archive).stem+'_'+name);p.write_bytes(b);jobs.append((p,name,w,h,fmt,digest(b)))
            assert (len(jobs),len(layout_records),len(animations))==(tex_count,layout_count,anim_count),(archive,counts)
            for i in range(0,len(jobs),24):subprocess.run([str(decoder),*[str(j[0]) for j in jobs[i:i+24]]],check=True)
            for p,name,w,h,fmt,sha in jobs:
                assert name not in textures
                img=ImageOps.flip(Image.frombytes('RGBA',(w,h),Path(str(p)+'.bgra').read_bytes(),'raw','BGRA'));img.save(folder/(Path(name).stem+'.png'))
                textures[name]={'width':w,'height':h,'format':fmt,'source_sha256':sha,'rgba_sha256':digest(img.tobytes())}
            manifest[archive]={'archive_sha256':expected,'inner_sha256':inner_sha,'record_counts':dict(sorted(counts.items())),'layouts':layout_records,'animations':animations,'textures':textures}
            print(archive,len(textures),len(layout_records),len(animations),sum(len(x['panes']) for x in layout_records.values()))
    assert manifest['menu_title_d.tarc']['layouts']==manifest['menu_title_u.tarc']['layouts'] and manifest['menu_title_d.tarc']['textures']==manifest['menu_title_u.tarc']['textures']
    # The direct icon archive omits b_11; the inner charmake DARC supplies it.
    inner_icons=manifest['menu_charmake.tarc']['textures'];external_icons=manifest['menu_charmake_icon.tarc']['textures']
    assert set(external_icons)<=set(inner_icons) and all(inner_icons[n]['rgba_sha256']==v['rgba_sha256'] for n,v in external_icons.items())
    assert 'face_b_11.bclim' not in external_icons and 'face_b_11.bclim' in inner_icons
    manifest['charmake_icon_crosscheck']={'exact_duplicate_rgba':len(external_icons),'additional_inner_face':['face_b_11.bclim','face_b_gray_11.bclim']}
    by_name={name for archive in manifest.values() if 'textures' in archive for name in archive['textures']}
    missing={}
    for arc,record in manifest.items():
        for name,l in record.get('layouts',{}).items():
            absent=sorted(set(l['textures'])-by_name)
            if absent:missing[arc+'/'+name]=absent
    manifest['unresolved_texture_references']=missing
    title=manifest['menu_title_u.tarc']['layouts'];folder=out/'menu_title_u'
    picture_preview(title['title_logo.bclyt'],folder,out/'title-source-overlay.png')
    picture_preview(title['title_touch_icon.bclyt'],folder,out/'title-source-touch-overlay.png')
    # Native top-display screenshot is from the user's original G4 source run.
    native_path=online/'Checks/G4_Runtime_8c19dc8383634628b7200c37de449c19_Step1.png'
    native=np.array(Image.open(native_path).convert('RGB').crop((0,0,400,240)))
    overlay=np.array(Image.open(out/'title-source-overlay.png').convert('RGBA'));mask=overlay[:,:,3]==255
    # Source renderer's raster origin is one pixel below the centered layout geometry.
    assert int(mask.sum())==31067 and not mask[-1,:].any()
    assert np.array_equal(overlay[:,:,:3][mask],np.roll(native,-1,axis=0)[mask])
    manifest['native_title_verification']={'filename':native_path.name,'sha256':digest(native_path.read_bytes()),'opaque_pixels_exact':int(mask.sum()),'native_offset_xy':[0,1],'scope':'Fully visible opaque logo/license pixels only; background and alpha animation not reconstructed.'}
    model_archives={
        'model/CharaMake/chara_make_model.tarc':('9b7b8f23ee15a131d878f67fefeced41d0d5bc2993e0188dbb6566b86dd1db10',12),
        'model/title_model.tarc':('691824c6d9af5913a46f176338f4f59b329dcce65476dbec5ade8fc986f1717c',2),
    }
    model_manifest={}
    for path,(sha,count) in model_archives.items():
        raw,entries=tbaf_members(G4/path);assert digest(raw)==sha and len(entries)==count;records={}
        for name,e in entries.items():
            data=unpack(member(raw,e));cgfx=Cgfx(data);dicts={}
            for i in range(16):
                n=cgfx.u(28+i*8)
                if n:
                    rows=cgfx.dictionary(cgfx.ptr(32+i*8));assert len(rows)==n;dicts[str(i)]=[x['name'] for x in rows]
            records[name]={'sha256':digest(data),'size':len(data),'dictionaries':dicts}
        model_manifest[path]={'sha256':sha,'members':records}
    manifest['model_source_inventory']=model_manifest
    title_data=(G4/'title/titledata.lzs').read_bytes()
    assert digest(title_data)=='698b0494ed02b9f19dc070e88f145ebd99b6e6a20a9ff8c8b51fec8310b0ce18'
    title_payload=decompress_lz11(title_data[16:]);assert digest(title_payload)=='101a0fb847752fed3fbc7d33cc3e9fec39492ce62314c2756e040a25635692c5'
    resources=parse_reso(title_payload);assert len(resources)==29
    manifest['titledata_inventory']={'sha256':digest(title_data),'decoded_sha256':digest(title_payload),'members':[{'index':e.index,'tag':e.type_tag,'offset':e.data_offset,'size':e.length,'sha256':digest(title_payload[e.data_offset:e.data_offset+e.length])} for e in resources if e.length]}
    (out/'source-layouts.json').write_text(json.dumps(manifest,indent=2),encoding='utf8')
    # Sheet only for inspection of the real choice textures, not recreated UI.
    icons=out/'menu_charmake_icon';imgs=[p for p in sorted(icons.glob('*.png')) if '_gray_' not in p.stem];imgs.append(out/'menu_charmake'/'face_b_11.png');imgs.sort(key=lambda p:p.stem);assert len(imgs)==64
    sheet=Image.new('RGB',(8*92,8*112),(238,238,238));draw=ImageDraw.Draw(sheet)
    for i,p in enumerate(imgs):
        im=Image.open(p).convert('RGBA');im=im.resize((im.width*2,im.height*2),Image.Resampling.NEAREST);im.thumbnail((80,80),Image.Resampling.NEAREST);x=i%8*92;y=i//8*112;sheet.paste(im,(x+(92-im.width)//2,y+2),im);draw.text((x+3,y+83),p.stem,fill='black')
    sheet.save(out/'creator-native-choice-textures.png')
    print('Unresolved referenced textures:',json.dumps(missing,sort_keys=True));print('Manifest SHA256',digest((out/'source-layouts.json').read_bytes()))

if __name__=='__main__':main()
