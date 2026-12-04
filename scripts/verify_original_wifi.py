"""Independent byte and OAM-pixel checks for the cartridge's wireless-setup resources."""
import argparse
import hashlib
import io
from pathlib import Path
import json
import struct

from PIL import Image
import numpy as np
from original_ds_resources import open_retail
from verify_original_2d import Catalog, verify_remote
from build_original_wifi import ART,CONTAINER,content


def independent_cell(layout,cell,graphic,palette,upper):
    count,_,offset=struct.unpack_from('<HHI',layout,cell*8)
    # Nitro OBJ attr0 selects shape and attr1 selects size. This path indexes
    # source nibbles directly from hardware character addresses.
    sizes=(((8,8),(16,16),(32,32),(64,64)),((16,8),(32,8),(32,16),(64,32)),((8,16),(8,32),(16,32),(32,64)))
    objects=[]
    for j in range(count):
        a,b,c=struct.unpack_from('<3H',layout,offset+j*6)
        w,h=sizes[a>>14][b>>14]
        x=b&511;y=a&255
        objects.append((x if x<256 else x-512,y if y<128 else y-256,w,h,c&1023, c>>12,b))
    left=min(o[0]for o in objects);top=min(o[1]for o in objects)
    right=max(o[0]+o[2]for o in objects);bottom=max(o[1]+o[3]for o in objects)
    out=np.zeros((bottom-top,right-left,4),dtype=np.uint8)
    colours=[]
    for word, in struct.iter_unpack('<H',palette):
        channels=[(word>>s)&31 for s in (0,5,10)]
        colours.append(tuple(x*255//31 for x in channels)+(255,))
    for x,y,w,h,tile,bank,attr in reversed(objects):
        for yy in range(h):
            ty=h-1-yy if attr&0x2000 else yy
            for xx in range(w):
                tx=w-1-xx if attr&0x1000 else xx
                start=tile*(32 if upper else 128)
                off=start+((ty//8)*(w//8)+tx//8)*32 + ty%8*4 + tx%8//2
                nibble=(graphic[off]>>(4*(tx&1)))&15
                if nibble:out[y+yy-top,x+xx-left]=colours[bank*16+nibble]
    return out


def verify(rom,out,check_cloud=False):
    cat=Catalog(out)
    with open_retail(rom)as (raw,files):
        fs=content(raw[slice(*files[CONTAINER])])
    ids={r['id']:r for r in cat.rows};sources=0;cells=0;maps=0;partial=0;checked=set()
    for path,(i,stored,data)in fs.items():
        ext=Path(path[:-2] if path.endswith('.l')else path).suffix.lstrip('.')
        if ext not in ART:continue
        r=ids[f'{CONTAINER}#{i}'];assert r['inner_file']==path and cat.content(r['original'])==stored
        if 'decoded'in r:assert cat.content(r['decoded'])==data
        assert hashlib.sha256(data).hexdigest()==r['decoded_sha256'];sources+=1
    for r in cat.rows:
        for k in r.get('bindings',[]):assert k in ids
        for o in [r,*r.get('palette_variants',[])]:
            if 'preview' not in o:continue
            ref=o['preview'];key=ref['url'],ref['offset'],ref['length'],r['width'],r['height']
            if key in checked:continue
            checked.add(key);im=cat.image(ref);assert im.size==(r['width'],r['height'])
        if r['kind']=='sprite' and 'cell' in r:
            g,p,l=[fs[ids[x]['inner_file']][2]for x in r['bindings']]
            expected=independent_cell(l,r['cell'],g,p,Path(r['inner_file']).stem[1]=='t')
            assert np.array_equal(expected,np.asarray(cat.image(r['preview']))),(r['inner_file'],r['cell'])
            cells+=1
        if r['kind']=='background':
            # Validate the corners, center, and a deterministic grid covering
            # every tile's first and final pixel and every flip/bank value.
            g,p,l=[fs[ids[x]['inner_file']][2]for x in r['bindings']]
            im=np.asarray(cat.image(r['preview']));h,w=im.shape[:2];assert w==256 and h==len(l)//8
            for tile,(word,) in enumerate(struct.iter_unpack('<H',l)):
                char=word&1023;left=(tile%32)*8;top=(tile//32)*8
                for ox,oy in ((0,0),(7,7),(1,5)):
                    x=7-ox if word&1024 else ox;y=7-oy if word&2048 else oy
                    if char*32>=len(g):rgba=[0]*4
                    else:
                        ci=(g[char*32+y*4+x//2]>>(4*(x&1)))&15
                        color=struct.unpack_from('<H',p,2*((word>>12)*16+ci))[0]
                        rgba=[((color>>s)&31)*255//31 for s in (0,5,10)]+[255] if ci else [0]*4
                    assert np.array_equal(im[top+oy,left+ox],rgba),(r['inner_file'],tile)
            maps+=1;partial+=bool(r['missing_tile_cells'])
    assert sources==384
    result=dict(stored_source_files=sources,native_sprite_cells_pixel_exact=cells,
                native_map_layers_checked=maps,layers_with_additional_vram_references=partial,
                distinct_preview_extents_and_sizes=len(checked))
    if check_cloud:result['public']=verify_remote(cat.audit)
    return result


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument('rom',type=Path);cli.add_argument('out',type=Path);cli.add_argument('--cloud',action='store_true')
    args=cli.parse_args();r=verify(args.rom,args.out,args.cloud)
    (args.out/'verified.json').write_text(json.dumps(r,indent=2),encoding='utf8')
    print(r)
