"""Verify every original 2D download, all PNG metadata, and original-cartridge reference pictures."""
import argparse
from collections import Counter
from functools import lru_cache
import gzip
import hashlib
import io
import json
from pathlib import Path
import struct
from urllib.parse import unquote, urlsplit

from PIL import Image
from original_ds_resources import open_retail, leaves
from build_original_2d import FORMAT, SITE, token


class Catalog:
    def __init__(self, exported):
        self.exported = Path(exported)
        self.audit = json.loads((self.exported/'audit.json').read_text(encoding='utf8'))
        self.rows = []
        for shard in self.audit['summary']['shards']:
            filename = unquote(urlsplit(shard['url']).path).split('/')[-1]
            zipped = (self.exported/'shards'/filename).read_bytes()
            assert hashlib.sha256(zipped).hexdigest() in filename
            data = json.loads(gzip.decompress(zipped))['records']
            assert len(data) == shard['count']
            self.rows.extend(data)
        self.by_id = {r['id']:r for r in self.rows}
        assert len(self.by_id)==len(self.rows)

    @lru_cache(maxsize=8)
    def pack(self, name):
        data=(self.exported/'packs'/name).read_bytes()
        assert hashlib.sha256(data).hexdigest()+'.pack'==name
        return data

    def content(self, ref):
        name=unquote(urlsplit(ref['url']).path).split('/')[-1]
        offset,size=ref['offset'],ref['length'];data=self.pack(name)
        assert offset>=0 and size>0 and offset+size<=len(data)
        return data[offset:offset+size]

    def image(self,ref):
        with Image.open(io.BytesIO(self.content(ref))) as im:
            return im.convert('RGBA')


def normal(im):
    from PIL import ImageChops
    data=im.convert('RGBA')
    data.paste(0,(0,0,data.width,data.height),data.getchannel('A').point(lambda x:255 if x==0 else 0))
    return data.size,hashlib.sha256(data.tobytes()).digest()


def verify(rom, directory):
    cat=Catalog(directory)
    raw_count=0;formats=Counter();named=0;file_count=0
    with open_retail(rom) as (game, files):
        for path,(a,b) in files.items():
            found=False;named+=1
            for leaf in leaves(game[a:b]):
                if leaf.data[:4] not in FORMAT:continue
                row=cat.by_id[token(path,leaf.path)]
                assert row['sha256']==hashlib.sha256(leaf.data).hexdigest()
                assert cat.content(row['original'])==leaf.data, row['id']
                raw_count+=1;formats[FORMAT[leaf.data[:4]]]+=1;found=True
            file_count+=found
        banner=struct.unpack_from('<I',game,0x68)[0]
        assert cat.content(cat.by_id['header/banner#0']['original'])==game[banner+32:banner+544]
        assert cat.content(cat.by_id['header/banner#1']['original'])==game[banner+544:banner+576]
    assert raw_count==cat.audit['summary']['native_parts']
    assert dict(formats)==cat.audit['summary']['formats']
    checked=set();preview_count=0;alternates=0
    for row in cat.rows:
        for bid in row.get('bindings',[]):assert bid in cat.by_id,bid
        for option in [row,*row.get('palette_variants',[])]:
            ref=option.get('preview')
            if not ref:continue
            if option is row:preview_count+=1
            else:alternates+=1
            key=ref['url'],ref['offset'],ref['length'],row['width'],row['height']
            if key in checked:continue
            checked.add(key)
            with Image.open(io.BytesIO(cat.content(ref))) as im:
                assert im.size==(row['width'],row['height']), row['id']
                for frame in range(getattr(im,'n_frames',1)):
                    im.seek(frame);im.load()
        if 'timeline'in row:
            d=json.loads(cat.content(row['timeline']));assert len(d['sequences'])==row['sequences']
    result=dict(named_files=named,matched_native_members=raw_count,matched_banner_members=2,
                native_graphics_containers=file_count,records=len(cat.rows),verified_preview_rows=preview_count,
                verified_palette_variants=alternates,unique_preview_extents_and_sizes=len(checked))
    return cat,result


