"""Build the original-cartridge 2D gallery, with an exact download for each Nitro member.



Usage: python scripts/build_original_2d.py original.nds X:/scratch/render --publish

The translation tools checkout is a sibling of this archive repository.

"""

import argparse

from collections import Counter, defaultdict

from functools import lru_cache

import hashlib

import json

from pathlib import Path

import re

import struct



from original_ds_resources import open_retail, leaves, RETAIL_SHA

from original_ds_packs import PackWriter, publish

from original_ds_render import animation_preview, colour, encode, palette_image, plane, screen, sequences, sp

import numpy as np

from PIL import Image



SITE = Path(__file__).resolve().parents[1]

FORMAT = {b'RGCN':'NCGR', b'RBCN':'NCBR', b'RLCN':'NCLR', b'RECN':'NCER',

          b'RCSN':'NSCR', b'RNAN':'NANR', b'RTFN':'NFTR',

          b'RCMN':'NMCR', b'RAMN':'NMAR'}

NAMES = {'NCGR':'Character graphics', 'NCBR':'Bitmap graphics', 'NCLR':'Palette',

         'NCER':'Sprite cells', 'NSCR':'Screen map','NANR':'Animation bank','NFTR':'Font',

         'NMCR':'Multi-cell layout','NMAR':'Multi-cell animation'}

COMP_KIND={'NCLR':'palette','NANR':'animation','NMAR':'animation','NFTR':'font'}

PREFIX='assets/ds/original-2d'

BINDINGS = json.loads((Path(__file__).with_name('original_ds_bindings.json')).read_text(encoding='utf8'))





def category(path):

    if path.startswith('2d/inputmagic/') or path.startswith('inputstr/'):return 'Keyboards and magic'

    if path=='2d/pic2d.ofs':return 'Classroom boards and cards'

    if path.startswith('magazine/'):return 'Magazines'

    if path.startswith('item/') or path.startswith('coordinate/'):return 'Items and outfits'

    if path.startswith(('npcstamp/','trendranking/')):return 'Residents and rankings'

    if path.startswith(('2d/mainmenu/','title/')) or path in ('2d/staffroll.lzs','2d/logo.lzs'):return 'Title and credits'

    if path.startswith(('minigame/','ucc/')):return 'Games and activities'

    if path.startswith(('pc_shop/','shop/','shop')) or any(s in path for s in ('buyitem','order','meal','customer','shop','price')):return 'Shops and food'

    if path.startswith(('mydesign/',)) or any(s in path for s in ('design','material','signboard','decal','brandlogo')):return 'Design and crafts'

    if path.startswith(('model/','map/')):return 'World and places'

    return 'Menus and interfaces'





def token(path, member):

    return path+'#'+('.'.join(str(x)for x in member) or 'file')





def packed_png(pack, image):

    return pack.add(encode(image),'image/png')





def index_stamp(rec):

    return '.'.join(map(str,rec)) or 'File'





