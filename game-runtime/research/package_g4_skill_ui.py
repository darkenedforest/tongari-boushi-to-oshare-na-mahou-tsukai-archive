"""Inspect the source-native G4 singing and runway UI, without game or music data.

Run with the sibling online game's local checkout. Output is deliberately under
ignored test recordings; no extracted native binary, sprite, or chart is tracked.
This reconstructs authored static panes only, not minigame mechanics or scoring.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse, hashlib, json, math, shutil, struct, subprocess, sys
from PIL import Image, ImageOps

SOURCES = {
    'menu_minigame_runway.tarc': ('minigame_runway.arc', 'f283fb0da4c65a3e9ea875e6b5f8d3e4d60b92f0d45414d7d0fbca954578567a', 71, 26),
    'menu_singminigame.tarc': ('singminigame.arc', 'dc14c4037e2feec4c365857094eefedf4a24f612b2794ac40fba8fb827c9971d', 38, 3),
}

def digest(data):
    return hashlib.sha256(data).hexdigest()

def parse_anim(b):
    assert b[:6] == b'CLAN\xff\xfe'
    p=struct.unpack_from('<H', b, 6)[0]
    size,n=struct.unpack_from('<IH',b,12)
    assert size==len(b) and p>=20
    sections=[]
    for _ in range(n):
        typ=b[p:p+4].decode()
        length=struct.unpack_from('<I',b,p+4)[0]
        assert length>=8 and p+length<=len(b)
        q=b[p+8:p+length]
        record={'kind':typ,'size':length,'sha256':digest(q)}
        if typ=='pai1':
            assert len(q)>=6
            record.update(pai1_first_u16=struct.unpack_from('<H',q)[0],
                          pai1_next_bytes=list(q[2:6]))
        sections.append(record)
        p+=length
    assert p==len(b) and sum(x['kind']=='pai1' for x in sections)==1
    return {'sha256':digest(b),'sections':sections}


def parse_layout(b):
    assert b[:4] == b'CLYT'
    n = struct.unpack_from('<H', b, 16)[0]
    p = struct.unpack_from('<H', b, 6)[0]
    parents, panes, textures, materials = [], [], [], []
    last, size = None, None
    for _ in range(n):
        typ = b[p:p+4].decode()
        length = struct.unpack_from('<I', b, p+4)[0]
        assert length >= 8 and p + length <= len(b)
        q = b[p+8:p+length]
        if typ == 'lyt1':
            size = struct.unpack_from('<2f', q, 4)
        elif typ == 'txl1':
            count = struct.unpack_from('<H', q)[0]
            textures = [q[4+struct.unpack_from('<I',q,4+i*4)[0]:].split(b'\0')[0].decode()
                        for i in range(count)]
        elif typ == 'mat1':
            count = struct.unpack_from('<H', q)[0]
            offsets = [struct.unpack_from('<I', q, 4+i*4)[0]-8 for i in range(count)]
            for i, offset in enumerate(offsets):
                m = q[offset:offsets[i+1] if i+1<count else len(q)]
                flags = struct.unpack_from('<I',m,48)[0]
                ref = struct.unpack_from('<H',m,52)[0] if len(m)>=54 and flags&3 else None
                materials.append({'id':i,'name':m[:20].split(b'\0')[0].decode(),
                    'flags':flags,'texture':textures[ref] if ref is not None else None,
                    'source_sha256':digest(m)})
        elif typ in ('pan1','pic1','txt1','wnd1','bnd1'):
            name = q[4:20].split(b'\0')[0].decode()
            v = struct.unpack_from('<10f', q, 28)
            assert all(math.isfinite(x) for x in v)
            row = {'kind':typ,'name':name,'parent':parents[-1] if parents else None,
                'flags':q[0],'origin':q[1],'alpha':q[2], 'translate':v[:3],
                'rotate':v[3:6],'scale':v[6:8],'size':v[8:10]}
            if typ=='pic1':
                material=struct.unpack_from('<H',q,84)[0]
                assert materials[material]['texture'] is not None
                row.update(material=material,texture=materials[material]['texture'],
                           uv=struct.unpack_from('<8f',q,88),vertex_rgba=list(q[68:84]))
            panes.append(row)
            last=len(panes)-1
        elif typ=='pas1':
            assert last is not None
            parents.append(last)
        elif typ=='pae1':
            assert parents
            parents.pop()
        p+=length
    assert p==len(b) and not parents and size
    return {'sha256':digest(b),'size':size,'panes':panes,'textures':textures,'materials':materials}

def compose_singing(layout, folder, output):
    """Composite only the six authored static picture panes at native coordinates."""
    assert tuple(layout['size'])==(320.,240.)
    canvas=Image.new('RGBA',(320,240),(0,0,0,0))
    positions=[]
    for pane in layout['panes']:
        x,y=pane['translate'][:2]
        if pane['parent'] is not None:
            px,py=positions[pane['parent']];x+=px;y+=py
        positions.append((x,y))
        if pane['kind']!='pic1':continue
        assert pane['origin']==4 and pane['rotate']==(0.,0.,0.) and pane['scale']==(1.,1.)
        assert pane['uv']==(0.,0.,1.,0.,0.,1.,1.,1.) and pane['alpha']==255
        assert pane['vertex_rgba']==[255]*16 and pane['flags']&1
        tex=Image.open(folder/(Path(pane['texture']).stem+'.png')).convert('RGBA')
        w,h=map(int,pane['size']);assert tex.size==(w,h)
        canvas.alpha_composite(tex,(round(160+x-w/2),round(120-y-h/2)))
    assert canvas.getchannel('A').getextrema()==(255,255)
    canvas.save(output)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('online',type=Path)
    args=parser.parse_args()
    online=args.online.resolve(); root=Path(__file__).resolve().parents[1]
    output=root/'tests/recordings/g4-skill-ui';output.mkdir(parents=True,exist_ok=True)
    sys.path.insert(0,str(online/'Engineering/Research'))
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
    from formats import darc
    manifest={}
    with TemporaryDirectory(prefix='tbo-g4-skill-ui-') as temporary:
        work=Path(temporary);dll=work/'CGFXModel.dll';shutil.copy2(online/'Checks/CGFXModel.dll',dll)
        compiler=Path(r'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe')
        decoder=work/'DecodeTchnk.exe'
        subprocess.run([str(compiler),'/nologo','/target:exe',f'/reference:{dll}',f'/out:{decoder}',str(root/'research/decode_g4_tchnk.cs')],check=True)
        for archive,(darc_name,expected,texture_count,layout_count) in SOURCES.items():
            raw,entries=tbaf_members(G4/'ui'/archive);assert digest(raw)==expected
            payload=member(raw,entries[darc_name]);payload=decompress_lz11(payload) if payload[0]==0x11 else payload
            records=darc.parse(payload)['entries'];folder=output/Path(darc_name).stem;folder.mkdir(exist_ok=True)
            layout_records={};sprite_records={};animations={};jobs=[]
            for entry in records:
                if entry['is_dir']:continue
                name=Path(entry['name']).name;ext=Path(name).suffix.lower()
                if ext not in ('.bclim','.bclyt','.bclan'):continue
                b=bytes.fromhex(entry['original_payload_hex']);assert len(b)==entry['size']
                if ext=='.bclan':
                    assert name not in animations;animations[name]=parse_anim(b)
                elif ext=='.bclyt':
                    assert name not in layout_records;layout_records[name]=parse_layout(b)
                else:
                    assert b[-40:-36]==b'CLIM' and b[-20:-16]==b'imag'
                    w,h,fmt,n=struct.unpack_from('<HHII',b,len(b)-12)
                    assert fmt==11 and n==len(b)-40==w*h and w%8==0 and h%8==0
                    temp=work/(Path(darc_name).stem+'_'+Path(name).stem+'.tchnk')
                    temp.write_bytes(struct.pack('<4I',3,w,h,n+16)+b[:n]);jobs.append((temp,name,w,h,digest(b)))
            assert len(jobs)==texture_count and len(layout_records)==layout_count
            for i in range(0,len(jobs),16):
                subprocess.run([str(decoder),*[str(row[0]) for row in jobs[i:i+16]]],check=True,stdout=subprocess.DEVNULL)
            for temp,name,w,h,source_sha in jobs:
                assert name not in sprite_records
                rgba=ImageOps.flip(Image.frombytes('RGBA',(w,h),Path(str(temp)+'.bgra').read_bytes(),'raw','BGRA'))
                rgba.save(folder/(Path(name).stem+'.png'))
                sprite_records[name]={'source_sha256':source_sha,'width':w,'height':h,'rgba_sha256':digest(rgba.tobytes())}
            for layout in layout_records.values():
                for pane in layout['panes']:
                    if pane['kind']=='pic1':assert pane['texture'] in sprite_records
            manifest[darc_name]={'archive_sha256':expected,'darc_sha256':digest(payload),'entries':len(records),
                'layouts':layout_records,'textures':sprite_records,'animations':animations}
            print(darc_name,len(layout_records),len(sprite_records),len(animations),sum(len(x['panes']) for x in layout_records.values()))
    (output/'source-layouts.json').write_text(json.dumps(manifest,indent=2),encoding='utf8')
    compose_singing(manifest['singminigame.arc']['layouts']['singminigame_bg.bclyt'],output/'singminigame',output/'singing-source-static-pane.png')
    print('Source UI inspector complete; no chart or game audio included.')

if __name__=='__main__':main()
