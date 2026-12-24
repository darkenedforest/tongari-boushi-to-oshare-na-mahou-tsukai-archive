"""Verify original manual-creator appearance against the isolated native states.

Only hashes and source texture/model witness offsets are printed. Neither the
serialized game data nor raw assets are tracked or modified.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse, hashlib, json, subprocess, sys
import zstandard as zstd

sha=lambda b:hashlib.sha256(b).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);p.add_argument('creator_state',type=Path);a=p.parse_args();online=a.online.resolve()
    sys.path.insert(0,str(online/'Engineering/Research'))
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
    archives={}
    def read(arc,name):
        if arc not in archives:archives[arc]=tbaf_members(G4/'model/char'/arc)
        raw,entries=archives[arc];data=member(raw,entries[name]);return decompress_lz11(data) if data[0]==0x11 else data
    source={}
    with TemporaryDirectory(prefix='g4-default-face-') as tmp:
        work=Path(tmp)
        for n in ('faceSetPC000','faceSetPC150'):
            path=work/(n+'.bctex');path.write_bytes(read('pc_model_facetex.tarc',path.name));out=work/(n+'.json');subprocess.run([str(online/'Checks/InspectCgfxTextures.exe'),str(path),str(out)],check=True,stdout=subprocess.DEVNULL)
            info=json.loads(out.read_text(encoding='utf-8-sig'))['textures'][0];assert info['Name']=='c00_face00_00';data=Path(info['levels'][0]['native_path']).read_bytes();assert len(data)==4096;source[n+'_mip0']=data
    for n in ('ch00_skin_01','ch00_skin_07'):
        data=read('char_wearchnk.tarc',n+'.tchnk');assert len(data)==4112;source[n+'_payload']=data[16:]
    for name,offsets in [('hair_01_00',(15650,23220)),('hair_02_00',(15077,22360))]:
        data=read('pc_model_base.tarc',name+'.bcmdl')
        for i,off in enumerate(offsets):source[f'{name}_witness_{i}']=data[off:off+256];assert len(source[f'{name}_witness_{i}'])==256
    snapshots=[('random_mirror',online/'Checks/G4_Runtime_8701feb461e449b2b9f5f12c9438f9b0.state','59da3a5c75da5cd0d8af59bd642bd705101a2a0c6a248c49ea201722e520b9e1'),('manual_default',a.creator_state.resolve(),'5055e472995bf95a981e4a6c977d5dc1a4e68750f74ccabbde151f25fa5f5fb9')]
    rows={}
    for state,p,expected in snapshots:
        raw=p.read_bytes();assert sha(raw)==expected and raw[256:260]==bytes.fromhex('28b52ffd');size=zstd.frame_content_size(raw[256:]);assert 0<size<800*1024**2
        data=zstd.ZstdDecompressor().decompress(raw[256:],max_output_size=size);matches={}
        for key,witness in source.items():
            pos=data.find(witness);matches[key]={'offset':pos,'sha256':sha(witness),'bytes':len(witness)}
        rows[state]={'state_sha256':expected,'matches':matches};del data,raw
    new_keys=('faceSetPC000_mip0','ch00_skin_01_payload','hair_02_00_witness_0','hair_02_00_witness_1')
    old_keys=('faceSetPC150_mip0','ch00_skin_07_payload','hair_01_00_witness_0','hair_01_00_witness_1')
    for key in new_keys:assert rows['random_mirror']['matches'][key]['offset']==-1 and rows['manual_default']['matches'][key]['offset']>=0,key
    for key in old_keys:assert rows['random_mirror']['matches'][key]['offset']>=0 and rows['manual_default']['matches'][key]['offset']>=0,key
    print(json.dumps(rows,indent=2));print('PASS: source default face, skin, and hair geometry witnesses appeared on the manual-creator transition; previous mirrored assets retained in memory.')

if __name__=='__main__':main()