def font_sheet(raw):

    pos=struct.unpack_from('<H',raw,12)[0]

    while pos+8<=len(raw):

        tag=raw[pos:pos+4];n=struct.unpack_from('<I',raw,pos+4)[0]

        if n<8 or pos+n>len(raw):break

        if tag==b'PLGC':

            w,h,cell=struct.unpack_from('<BBH',raw,pos+8)

            bpp=raw[pos+14];rotation=raw[pos+15]

            if not w or not h or not cell or bpp not in (1,2,4,8):break

            glyphs=(n-16)//cell

            if not glyphs:break

            # Decode a page in the original stored glyph orientation. Raw font retains all mappings.

            per_page=256

            for start in range(0,glyphs,per_page):

                count=min(glyphs-start,per_page)

                px=np.frombuffer(raw,dtype='u1',count=count*cell,offset=pos+16+start*cell).reshape(count,cell)

                bits=np.unpackbits(px,axis=1,bitorder='big')[:,:w*h*bpp].reshape(count,h,w,bpp)

                levels=(bits*(1 << np.arange(bpp-1,-1,-1))).sum(axis=3)

                levels=(levels*255//((1<<bpp)-1)).astype('u1')

                if rotation in (1,2,3):levels=np.rot90(levels,k=rotation,axes=(1,2))

                gh,gw=levels.shape[1:];atlas=np.zeros(((count+15)//16*gh,16*gw,4),dtype='u1')

                for i,g in enumerate(levels):

                    y,x=divmod(i,16);dst=atlas[y*gh:(y+1)*gh,x*gw:(x+1)*gw];dst[:,:,:3]=255;dst[:,:,3]=g

                yield start,count,Image.fromarray(atlas)

            return

        pos+=n

    raise ValueError('No supported NFTR glyph block')





def build(rom, out, publish_media=False, reference_review=None, reuse=None):

    out=Path(out);out.mkdir(parents=True,exist_ok=True)

    writer=PackWriter(out/'packs',PREFIX)
    if reuse:writer.reuse(reuse)

    records=[];issues=Counter();counts=Counter();per_file={};rows_by_id={}

    explicit_animation=defaultdict(set)
    for gf,g,pf,p,lf,l,af,a in BINDINGS['animations']:
        explicit_animation[(af,(a,))].add((gf,(g,),pf,(p,),lf,(l,)))
    ext=defaultdict(list)

    for entry in BINDINGS['external']:

        gfile,gi,pfile,pi,lfile,li=entry

        if all(isinstance(x,int) for x in (gi,pi,li)):

            ext[gfile].append((gi,pfile,pi,lfile,li))

    old=json.loads((SITE/'public/data/manifest.json').read_text(encoding='utf8'))

    labels={}

    for row in old:

        if row.get('category') in ('item_icon','language_tile'):

            labels[(row['source_container'].replace('.ofs','.lzs') if row['category']=='language_tile' and 'mgcall' not in row['source_container'] else row['source_container'],row['ncgr_inner_index'])]=(row.get('label_en'),row.get('label_jp'))

    def insert(rec):

        if rec['id'] in rows_by_id:raise ValueError('Duplicate id: '+rec['id'])

        rows_by_id[rec['id']]=rec;records.append(rec)

        return rec

    lookup=json.loads((SITE/'public/data/savefile_lookups.json').read_text(encoding='utf8'))
    visuals=json.loads((SITE/'public/data/save_visuals.json').read_text(encoding='utf8'))
    item_names=defaultdict(list)
    for item_id,index in enumerate(visuals['itemIcons']):
        name=lookup['items'].get(str(item_id))
        if name and isinstance(index,int) and index>=0 and name not in item_names[index]:item_names[index].append(name)
    with open_retail(rom) as (rom_data, files):

        @lru_cache(maxsize=20)

        def bank(path):

            a,b=files[path]

            return {obj.path:obj for obj in leaves(rom_data[a:b]) if obj.data[:4] in FORMAT}

        def process(path, objmap):

            animations=defaultdict(list)
            for gfile,gi,pfile,pi,lfile,li,afile,ai in BINDINGS['animations']:
                if gfile==path:animations[((gi,),pfile,(pi,),lfile,(li,))].append((afile,(ai,)))
            recs={};decoded={};sprite_sets=defaultdict(list);done=set();bound=set()

            def value(file, loc):

                obj=bank(file)[loc]

                key=file,loc

                if key not in decoded:

                    parser={b'RECN':sp.parse_ncer,b'RGCN':sp.parse_ncgr,b'RBCN':sp.parse_ncgr,b'RLCN':sp.parse_nclr}.get(obj.data[:4])

                    decoded[key]=parser(obj.data if obj.data[:4]!=b'RBCN' else b'RGCN'+obj.data[4:]) if parser else obj.data

                return decoded[key]

            def base_record(kind,loc,fmt,name):

                return dict(category=category(path),source_container=path,member=list(loc),kind=kind,format=fmt,label_en=name)

            for loc,obj in objmap.items():

                fmt=FORMAT[obj.data[:4]]

                part=base_record(COMP_KIND.get(fmt,'component'),loc,fmt,NAMES[fmt]+' '+index_stamp(loc))

                part.update(id=token(path,loc),status='component',sha256=hashlib.sha256(obj.data).hexdigest(),original=writer.add(obj.data,'application/octet-stream'))

                recs[loc]=insert(part);counts[fmt]+=1

                try:

                    if fmt=='NCLR':

                        pal=value(path,loc);im=palette_image(pal);part.update(status='preview',preview=packed_png(writer,im),width=im.width,height=im.height,colours=len(pal.colors),bpp=pal.bpp)

                    elif fmt in ('NCGR','NCBR'):

                        gr=value(path,loc);part.update(bpp=gr.bpp,tiles=gr.total_tiles)

                    elif fmt=='NCER':part['cells']=len(value(path,loc).cells)

                    elif fmt=='NSCR':part['width'],part['height']=struct.unpack_from('<HH',obj.data,24)

                    elif fmt=='NANR':

                        sq=sequences(obj.data)

                        timeline=dict(units='DS display ticks',format=['cell','ticks','x','y','rotation_u16','scale_x_4096','scale_y_4096'],

                                      sequences=[dict(start=start,mode=mode,frames=frames)for start,mode,frames in sq])

                        part.update(sequences=len(sq),frames=sum(len(x[2])for x in sq),timeline=writer.add(json.dumps(timeline,separators=(',',':')).encode(),'application/json'))

                    elif fmt=='NFTR':

                        for start,num,im in font_sheet(obj.data):

                            label=f'Glyphs {start}–{start+num-1}'

                            child=base_record('font',loc,'NFTR',label);child.update(id=part['id']+f'/glyphs/{start}',preview=packed_png(writer,im),original=part['original'],status='preview',width=im.width,height=im.height)

                            insert(child)

                except (IndexError,ValueError,struct.error)as e:

                    part['status_note']=str(e);issues['decode: '+str(e)]+=1

            def animated(g, pf, p, lf, l, af, a, images, binding):
                permitted=explicit_animation.get((af,a))
                if permitted and (path,g,pf,p,lf,l) not in permitted:return
                raw=bank(af).get(a)
                if raw is None or raw.data[:4]!=b'RNAN':return
                for seq_id,seq in enumerate(sequences(raw.data)):
                    ident='anim:'+':'.join([token(af,a),*binding])+f':{seq_id}'
                    if ident in rows_by_id:continue
                    try:blob,(w,h)=animation_preview(seq,value(lf,l).cells,images)
                    except (ValueError,IndexError,struct.error)as exc:
                        issues['animation: '+str(exc)]+=1;continue
                    r=base_record('animation',a,'NANR',f'Animation {index_stamp(a)} · sequence {seq_id}')
                    r.update(id=ident,source_container=af,category=category(af),
                             status='preview',preview=writer.add(blob,'image/apng'),width=w,height=h,
                             original=writer.add(raw.data,'application/octet-stream'),
                             bindings=[token(af,a),*binding],frames=len(seq[2]),sequence=seq_id,start_frame=seq[0],play_mode=seq[1])
                    insert(r)
            def compose(g, pfile, p, lfile, l, why, role=None):

                key=(g,pfile,p,lfile,l)

                if key in done:return

                done.add(key)

                try:

                    extbank=bank(pfile);lp=bank(lfile)

                    if g not in objmap or p not in extbank or l not in lp or objmap[g].data[:4]not in (b'RGCN',b'RBCN') or extbank[p].data[:4]!=b'RLCN' or lp[l].data[:4]not in (b'RECN',b'RCSN'):return

                    gr=value(path,g);pal=value(pfile,p);raw=lp[l].data;fmt=FORMAT[raw[:4]]

                    binding=[token(path,g),token(pfile,p),token(lfile,l)]

                    if fmt=='NSCR':

                        im=screen(raw,gr,pal);images=[im]

                    else:

                        cell=value(lfile,l)

                        images=[sp.compose_ncer_cell(c,gr,pal,cell.mapping_type) if c.oams else None for c in cell.cells]

                    base_name=role or labels.get((path,g[-1]),(None,None))[0]

                    if not base_name:base_name=('Background ' if fmt=='NSCR' else 'Sprite ')+index_stamp(g)

                    # Cell banks and maps are separate, faithfully rendered appearances

                    # of the same downloadable graphics data.

                    for frame,im in enumerate(images):

                        if im is None or not im.getchannel('A').getbbox():continue

                        label=base_name+(f' · cell {frame}' if len(images)>1 else '')

                        child=base_record('background' if fmt=='NSCR' else 'sprite',g,fmt,label)

                        child.update(id='view:'+':'.join(binding)+f':{frame}',status='preview',preview=packed_png(writer,im),width=im.width,height=im.height,bindings=binding,binding_method=why,cell=frame,original=recs[g]['original'])

                        if (extra:=labels.get((path,g[-1]))) and extra[1]:child['label_jp']=extra[1]

                        insert(child)

                    bound.add(g)

                    if fmt=='NCER':
                        for af,aa in animations.get(key,[]):
                            animated(g,pfile,p,lfile,l,af,aa,images,binding)
                        if lfile!=path and lfile.endswith('/pack2.lzs'):
                            aa=l[:-1]+(l[-1]+1,)
                            if aa in bank(lfile) and bank(lfile)[aa].data[:4]==b'RNAN':
                                animated(g,pfile,p,lfile,l,lfile,aa,images,binding)
                    if fmt=='NCER' and lfile==path:

                        sprite_sets[l].append((g,pfile,p,images,binding))

                except (ValueError,IndexError,struct.error,ZeroDivisionError)as e:

                    issues['composition: '+str(e)]+=1

            def variants(g, layout, choices, name):

                """Show every selectable source palette without asserting a default game choice."""

                from dataclasses import replace

                gr=value(path,g)

                dwidth=gr.declared_w_tiles*8; dheight=gr.declared_h_tiles*8

                pal=value(path,choices[0][0])

                neutral=replace(pal, colors=[(i,i,i) for i in range(16)])

                if layout is None:

                    indices=[np.asarray(plane(gr,neutral,dwidth,dheight))[:,:,0]]

                else:

                    cells=value(path,layout)

                    indices=[np.asarray(sp.compose_ncer_cell(c,gr,neutral,cells.mapping_type))[:,:,0] if c.oams else None for c in cells.cells]

                for cell,ix in enumerate(indices):

                    if ix is None or not np.any(ix):continue

                    options=[]

                    for pref,bank_id in choices:

                        pal=value(path,pref);colours=pal.bank_colors(bank_id)

                        im=colour(ix,colours,ix!=0)

                        ref=packed_png(writer,im)

                        bname=f'Palette {pref[-1]}' + (f' · bank {bank_id}' if bank_id else '')

                        options.append(dict(label=bname,preview=ref,palette=token(path,pref),bank=bank_id))

                    r=base_record('sprite' if layout is not None else 'icon',g,'NCER' if layout is not None else 'NCGR',name+(f' · cell {cell}'if len(indices)>1 else ''))

                    b=[token(path,g),token(path,choices[0][0])]

                    if layout is not None:b.append(token(path,layout))

                    r.update(id='palettes:'+token(path,g)+f':{cell}',width=ix.shape[1],height=ix.shape[0],status='preview',preview=options[0]['preview'],original=recs[g]['original'],bindings=b,binding_method='stored palette alternatives',palette_variants=options)

                    insert(r)

                bound.add(g)



            # ABI-backed tables recovered from original overlays and audited layouts.

            for g,pf,p,lf,l in list(animations):
                compose(g,pf,p,lf,l,'native animation binding')
            for g,p,l in BINDINGS['bindings'].get(path,[]):compose((g,),path,(p,),path,(l,),'reviewed cartridge binding')

            for g,pf,p,lf,l in ext.get(path,[]):compose((g,),pf,(p,),lf,(l,),'native resource table')

            if path in ('2d/selwindow/selwd1.lzs','2d/selwindow/selwd2.lzs'):

                for gg,pp,ll in ((3,4,6),(3,5,6),(8,10,12),(9,11,13)):

                    compose((gg,),path,(pp,),path,(ll,),'parallel window arrays')

            parents=defaultdict(dict)

            for loc,obj in objmap.items():

                if loc:parents[loc[:-1]][loc[-1]]=obj.data[:4]

            if path.startswith('2d/inputmagic/') and re.search(r'/mgc(?:all\.ofs|0[1234569](?:[bc])?\.lzs)$',path):

                partner='2d/inputmagic/'+('mgc80.ofs' if 'mgcall' in path else 'mgc00.ofs')

                for g in objmap:

                    if objmap[g].data[:4]==b'RGCN':

                        for pi in (0,2):

                            compose(g,partner,(pi,),partner,(pi+1,),'retail spell keyboard')

            if path in ('npcstamp/npcstamp.ofs','trendranking/npcicon.ofs'):

                target='npcstamp/npcstpcmn.lzs' if path.startswith('npcstamp') else path

                for g,obj in objmap.items():

                    if obj.data[:4]==b'RGCN':

                        for pi,palobj in bank(target).items():

                            if palobj.data[:4]==b'RLCN':

                                role=(lookup['npcs'].get(str(998+g[-1]),str(998+g[-1])) + ' · resident emblem') if path.startswith('trendranking') and 2<=g[-1]<142 else 'Vacant resident slot' if path.startswith('trendranking') and g[-1]==142 else None

                                compose(g,target,pi,target,(0,),'retail resident stamp layout',role)

            for parent,sigs in parents.items():

                gs=[i for i,t in sigs.items()if t in (b'RGCN',b'RBCN')];ps=[i for i,t in sigs.items()if t==b'RLCN'];ls=[i for i,t in sigs.items()if t in (b'RCSN',b'RECN')]

                if len(gs)==len(ps)==len(ls) and gs:
                    groups=list(zip(gs,ps,ls))
                    contiguous=all(max(g)-min(g)<=3 for g in groups)
                    distinct=all(max(left)<min(right) for left,right in zip(groups,groups[1:]))
                    if contiguous and distinct:
                        for gr,pl,ly in groups:
                            if parent+(gr,) not in bound:
                                compose(parent+(gr,),path,parent+(pl,),path,parent+(ly,),'ordered self-contained group')
                for i in gs:

                    g=parent+(i,)

                    if g in bound:continue

                    if path=='mydesign/brandlogo.ofs':

                        variants(g,None,[(parent+(i+20,),j)for j in range(16)],f'Brand mark {i}')

                        continue

                    if path in ('2d/designlogo.lzs','2d/signboard.lzs') and i>=160:

                        end=166 if path=='2d/designlogo.lzs' else 172

                        variants(g,None,[(parent+(j,),0)for j in ps if j>=end],f'Design template {i-160+1}')

                        continue

                    if path in ('2d/expect.ofs','item/itemsubpanel.lzs','item/itemsubpane2.lzs') and i-1 in ls:

                        variants(g,parent+(i-1,),[(parent+(j,),0)for j in ps],f'Item panel {i}')

                        continue

                    if path=='coordinate/crdiicon.lzs':

                        compose(g,'global.lzs',(5,),path,parent+(i-1,),'standard item icon palette')

                        continue

                    if path in ('item/itemicon.ofs','2d/pcshp_base.lzs'):

                        pf='global.lzs' if path.startswith('item/') else path

                        pi=(5,) if path.startswith('item/') else parent+(i+1,)

                        gr=value(path,g);w,h=(32,32) if path.startswith('item/') else (64,32)

                        im=plane(gr,value(pf,pi),w,h)

                        role=labels.get((path,i),(None,None))[0] or f'Shop counter {i//4+1}'

                        r=base_record('icon',g,'NCGR',role);r.update(id='icon:'+token(path,g),width=w,height=h,status='preview',preview=packed_png(writer,im),original=recs[g]['original'],bindings=[token(path,g),token(pf,pi)],binding_method='native icon dimensions and palette')

                        if path=='item/itemicon.ofs' and item_names[i]:
                            r['label_en']=item_names[i][0]
                            r['item_names']=item_names[i]
                        insert(r);bound.add(g);continue

                    p=l=None

                    # Recurring four-part sprite chunks can contain the NANR

                    # after the palette or immediately before the NCER.

                    if i+1 in ps and i+2 in ls:p,l=i+1,i+2

                    elif i+1 in ps and i-1 in ls:p,l=i+1,i-1

                    elif i-1 in ps and i+1 in ls:p,l=i-1,i+1

                    elif i-1 in ls and len(ps)==1:p,l=ps[0],i-1

                    elif i+1 in ls and len(ps)==1:p,l=ps[0],i+1

                    elif len(gs)==1 and len(ps)==1 and len(ls)==1:p,l=ps[0],ls[0]

                    if p is not None:compose(g,path,parent+(p,),path,parent+(l,),'native adjacent group')

                # Equal-length uninterrupted component arrays are common in menu

                # banks. Require all three arrays to be contiguous and in order.

                for kind in (b'RCSN',b'RECN'):

                    group_l=[i for i in ls if sigs[i]==kind]

                    if len(gs)>1 and len(gs)==len(ps)==len(group_l) and all(max(arr)-min(arr)+1==len(arr)for arr in (gs,ps,group_l)):

                        for g,p,l in zip(gs,ps,group_l):

                            if parent+(g,)not in bound:compose(parent+(g,),path,parent+(p,),path,parent+(l,),'parallel native arrays')

                # A directly adjacent animation and cell bank share a layout.

                for i,t in sigs.items():

                    if t!=b'RNAN':continue

                    a=parent+(i,);eligible=[]

                    if sigs.get(i+1)==b'RECN' and sigs.get(i+2) in (b'RGCN',b'RBCN') and sigs.get(i+3)==b'RLCN':eligible=[i+1]

                    elif sigs.get(i+1)==b'RECN' and sigs.get(i+2) in (b'RGCN',b'RBCN') and len(ps)<=1:eligible=[i+1]

                    elif sigs.get(i-1)==b'RECN' and sigs.get(i-2)==b'RLCN' and sigs.get(i-3)in (b'RGCN',b'RBCN'):eligible=[i-1]

                    elif sigs.get(i-1)==b'RECN':eligible=[i-1]
                    elif len([c for c in ls if sigs[c]==b'RECN'])==1:eligible=[c for c in ls if sigs[c]==b'RECN']

                    for l in eligible:

                        for g,pf,p,imgs,bind in sprite_sets[parent+(l,)]:

                            animated(g,pf,p,path,parent+(l,),path,a,imgs,bind)
            for loc,obj in objmap.items():

                if obj.data[:4] not in (b'RGCN',b'RBCN') or loc in bound:continue

                gr=value(path,loc)

                if not gr.tile_data or not any(gr.tile_data):

                    recs[loc]['status_note']='Unused, empty graphics in the original cartridge.'

                    continue

                px = np.frombuffer(gr.tile_data,dtype='u1')

                if gr.bpp==4:px=np.stack((px&15,px>>4),axis=1).reshape(-1)

                total=gr.total_tiles

                wt=gr.declared_w_tiles

                ht=gr.declared_h_tiles

                if wt<=0 or ht<=0 or wt*ht!=total:

                    wt=next((k for k in (32,16,8,4,2) if k<=total and not total%k),1)

                    ht=total//wt

                px=px[:total*64].reshape(ht,wt,8,8).transpose(0,2,1,3).reshape(ht*8,wt*8) if gr.tiled else px.reshape(ht*8,wt*8)

                grey=(px.astype('u2')*255//((1<<gr.bpp)-1)).astype('u1')

                raw=Image.fromarray(grey)

                recs[loc].update(preview=packed_png(writer,raw),width=raw.width,height=raw.height,

                                 status_note='Original palette indices, shown in grayscale. The final palette or placement is unconfirmed.')

            for loc,rec in recs.items():

                if rec['status']=='component' and 'status_note'not in rec:

                    rec['status_note']={'NCER':'Native object layout. Its graphics and colors are supplied by a separate resource.',

                    'NSCR':'Native screen layout. Its graphics and colors are supplied by a separate resource.',

                    'NCGR':'Palette-indexed graphics. A separate palette and layout determine its appearance.',

                    'NANR':'Native animation instructions. Playback depends on the bound sprite cells and transforms.'}.get(rec['format'],'Native component data.')

            return len(bound)

        for i,path in enumerate(files):

            objmap=bank(path)

            if not objmap:continue

            before=len(records)

            bound=process(path,objmap)

            per_file[path]=dict(parts=len(objmap),graphics=sum(x.data[:4] in (b'RGCN',b'RBCN')for x in objmap.values()),bound_graphics=bound,records=len(records)-before)

            if len(per_file)%25==0:print(f'{len(per_file)} banks; {len(records)} records; {len(writer.packs)} full packs',flush=True)

        # The DS menu icon lives in the cartridge header, outside the named filesystem.

        banner=struct.unpack_from('<I',rom_data,0x68)[0]

        tiles=rom_data[banner+0x20:banner+0x220];colours=rom_data[banner+0x220:banner+0x240]

        native=[sp._bgr555_to_rgb(c[0]) for c in struct.iter_unpack('<H',colours)]

        data=np.frombuffer(tiles,dtype='u1')

        ix=np.stack((data&15,data>>4),axis=1).reshape(4,4,8,8).transpose(0,2,1,3).reshape(32,32)

        for index,(buf,im,title,fmt,k) in enumerate(((tiles,colour(ix,native,ix!=0),'DS game menu icon','DS banner icon','icon'),

                (colours,palette_image(sp.NCLR(4,native)),'DS game menu icon palette','RGB555','palette'))):

            insert(dict(id=f'header/banner#{index}',category='Title and credits',source_container='header/banner',member=[index],kind=k,format=fmt,

                label_en=title,status='preview',preview=packed_png(writer,im),original=writer.add(buf,'application/octet-stream'),

                sha256=hashlib.sha256(buf).hexdigest(),width=im.width,height=im.height))

    packlist=writer.finish()

    # Never write provenance or links pointing to a different revision.

    native=sum(counts.values())

    assert len(per_file)==274 and native==10826, (len(per_file),native,counts)

    info=dict(schema=1,source=dict(romSha256=RETAIL_SHA,revision='Japanese Rev 1'),named_files=len(files),

              native_parts=native,containers=len(per_file),formats=counts,record_count=len(records),

              categories=sorted({r['category'] for r in records}))

    from original_index_shards import write_shards,publish_shards

    info['shards']=write_shards(records,out/'shards',PREFIX+'/index')

    (out/'audit.json').write_text(json.dumps(dict(summary=info,files=per_file,notes=issues,packs=packlist),indent=2),encoding='utf8')

    if publish_media:
        from verify_original_2d import verify, old_gallery, golden_matches, magazine_matches, verify_remote, install_verified
        catalog,checks=verify(rom,out)
        checks['earlier_gallery']=old_gallery(catalog)
        magazine={}
        if reference_review:
            checks['checked_retail_pictures']=golden_matches(catalog,reference_review)
            magazine=magazine_matches(catalog,reference_review)
        publish(out/'packs',PREFIX)
        publish_shards(out/'shards',PREFIX+'/index')
        install_verified(catalog,checks,magazine,verify_remote(catalog.audit))
    print('FINISHED',len(records),len(packlist),sum(p['bytes']for p in packlist),flush=True)





if __name__=='__main__':

    cli=argparse.ArgumentParser(description=__doc__)

    cli.add_argument('rom',type=Path)

    cli.add_argument('out',type=Path)

    cli.add_argument('--publish',action='store_true')

    cli.add_argument('--reference-review',type=Path)
    cli.add_argument('--reuse',type=Path,help='Previous verified output on this volume')
    a=cli.parse_args();build(a.rom,a.out,a.publish,a.reference_review,a.reuse)