def golden_matches(cat, review):
    import zipfile
    rows={(r['source_container'],tuple(r['bindings']),r['cell']):r for r in cat.rows if r.get('kind') in ('sprite','background') and 'cell' in r and 'bindings'in r}
    result={}
    for filename in ['Menu-and-catalog-stored-artwork.zip','Purchase-storage-and-ordering-menus.zip','Requests-meals-and-shop-profiles.zip','Spell-music-recipes-status-and-catch-menus.zip','Design-music-and-staff-artwork.zip']:
        with zipfile.ZipFile(review / filename)as z:
            member=next(p for p in z.namelist()if p in ('comparisons.json','states.json'))
            banks=json.loads(z.read(member));same=0;absent=0
            for path,bank in banks.items():
                for rr in bank['states']:
                    if len(rr)<8 or not all(isinstance(k,int)for k in rr[:4]):continue
                    g,p,l,c=rr[:4];binding=tuple(token(path,(i,))for i in (g,p,l))
                    r=rows.get((path,binding,c))
                    if r is None:absent+=1;continue
                    im=cat.image(r['preview'])
                    assert list(im.size)==rr[5] and hashlib.sha256(im.tobytes()).hexdigest()==rr[6],(filename,path,rr[:4])
                    same+=1
            result[filename]=dict(matched=same,uncompared=absent)
    return result


def old_gallery(cat):
    records=json.loads((SITE/'public/data/manifest.json').read_text(encoding='utf8'))
    views={}
    for r in cat.rows:
        if r['kind'] not in ('background','sprite','icon')or 'bindings'not in r:continue
        views.setdefault(r['bindings'][0],[]).append(r)
    result={}
    for old in records:
        kind=old['category']
        if kind not in ('classroom_card','language_tile','title_castle','item_icon'):continue
        p=old['source_container'];i=old['ncgr_inner_index'];loc=(i,)
        if kind=='language_tile'and 'mgcall'not in p:p=p.replace('.ofs','.lzs')
        original=SITE/'public/images'/old['png_path'].split('?',1)[0].split('/images/',1)[-1]
        if kind=='title_castle':
            loc=(('day','dawn','dusk','night','stylised').index(original.stem),3)
        tally=result.setdefault(kind,Counter());tally['checked']+=1
        if not original.exists():tally['old_file_missing']+=1;continue
        matches=views.get(token(p,loc),[])
        if not matches:tally['no_source_match']+=1;continue
        with Image.open(original)as im:src=normal(im)
        if any(normal(cat.image(v['preview']))==src for v in matches):tally['exact_original']+=1
        else:tally['different_from_original']+=1
    return result


