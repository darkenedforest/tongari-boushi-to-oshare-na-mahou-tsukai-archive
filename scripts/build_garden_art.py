"""Build a planted Garden atlas from original Nitro model and texture resources."""
from pathlib import Path
import argparse,hashlib,json,mmap,sys,struct
from math import ceil
from PIL import Image
def generate(rom, toolkit, binding, output):
    sys.path.insert(0,str(toolkit))
    from src.archive import lzs,reso
    from src.translator.nsbmd_to_gltf import parse_bmd0,model_to_gltf,parse_nitro_dict
    from src.translator.btx0_decode import parse_btx0,decode_texture
    from src.translator._3d_render import render
    from copy import copy
    from ndspy import fnt
    with rom.open('rb') as fh,mmap.mmap(fh.fileno(),0,access=mmap.ACCESS_READ) as game:
        if hashlib.sha256(game).hexdigest()!='f23309b01a333c97fd6da0af64ddc1190f9c61e0d6b4ac2ec5460d59103c9386':
            raise ValueError('Expected the original Japanese DS revision 1')
        off,size,fat,_=struct.unpack_from('<4I',game,0x40)
        names=fnt.load(game[off:off+size])
        def unpack(data):return lzs.decompress(data) if lzs.is_lzs(data) else data
        def get(path):
            lo,hi=struct.unpack_from('<II',game,fat+8*names.idOf(path))
            return unpack(game[lo:hi])
        def bank(path):
            raw=get(path)
            return [unpack(raw[e.data_offset:e.data_offset+e.length]) for e in reso.parse(raw)]
        modelbank='model/map/obj/model/omdgrp0.ofs';texturebank='model/map/obj/tex/tex0/otxgrp0.ofs'
        mds=bank(modelbank);txs=bank(texturebank)
        sources={}
        def register(geom,tex,modelpath,texpath,row):
            models,_=parse_bmd0(geom);palette=parse_btx0(tex);sec=palette.tex0_offset
            keys=[v.name for v in parse_nitro_dict(tex,sec+struct.unpack_from('<I',tex,sec+0x34)[0])]
            for idx,model in enumerate(models):
                if model.name in sources:raise ValueError(f'Duplicate native model {model.name}')
                sources[model.name]=(model,idx,palette,keys,modelpath,texpath,row)
        for row in range(1,13):register(mds[row],txs[row],modelbank,texturebank,row)
        pm='model/item/fielditem.lzs';pt='model/item/Tfielditem.lzs'
        register(get(pm),get(pt),pm,pt,None)
        evidence=json.loads(binding.read_text(encoding='utf8'))
        model_names=sorted({name for item in evidence.values() for name,idx in item.values()})
        cells=[];refs={};source_evidence={}
        for name in model_names:
            model,index,palette,keys,mp,tp,member=sources[name]
            images={}
            for mat in model.materials:
                if not mat.texture_name:continue
                if mat.texture_name in images:continue
                found=[copy(t) for t in palette.textures if t.name==mat.texture_name]
                if len(found)!=1:raise ValueError(f'Missing exact texture {name}/{mat.texture_name}')
                t=found[0]
                if t.format!=7:
                    matches=[i for i,k in enumerate(keys) if k==mat.palette_name]
                    if len(matches)==1:t.palette_index=matches[0]
                    elif len(keys)==1:t.palette_index=0
                    elif t.palette_index is None:raise ValueError(f'Missing palette {name}/{mat.palette_name}')
                im=decode_texture(palette,t).convert('RGBA')
                images[t.name]=(im,{'width':t.width,'height':t.height,'format':t.format,
                                      'color0_transparent':t.color0_transparent})
            gltf,_=model_to_gltf(model,images,None,include_skin=False)
            # Field model 324 moves its picked fruit entirely below the ground.
            # In the native frame those submeshes are hidden by terrain. Drop
            # wholly subterranean and collapsed primitives before framing the
            # small reference picture, preserving all visible foliage.
            for mesh in gltf['meshes']:
                above=[]
                for prim in mesh['primitives']:
                    bounds=gltf['accessors'][prim['attributes']['POSITION']]
                    if bounds['max'][1] < 0 or bounds['min'] == bounds['max']:
                        continue
                    above.append(prim)
                mesh['primitives']=above
            picture=render(gltf,size=128,yaw_deg=0,pitch_deg=18)
            rect=picture.getchannel('A').getbbox()
            if not rect:raise ValueError(f'Empty planted view {name}')
            picture=picture.crop(rect)
            picture.thumbnail((46,46),Image.Resampling.LANCZOS)
            tile=Image.new('RGBA',(48,48))
            tile.paste(picture,((48-picture.width)//2,(48-picture.height)//2))
            refs[name]=len(cells);cells.append(tile)
            source_evidence[name]=dict(model=mp,texture=tp,entry=member,submodel=index,materials=list(images))
        cols=8;atlas=Image.new('RGBA',(cols*48,ceil(len(cells)/cols)*48))
        for i,img in enumerate(cells):atlas.paste(img,((i%cols)*48,(i//cols)*48))
        out=output/'images/save-editor/garden.webp';out.parent.mkdir(parents=True,exist_ok=True)
        atlas.save(out,'WEBP',lossless=True,method=6)
        original=atlas.convert('RGBa').tobytes()
        with Image.open(out)as check:assert check.convert('RGBA').convert('RGBa').tobytes()==original
        mapping={}
        for item,states in evidence.items():
            by_state={}
            for attr,(name,ordinal)in states.items():
                if ordinal != sources[name][1]: raise ValueError(f'Native submodel mismatch for {item}')
                by_state[attr]=refs[name]
            mapping[item]=by_state
        outdata={'width':atlas.width,'height':atlas.height,'cell':48,'columns':cols,
                 'revision':hashlib.sha256(out.read_bytes()).hexdigest()[:16],
                 'bindings':mapping}
        (output/'data').mkdir(parents=True,exist_ok=True)
        (output/'data/save_garden_art.json').write_text(json.dumps(outdata,separators=(',',':'))+'\n',encoding='utf8')
        return source_evidence
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    site=Path(__file__).resolve().parents[1]
    parser.add_argument('rom',type=Path)
    parser.add_argument('--toolkit',type=Path,default=site.parent/'Tongari boushi translation app claude')
    parser.add_argument('--bindings',type=Path,default=site/'src/data/outdoor_art_bindings.json')
    parser.add_argument('--output',type=Path,default=site/'public');parser.add_argument('--evidence',type=Path)
    args=parser.parse_args()
    sources=generate(args.rom,args.toolkit,args.bindings,args.output)
    if args.evidence:args.evidence.write_text(json.dumps(sources,indent=2)+'\n',encoding='utf8')
    print(f'Rendered {len(sources)} distinct original field models')
