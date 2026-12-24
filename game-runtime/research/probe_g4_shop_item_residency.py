"""Identify anonymous original item archive entries by unchanged source bytes resident in a local native state."""
from pathlib import Path
import argparse,hashlib,sys,json,collections,zstandard as zstd

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);p.add_argument('state',type=Path);p.add_argument('out',type=Path);p.add_argument('archives',nargs='+');p.add_argument('--span',nargs=2,type=int,default=[140000000,170000000]);a=p.parse_args();on=a.online.resolve();sys.path[:0]=[str(on/'Engineering/Research'),str(on/'Engineering/Convert')];from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
 raw=a.state.read_bytes();data=zstd.ZstdDecompressor().decompress(raw[256:]);sha=lambda b:hashlib.sha256(b).hexdigest();result=[];start,end=a.span;assert 0<=start<end<=len(data);data=data[start:end]
 for file in a.archives:
  ar,e=tbaf_members(G4/'model/item'/file);matches=[]
  for k in e:
   stored=member(ar,e[k]);b=decompress_lz11(stored) if stored[0]==17 else stored
   if not b.startswith(b'CGFX') or len(b)<600:continue
   # Locate distinctive high-entropy subsequences in the source resource (data
   # payload survives native pointer relocation). Two independent matches must
   # have the same relative file offset to count as a source-residency witness.
   cand=[]
   for x in [int(len(b)*f)//16*16 for f in (.45,.60,.75,.87,.94)]:
    q=b[x:x+96]
    if len(set(q))<12:continue
    off=data.find(q)
    if off>=0:cand.append((x,off+start))
   common=collections.Counter(off-x for x,off in cand)
   if common and common.most_common(1)[0][1]>=2:
    base,n=common.most_common(1)[0];matches.append(dict(entry=k,sha256=sha(b),bytes=len(b),base=base,witness_count=n,samples=cand));print(file,k,base,n,flush=True)
  result.append(dict(archive=file,archive_sha256=sha(ar),matches=matches));print(file,'matches',len(matches),flush=True)
 a.out.write_text(json.dumps(dict(state_sha256=sha(raw),span=a.span,archives=result),indent=2),encoding='utf8')
if __name__=='__main__':main()
