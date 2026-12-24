"""Inspect exact cached clothing texture and model witnesses in native creator states."""
from pathlib import Path
import argparse,sys,json,hashlib,zstandard as zstd

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);p.add_argument('state',type=Path);a=p.parse_args();sys.path.insert(0,str(a.online/'Engineering/Research'))
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
    blob=a.state.read_bytes();assert blob[256:260]==bytes.fromhex('28b52ffd');size=zstd.frame_content_size(blob[256:]);assert 0<size<800*1024**2
    data=zstd.ZstdDecompressor().decompress(blob[256:],max_output_size=size);out=[]
    for arc in sorted((G4/'model/char').glob('char_wearchnk*.tarc')):
        if arc.stem.endswith('_r'):continue
        raw,entries=tbaf_members(arc)
        for name in entries:
            if not name.endswith('.tchnk'):continue
            b=member(raw,entries[name]);b=decompress_lz11(b) if b[0]==0x11 else b
            if len(b)<400:continue
            witnesses=[b[i:i+128] for i in (len(b)//4,len(b)//2,3*len(b)//4)];witnesses=[w for w in witnesses if len(set(w))>18]
            if not witnesses or data.find(witnesses[0])<0:continue
            hits=[data.find(w) for w in witnesses];full=data.find(b[16:]);
            if full>=0 or (len(hits)>=2 and min(hits)>=0):out.append({'archive':arc.name,'member':name,'payload_offset':full,'offsets':hits});print(out[-1],flush=True)
    raw,entries=tbaf_members(G4/'model/char/pc_model_base.tarc')
    for name in ['face_00','shirt','shirt_half','pants','skirt','onep','onep_half','shoes','leggings']:
        b=member(raw,entries[name+'.bcmdl']);b=decompress_lz11(b) if b[0]==0x11 else b
        w=[b[int(len(b)*f):int(len(b)*f)+128] for f in (.55,.65,.75,.85,.90)];hits=[data.find(x) for x in w if len(set(x))>30]
        if len(hits)>=2 and min(hits)>=0:out.append({'mesh':name,'offsets':hits});print(out[-1],flush=True)
    p=a.state.parent/'wear-witnesses.json';p.write_text(json.dumps({'state_sha256':hashlib.sha256(blob).hexdigest(),'matches':out},indent=2),encoding='utf8')
if __name__=='__main__':main()
