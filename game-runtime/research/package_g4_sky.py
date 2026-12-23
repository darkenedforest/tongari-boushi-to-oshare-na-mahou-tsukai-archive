"""Package original G4 sky dome and one source daytime palette.

The geometry and gradient mask are native. FieldEnvironment supplies 78 rows
of 16 floats. Row 1 is a bright blue/teal/near-white profile with star weight
zero. The mapping of its first three triplets to gradient stops is an adapted
preview, not yet a traced native time/weather binding or complete TEV emulation.
"""
from pathlib import Path
import argparse,hashlib,json,struct,subprocess,sys
from PIL import Image


def main():
    parser=argparse.ArgumentParser();parser.add_argument('online',type=Path);args=parser.parse_args()
    online=args.online.resolve();root=Path(__file__).resolve().parents[1]
    sys.path[:0]=[str(online/'Engineering/Research'),str(online/'Engineering/Convert')]
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
    digest=lambda b:hashlib.sha256(b).hexdigest()
    def read(path,name):
        raw,rows=tbaf_members(G4/path);b=member(raw,rows[name]);b=decompress_lz11(b) if b[0]==0x11 else b
        return b,dict(archive=(G4/path).relative_to(online).as_posix(),archive_sha256=digest(raw),member=name,member_sha256=digest(b))
    source,model_src=read('model/common/common_model.tarc','sky_base.bcres')
    env,env_src=read('common.tarc','FieldEnvironment.bin');count,size,_,_,offset,end,total=struct.unpack_from('<7I',env)
    assert (count,size,offset,end,total)==(78,64,88,4992,5080) and len(env)==total
    colors=struct.unpack_from('<16f',env,offset+size);assert all(0<=x<=1 for x in colors) and colors[-1]==0
    top,mid,low=colors[:3],colors[3:6],colors[6:9]
    work=root/'tests/recordings/g4-sky-source/sky_base';work.mkdir(parents=True,exist_ok=True);src=work/'native.bcres';src.write_bytes(source);report=work/'native.json'
    subprocess.run([str(online/'Checks/InspectCgfx.exe'),str(src),str(report)],check=True,stdout=subprocess.DEVNULL)
    r=json.loads(report.read_text(encoding='utf-8-sig'));assert r['source_sha256']==digest(source)
    m=r['models'][0];mesh=m['meshes'][0];assert m['Name']=='sky_base' and len(mesh['decoded_interleaved_vertices'])==64
    t=next(x for x in r['textures'] if x['Name']=='sky_base_00');mask=Image.frombytes('RGBA',(t['Width'],t['Height']),Path(t['decoded_path']).read_bytes(),'raw','BGRA');assert mask.size==(16,128)
    # Native gradient coordinate is 0.01 at/below the horizon, 1 at zenith.
    # Use the exact source mask and a fixed bright environment row; not a painted backdrop.
    tex=Image.new('RGBA',mask.size)
    for y in range(mask.height):
        for x in range(mask.width):
            k=mask.getpixel((x,y))[0]/255; a,b,f=(low,mid,k*2) if k<.5 else (mid,top,(k-.5)*2)
            tex.putpixel((x,y),tuple(round((a[i]*(1-f)+b[i]*f)*255) for i in range(3))+(255,))
    out=root/'assets/scenes/dorm_exterior/sky';out.mkdir(parents=True,exist_ok=True)
    def write(path,data):path.write_bytes(data);return dict(path=path.relative_to(root).as_posix(),sha256=digest(data),bytes=len(data))
    texture={**write(out/'sky.rgba',tex.tobytes()),'width':16,'height':128};geometry=bytearray()
    for v in mesh['decoded_interleaved_vertices']:
        p=v['Position'];uv=v['TexCoord1'];geometry+=struct.pack('<9f',*(p[k] for k in 'XYZ'),uv['X'],uv['Y'],1,1,1,1)
    offset=len(geometry);indices=[i for s in mesh['submeshes'] for f in s['faces'] for i in f['indices']];assert len(indices)==270
    geometry+=struct.pack('<270I',*indices)
    asset=dict(schema=2,id='field.sky.g4',source_game='g4',sources=[model_src,env_src],environment_row=1,source_rgb={'zenith':top,'mid':mid,'horizon':low},geometry=write(out/'sky.bin',bytes(geometry)),textures={'sky':texture},draws=[dict(mesh='sky_base',material='sky_base',texture='sky',vertex_stride=9,vertex_offset=0,vertex_count=64,index_offset=offset,index_count=270,wrap_u=0,wrap_v=0,alpha_test_raw=[0],blend=False,cull='None',sky_background=True)],source_limit='Exact geometry, UV1 and gradient mask; three palette stop mapping and row selection are preview adaptations, not proven native TEV/weather runtime.')
    (out/'sky.json').write_text(json.dumps(asset,indent=2)+'\n',encoding='utf8');print('G4 native sky dome: 64 vertices, 90 triangles, original mask and source environment row 1')
if __name__=='__main__':main()
