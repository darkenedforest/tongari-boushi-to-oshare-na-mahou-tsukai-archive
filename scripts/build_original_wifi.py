"""Export the original Nintendo Wi-Fi utility's named graphics resources and bounded native layers."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import hashlib
import json
import re
import struct

from ndspy import codeCompression,fnt,lz10
from original_ds_resources import open_retail, RETAIL_SHA
from original_ds_packs import PackWriter,publish
from original_index_shards import write_shards,publish_shards
from original_ds_render import encode,palette_image,plane,colour,sp
from build_original_2d import font_sheet
from verify_original_2d import verify_remote
import numpy as np
from PIL import Image

SITE=Path(__file__).resolve().parents[1]
PREFIX='assets/ds/original-wireless'
CONTAINER='dwc/utility.bin'
LANGUAGES=dict(j='Japanese',e='English',f='French',g='German',i='Italian',s='Spanish',k='Korean')
GEOMETRY=(((8,8),(16,16),(32,32),(64,64)),((16,8),(32,8),(32,16),(64,32)),((8,16),(8,32),(16,32),(32,64)))
ART={'nsc':'Screen map','ncg':'Character tiles','ncl':'Palette','nce':'Sprite cells','NFTR':'Font','char':'Banner icon','plt':'Banner palette'}
ART_KIND={'nsc':'component','ncg':'component','ncl':'palette','nce':'component','NFTR':'font','char':'icon','plt':'palette'}


def content(data):
    names,length,table,table_len=struct.unpack_from('<4I',data)
    assert names+length<=table and table+table_len<=len(data) and table_len%8==0
    tree=fnt.load(data[names:names+length])
    files={}
    for index,(lo,hi) in enumerate(struct.iter_unpack('<II',data[table:table+table_len])):
        assert table+table_len<=lo<=hi<=len(data)
        path=tree.filenameOf(index)
        stored=data[lo:hi]
        if path.endswith('.l'):
            assert stored[0]==16
            decoded=lz10.decompress(stored)
            assert len(decoded)==int.from_bytes(stored[1:4],'little')
        else:decoded=stored
        files[path]=(index,stored,decoded)
    assert len(files)==394
    return files


def native_cells(data):
    end=struct.unpack_from('<I',data,4)[0]
    assert end%8==0 and 0<end<=len(data)
    result=[];cursor=end
    for p in range(0,end,8):
        count,tag,offset=struct.unpack_from('<HHI',data,p)
        assert count<=128 and offset==cursor and offset+6*count<=len(data)
        cursor=offset+6*count
        entries=[]
        for a,b,c in struct.iter_unpack('<3H',data[offset:cursor]):
            assert a>>14<3 and ((a>>8)&15)==0 and not a&8192
            width,height=GEOMETRY[a>>14][b>>14]
            x=b&511;y=a&255
            entries.append(sp.OAMEntry(x if x<256 else x-512,y if y<128 else y-256,width,height,
                                       c&1023,c>>12,bool(b&4096),bool(b&8192),False))
        result.append((tag,sp.NCERCell((0,0,0,0),entries)))
    assert 0<=len(data)-cursor<4
    return result


def palettes(data):
    assert 0<len(data)<=512 and len(data)%32==0
    return sp.NCLR(4,[sp._bgr555_to_rgb(word) for word, in struct.iter_unpack('<H',data)])


def tiles(data):
    if len(data)%32:raise ValueError('Misaligned 4bpp graphics')
    return sp.NCGR(4,True,data,-1,-1,0)


def template(name, locale):
    # Overlay 137 function 0x021746ac selects byte 5 from the jefgisk
    # language table, preserves x assets, and preserves y for non-Japanese.
    if name[5]=='x' or name[5]=='y' and locale!='j':return name
    return name[:5]+locale+name[6:]


def route(stem):
    """Separate BG artwork stages from the focus overlay, which has its own tile bank."""
    if stem[1]=='t':return 'jtBgMain','jtBgMain'
    m=re.match(r'[a-z]b([2-5])',stem)
    if not m:return None
    stage=m.group(1)
    graphic={'2':'jbBgStep1','3':'jbBgStep2','4':'jbBgStep3','5':'jbBgOption'}[stage]
    palette={'2':'jbBgStep1','3':'ybBgStep2','4':'ybBgStep3','5':'ybBgOption'}[stage]
    if stem[3:].startswith('Hl'):graphic='jbBgHl'
    if stem.endswith('ListBack') and stage=='3':graphic='jbBgStep21';palette='ybBgStep21'
    return graphic,palette


def overlay_proof(rom):
    table=struct.unpack_from('<I',rom,0x50)[0];fat=struct.unpack_from('<I',rom,0x48)[0]
    _,load,_,_,_,_,fid,flags=struct.unpack_from('<8I',rom,table+137*32)
    a,b=struct.unpack_from('<II',rom,fat+fid*8)
    code=codeCompression.decompress(rom[a:b]) if flags>>24&1 else rom[a:b]
    def word(addr):return struct.unpack_from('<I',code,addr-load)[0]
    def string(addr):return code[addr-load:addr-load+96].split(bytes(1))[0].decode('ascii')
    def direct_name(pc):
        op=struct.unpack_from('<H',code,pc-load)[0]
        if op&0xf800!=0x4800:raise ValueError(f'Unexpected selector opcode at {pc:x}')
        return string(word(((pc+4)&~3)+(op&255)*4))
    expected={0x21775ea:'char/jtMain.nce.l',0x21775f8:'char/jbMain.nce.l',0x2177606:'char/jtBgMain.ncg.l',
              0x217760e:'char/jtBgMain.ncl.l',0x2177616:'char/jtObjMain.ncg.l',0x217761e:'char/xtObjMain.ncl.l',
              0x2177626:'char/jbBgStep1.ncg.l',0x217762e:'char/jbBgStep1.ncl.l',0x2177636:'char/jbObjMain.ncg.l',
              0x217763e:'char/ybObjMain.ncl.l',0x2177654:'char/jtTop.nsc.l',0x2177658:'char/jtStep1.nsc.l',
              0x217498a:'char/jbBgHl.ncg.l'}
    assert all(direct_name(pc)==v for pc,v in expected.items())
    assert code[0x218c244-load:0x218c244-load+8]==b'jefgisk\0'
    highlights=[string(word(pc))for pc in range(0x218d034,0x218d084,4)]
    assert len(highlights)==20 and all(x.endswith('.nsc.l')for x in highlights)
    return {'overlay':137,'sha256':hashlib.sha256(code).hexdigest(),'initial_files':expected,'highlight_maps':highlights}


def make(rom, out, publish_media):
    out.mkdir(parents=True,exist_ok=True)
    with open_retail(rom)as (game,fs):
        original=game[slice(*fs[CONTAINER])]
        fsdata=content(original);proof=overlay_proof(game)
    pack=PackWriter(out/'packs',PREFIX)
    records=[];ids={};source_count=Counter();coverage=Counter()
    def png(image):return pack.add(encode(image),'image/png')
    def make_view(row,suffix,kind,label,image,dependencies,**fields):
        if image.getchannel('A').getbbox() is None:return None
        view={k:row[k]for k in ('category','source_container','member','format','original','locale','inner_file')}
        view.update(id=row['id']+'/'+suffix,kind=kind,label_en=label,status='preview',preview=png(image),
                    width=image.width,height=image.height,bindings=dependencies,**fields)
        records.append(view);return view
    for path,(fid,stored,data) in fsdata.items():
        orig=path[:-2]if path.endswith('.l')else path
        basis,ext=orig.rsplit('.',1)
        if ext not in ART:continue
        stem=Path(basis).name;lang=LANGUAGES.get(stem[0],'Shared')
        row=dict(id=f'{CONTAINER}#{fid}',kind=ART_KIND[ext],category='Nintendo Wi-Fi setup',source_container=CONTAINER+'/'+path,
                 inner_file=path,member=[fid],format=ext.upper(),locale=lang,label_en=f'{stem} · {ART[ext]}',
                 status='component',original=pack.add(stored,'application/octet-stream'),
                 sha256=hashlib.sha256(stored).hexdigest(),decoded_sha256=hashlib.sha256(data).hexdigest())
        if path.endswith('.l'):row['decoded']=pack.add(data,'application/octet-stream')
        if ext in ('ncl','plt'):
            pp=palettes(data);im=palette_image(pp)
            row.update(status='preview',preview=png(im),width=im.width,height=im.height,colours=len(pp.colors))
        if ext=='NFTR':
            for start,n,im in font_sheet(data):
                make_view(row,f'glyphs/{start}','font',f'{stem} · glyphs {start}–{start+n-1}',im,[row['id']])
        if ext=='nce':row['cells']=len(native_cells(data))
        if ext=='ncg':row.update(bpp=4,tiles=len(data)//32,status_note='Original 4bpp character tiles. Color and placement are supplied by the bound screen or object layout.')
        if ext=='nsc':row.update(status_note='Native screen map. Character graphics and a live palette are separate resources.')
        if ext=='nce':row['status_note']='Stored sprite cell descriptors and original OAM entries.'
        ids[path]=row;records.append(row);source_count[ext]+=1
    # Direct, documented hardware menu icon external to the child executable.
    g=tiles(fsdata['move/banner.char'][2]);p=palettes(fsdata['move/banner.plt'][2]);im=plane(g,p,32,32)
    ids['move/banner.char'].update(width=32,height=32,status='preview',preview=png(im),bindings=[ids['move/banner.plt']['id']])

    for path,row in ids.items():
        stem=Path(path).name.split('.')[0];locale=stem[0]
        if row['format']=='NCG':
            top=stem[1]=='t'
            if 'ObjMain' in stem:
                pf=template('char/xtObjMain.ncl.l' if top else 'char/ybObjMain.ncl.l',locale)
            elif top:pf=template('char/jtBgMain.ncl.l',locale)
            elif 'BgHl' in stem:pf=template('char/jbBgStep1.ncl.l',locale)
            else:pf=template('char/'+('j' if stem.endswith('Step1') else 'y')+stem[1:]+'.ncl.l',locale)
            if pf not in fsdata:raise ValueError(f'Missing utility palette for {path}: {pf}')
            gr=tiles(fsdata[path][2]);pal=palettes(fsdata[pf][2]);wt=min(32,gr.total_tiles)
            if wt<=0:raise ValueError('Empty Wi-Fi tile bank')
            ht=(gr.total_tiles+wt-1)//wt
            padded=sp.NCGR(4,True,gr.tile_data+bytes((wt*ht-gr.total_tiles)*32),wt,ht,0)
            variants=[]
            for i in range(min(16,len(pal.colors)//16)):
                im=plane(padded,pal,wt*8,ht*8,i)
                variants.append(dict(label=f'Palette bank {i}',palette=ids[pf]['id'],bank=i,preview=png(im)))
            row.update(status='preview',preview=variants[0]['preview'],width=wt*8,height=ht*8,
                       palette_variants=variants,bindings=[ids[pf]['id']],
                       status_note='Stored tile order with the utility palette. Screen and sprite layouts select the individual tiles and colors.')
            coverage['tile_banks']+=1
        elif row['format']=='NCE':
            prefix=stem[:2];top=prefix[1]=='t'
            gfx=f'char/{prefix}ObjMain.ncg.l'
            palette=template('char/xtObjMain.ncl.l'if top else 'char/ybObjMain.ncl.l',locale)
            cells=native_cells(fsdata[path][2]);gr=tiles(fsdata[gfx][2]);pal=palettes(fsdata[palette][2]);mapping=0 if top else 2
            largest=max((o.tile<<mapping)+(o.width//8)*(o.height//8) for _,c in cells for o in c.oams)
            assert largest==gr.total_tiles
            for i,(tag,cell) in enumerate(cells):
                if not cell.oams:continue
                im=sp.compose_ncer_cell(cell,gr,pal,mapping)
                make_view(row,f'cell/{i}','sprite',f'{row["locale"]} · {"upper" if top else "lower"} screen sprite {i}',
                          im,[ids[gfx]['id'],ids[palette]['id'],row['id']],cell=i,native_cell_tag=tag,
                          binding_method='Wireless utility initialization and hardware OBJ tile address span')
                coverage['native_sprite_cells']+=1
        elif row['format']=='NSC':
            rt=route(stem)
            if not rt:continue
            if locale=='x':langs=LANGUAGES.keys()
            elif locale=='y':langs=[x for x in LANGUAGES if x!='j']
            else:langs=[locale]
            for language in langs:
                gf=template('char/'+rt[0]+'.ncg.l',language)
                pf=template('char/'+rt[1]+'.ncl.l',language)
                if gf not in fsdata or pf not in fsdata:continue
                raw=fsdata[path][2];w=256
                if len(raw)%64:continue
                h=len(raw)//64*8
                gr=tiles(fsdata[gf][2]);cl=palettes(fsdata[pf][2])
                words=np.frombuffer(raw,dtype='<u2');tile=words&1023
                px=np.frombuffer(gr.tile_data,dtype='u1')
                blocks=np.stack((px&15,px>>4),axis=1).reshape(-1,8,8)
                missing=tile>=len(blocks)
                grid=blocks[np.minimum(tile,len(blocks)-1)].copy()
                grid[missing]=0
                flip=(words&1024)!=0;grid[flip]=grid[flip,:,::-1]
                flip=(words&2048)!=0;grid[flip]=grid[flip,::-1,:]
                alpha=grid!=0
                grid=grid.astype('u2')+((words>>12).astype('u2')*16)[:,None,None]
                assembly=lambda z:z.reshape(h//8,32,8,8).transpose(0,2,1,3).reshape(h,w)
                im=colour(assembly(grid),cl.colors,assembly(alpha))
                unresolved=int(missing.sum())
                note='Stored Wi-Fi screen layer. The utility adds message text and can change palette colors while running.'
                if unresolved:note=f'{unresolved} map cells address additional VRAM tiles. They are transparent in this stored-layer preview.'
                view=make_view(row,f'layer/{language}','background',f'{LANGUAGES[language]} · {stem} screen layer',im,
                               [ids[gf]['id'],ids[pf]['id'],row['id']],missing_tile_cells=unresolved,
                               binding_method='Wireless utility screen-stage resource family',status_note=note)
                if view and 'Hl' in stem:
                    # The original focus tile bank is global. During actual
                    # gameplay the exact same focus map can use another menu's
                    # live palette (e.g. jb4HlSet1 in the Step 2 menu).
                    variants=[]
                    for alt in ('jbBgStep1','ybBgStep2','ybBgStep3','ybBgOption'):
                        pp=template('char/'+alt+'.ncl.l',language)
                        if pp not in fsdata:continue
                        cols=palettes(fsdata[pp][2])
                        alt_image=colour(assembly(grid),cols.colors,assembly(alpha))
                        variants.append(dict(label=Path(pp).name.split('.')[0],palette=ids[pp]['id'],preview=png(alt_image)))
                    view['palette_variants']=variants
                    view['status_note']+=' The focus layer uses the current menu palette; the stored stage palettes are available here.'
                if view:coverage['partial_layers' if unresolved else 'complete_layers']+=1
    assert sum(source_count.values())==384
    packs=pack.finish()
    shards=write_shards(records,out/'shards',PREFIX+'/index')
    root=dict(schema=1,coverage_href='/tongari-boushi-to-oshare-na-mahou-tsukai-archive/data/original-wifi-coverage.json',source=dict(romSha256=RETAIL_SHA,revision='Japanese Rev 1',container=CONTAINER,
              containerSha256=hashlib.sha256(original).hexdigest()),records_source=sum(source_count.values()),record_count=len(records),
              nested_files=len(fsdata),formats=dict(source_count),categories=['Nintendo Wi-Fi setup'],shards=shards,
              preview_count=sum(bool(r.get('preview'))for r in records))
    audit=dict(summary=root,packs=packs,coverage=coverage,native_checks=proof)
    (out/'audit.json').write_text(json.dumps(audit,indent=2),encoding='utf8')
    if publish_media:
        from verify_original_wifi import verify
        checks=verify(rom,out)
        publish(out/'packs',PREFIX);publish_shards(out/'shards',PREFIX+'/index')
        checks['remote']=verify_remote(audit)
        witness=json.loads(Path(__file__).with_name('original_wifi_live_reference.json').read_text(encoding='utf8'))
        if witness['cartridge_sha256']!=RETAIL_SHA:raise ValueError('Verification uses a different cartridge')
        artifact=dict(source=root['source'],native_checks=proof,live_vram=witness,render_checks=checks,
                      coverage=coverage,excluded='Executable, message and sound payloads are outside this graphics catalog.')
        (SITE/'public/data/original-wifi-coverage.json').write_text(json.dumps(artifact,indent=2)+'\n',encoding='utf8')
        (SITE/'public/data/original-wifi.json').write_text(json.dumps(root,indent=2)+'\n',encoding='utf8')
    print(len(records),root['preview_count'],coverage,len(packs),sum(p['bytes']for p in packs))

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument('rom',type=Path);cli.add_argument('out',type=Path)
    cli.add_argument('--publish',action='store_true')
    args=cli.parse_args();make(args.rom,args.out,args.publish)