def verify_remote(audit):
    from concurrent.futures import ThreadPoolExecutor
    from urllib.request import Request, urlopen
    origin = 'https://darkenedforest.github.io'

    def media(pack):
        req = Request(pack['url'], headers={'Origin': origin})
        with urlopen(req, timeout=60) as resp:
            data = resp.read()
        if len(data) != pack['bytes'] or hashlib.sha256(data).hexdigest() != pack['sha256']:
            raise ValueError('Public pack does not match the generated source')
        start = min(1729, len(data)//2)
        end = min(start+63,len(data)-1)
        req = Request(pack['url'], headers={'Origin': origin, 'Range': f'bytes={start}-{end}'})
        with urlopen(req, timeout=30) as resp:
            if (resp.status != 206 or resp.read() != data[start:end+1] or
                    resp.headers.get('Access-Control-Allow-Origin') not in (origin,'*')):
                raise ValueError('Public cross-origin range read failed')
        return [pack['sha256'],len(data)]

    def shard(page):
        req = Request(page['url'], headers={'Origin': origin, 'Accept-Encoding':'gzip'})
        with urlopen(req, timeout=60) as resp:
            data = resp.read()
        actual = json.loads(gzip.decompress(data) if data.startswith(b'\x1f\x8b') else data)
        if len(actual['records']) != page['count']:
            raise ValueError('Public index count differs from its descriptor')
        return page['count']

    with ThreadPoolExecutor(4) as ex:
        packs=list(ex.map(media,audit['packs']))
        pages=list(ex.map(shard,audit['summary']['shards']))
    return dict(verified_public_packs=packs,verified_public_shards=len(pages),
                rows=sum(pages),total_bytes=sum(size for _,size in packs),
                cors_range='206 with original bytes on all packs')


def magazine_matches(cat, review):
    import zipfile
    counts=Counter()
    def check(bank, indices, cell, expected, group):
        ids=[token(bank,(n,)) for n in indices]
        typed={cat.by_id[i]['format']:i for i in ids}
        key='view:'+':'.join([typed['NCGR'],typed['NCLR'],typed.get('NCER') or typed['NSCR']])+f':{cell}'
        if key not in cat.by_id:
            counts[group+' empty or absent']+=1
            return
        image=cat.image(cat.by_id[key]['preview'])
        if hashlib.sha256(image.tobytes()).hexdigest()!=expected:raise ValueError((bank,indices,cell))
        counts[group+' exact']+=1
    with zipfile.ZipFile(review/'Regular-magazine-retail-bindings.zip') as z:
        for n,bank in json.loads(z.read('native-frames.json')).items():
            for row in bank['rows']:
                check(f'magazine/MG{int(n):02}.ofs',row['graphics_palette_layout'],0,row['comparison']['Japanese']['rgba'],'regular')
    with zipfile.ZipFile(review/'Special-magazine-retail-layer-verification.zip') as z:
        for n,bank in json.loads(z.read('layer-comparisons.json')).items():
            if n.isdigit():
                for row in bank['states']:
                    if row['kind'] in ('map','sprite'):
                        check(f'magazine/MG{int(n):02}.ofs',row['members'],row['cell'],row['japanese']['rgba'],'special')
    return dict(checks=counts,mismatches=[])


def install_verified(cat, result, magazine, cloud):
    audit=cat.audit
    root=dict(audit['summary'])
    art={r['bindings'][0] for r in cat.rows if r.get('kind')=='animation' and r.get('status')=='preview'}
    root.update(preview_count=result['verified_preview_rows'], animation_banks_previewed=len(art),
                header_components=2,source_bytes_all_verified=True,
                coverage_href='/tongari-boushi-to-oshare-na-mahou-tsukai-archive/data/original-2d-coverage.json')
    gray=sorted(r['id'] for r in cat.rows if r.get('status_note','').startswith('Original palette indices'))
    colors={r['bindings'][0]for r in cat.rows if r['kind']in ('background','sprite','icon') and 'bindings' in r}
    banks={r['id']for r in cat.rows if r['format'] in ('NCGR','NCBR') and 'sha256' in r}
    blanks=sorted(banks-colors-set(gray))
    coverage=dict(color_composed_graphics=len(banks & colors),blank_native_graphics=blanks,native_files=audit['files'],notes=audit['notes'],verified=result,
                  magazine=magazine,cloud=cloud,unresolved_index_previews=gray)
    for name,data in [('original-2d-coverage.json',coverage),('original-2d.json',root)]:
        path=SITE/'public/data'/name
        tmp=path.with_suffix('.partial')
        tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        tmp.replace(path)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rom',type=Path);parser.add_argument('exported',type=Path)
    parser.add_argument('--reference-review',type=Path)
    parser.add_argument('--check-public',action='store_true')
    parser.add_argument('--install',action='store_true',help='Install verified public manifests after cloud round trip')
    args=parser.parse_args();catalog,result=verify(args.rom,args.exported)
    result['earlier_gallery']=old_gallery(catalog)
    if args.reference_review:result['checked_retail_pictures']=golden_matches(catalog,args.reference_review)
    (args.exported/'verified.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    magazine=magazine_matches(catalog,args.reference_review) if args.reference_review else {}
    if args.check_public or args.install:
        cloud=verify_remote(catalog.audit)
        if args.install:install_verified(catalog,result,magazine,cloud)
    print(json.dumps(result,indent=2))
