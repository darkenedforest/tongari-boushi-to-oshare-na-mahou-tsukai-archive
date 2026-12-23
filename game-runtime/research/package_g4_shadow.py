"""Package the original G4 common shadow drawable, including texture alpha.

Its exact player binding/runtime transform is untraced. This preview uses its
original 1x1 horizontal geometry and material black constant without new art.
"""
from pathlib import Path
import argparse, hashlib, json, struct, subprocess, sys
from PIL import Image


def main():
    parser=argparse.ArgumentParser();parser.add_argument('online',type=Path);args=parser.parse_args()
    online=args.online.resolve();root=Path(__file__).resolve().parents[1]
    sys.path[:0]=[str(online/'Engineering/Research'),str(online/'Engineering/Convert')]
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
    archive=G4/'model/common/common_model.tarc';raw,entries=tbaf_members(archive)
    source=member(raw,entries['shadow.bcres']);source=decompress_lz11(source) if source[0]==0x11 else source
    digest=lambda b:hashlib.sha256(b).hexdigest()
    work=root/'tests/recordings/g4-shadow-source/model';work.mkdir(parents=True,exist_ok=True)
    src=work/'native.bcres';src.write_bytes(source);report=work/'native.json'
    subprocess.run([str(online/'Checks/InspectCgfx.exe'),str(src),str(report)],check=True,stdout=subprocess.DEVNULL)
    r=json.loads(report.read_text(encoding='utf-8-sig'));assert r['source_sha256']==digest(source)
    m=r['models'][0];t=r['textures'][0];mesh=m['meshes'][0];mat=m['materials'][mesh['MaterialId']]
    assert m['Name']==t['Name']=='shadow' and (t['Width'],t['Height'])==(64,64)
    assert len(mesh['decoded_interleaved_vertices'])==4 and mat['FragmentOperation']['BlendMode']['symbol']=='Blend'
    color=mat['MaterialColor']['Constant0F'];assert tuple(color[k] for k in 'RGBA')==(0,0,0,1)
    out=root/'assets/characters/shadow';out.mkdir(parents=True,exist_ok=True)
    def write(path,data):
        path.write_bytes(data);return dict(path=path.relative_to(root).as_posix(),sha256=digest(data),bytes=len(data))
    tex=Image.frombytes('RGBA',(t['Width'],t['Height']),Path(t['decoded_path']).read_bytes(),'raw','BGRA')
    assert tex.getextrema()==((255,255),(255,255),(255,255),(0,255))
    pixels={**write(out/'shadow.rgba',tex.tobytes()),'width':64,'height':64}
    geometry=bytearray()
    for v in mesh['decoded_interleaved_vertices']:
        p=v['Position'];uv=v['TexCoord0'];geometry+=struct.pack('<9f',*(p[k] for k in 'XYZ'),uv['X'],uv['Y'],*(color[k] for k in 'RGBA'))
    offset=len(geometry);ids=mesh['submeshes'][0]['faces'][0]['indices'];assert ids==[1,2,0,1,3,2]
    geometry+=struct.pack('<6I',*ids)
    asset=dict(schema=2,id='character.shadow.g4_common',source_game='g4',source={'archive':archive.relative_to(online).as_posix(),'archive_sha256':digest(raw),'member':'shadow.bcres','member_sha256':digest(source)},geometry=write(out/'shadow.bin',bytes(geometry)),textures={'shadow':pixels},draws=[dict(mesh='shadow',material=mat['Name'],texture='shadow',vertex_stride=9,vertex_offset=0,vertex_count=4,index_offset=offset,index_count=6,wrap_u=0,wrap_v=0,alpha_test_raw=mat['FragmentShader']['AlphaTestRawCommands'],blend=True,cull='BackFace',coplanar_decal=True,contact_shadow=True)],source_limit='Exact model and texture; native per-character binding and pose scale await runtime trace.')
    (out/'shadow.json').write_text(json.dumps(asset,indent=2)+'\n',encoding='utf8')
    print('G4 source shadow: four vertices, two native triangles, 64x64 original alpha texture')

if __name__=='__main__':main()
