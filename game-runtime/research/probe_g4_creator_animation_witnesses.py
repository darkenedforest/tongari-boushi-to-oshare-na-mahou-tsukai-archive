"""Inventory exact source animation byte witnesses in an isolated original runtime state."""
from pathlib import Path
import argparse,sys,json,hashlib,zstandard as zstd

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);p.add_argument('state',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args();sys.path.insert(0,str(a.online/'Engineering/Research'))
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
    b=a.state.read_bytes();assert b[256:260]==bytes.fromhex('28b52ffd');size=zstd.frame_content_size(b[256:]);assert 0<size<800*1024**2;data=zstd.ZstdDecompressor().decompress(b[256:],max_output_size=size)
    raw,entries=tbaf_members(G4/'model/char/char_motion.tarc');result=[]
    for name in entries:
        if not name.endswith('.bcskla'):continue
        clip=member(raw,entries[name]);clip=decompress_lz11(clip) if clip[0]==0x11 else clip
        choices=[(offset,clip[offset:offset+128]) for offset in range(len(clip)//2,max(len(clip)//2,len(clip)-127),128)]
        choices=sorted(choices,key=lambda r:len(set(r[1])),reverse=True)[:3]
        if not choices or len(set(choices[0][1]))<28:continue
        pos=data.find(choices[0][1]);
        if pos<0:continue
        matches=[(offset,data.find(chunk),hashlib.sha256(chunk).hexdigest()) for offset,chunk in choices];full=data.find(clip)
        if full>=0 or sum(x[1]>=0 for x in matches)>=2:
            row={'source':name,'full':full,'witnesses':matches,'clip_sha256':hashlib.sha256(clip).hexdigest()};result.append(row);print(name,full,[(o,p) for o,p,_ in matches],flush=True)
    a.output.write_text(json.dumps({'state_sha256':hashlib.sha256(b).hexdigest(),'source_archive_sha256':hashlib.sha256(raw).hexdigest(),'matches':result},indent=2),encoding='utf8');print('matched',len(result),'of',len(entries),flush=True)
if __name__=='__main__':main()
