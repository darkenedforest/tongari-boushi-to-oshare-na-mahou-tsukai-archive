"""Extract repeated rigid shop-grid transforms from two actual local G4 mall states.
Filename residency is reported separately; it does not by itself bind a mesh to a transform.
No source game data or state is distributed by this script.
"""
from pathlib import Path
import argparse,collections,hashlib,json
import numpy as np
import zstandard as zstd

def inspect(p):
 raw=p.read_bytes(); d=zstd.ZstdDecompressor().decompress(raw[256:]); names={}
 for n in ['Concourse.bcres','Escalator.bcres']+[f'ShopNPC{i:02d}.bcres' for i in range(8)]:
  names[n]=d.count(n.encode())
 assert names['Concourse.bcres'] and names['Escalator.bcres']
 # Known aligned native model allocations. Scan the broad scene region, not a fixed set of offsets.
 matches=collections.defaultdict(list)
 for start in (0,2):
  for begin in range(140000000+start,160000000,2000000):
   x=np.frombuffer(d,'<f4',count=500016,offset=begin); a=x[:-12]
   for side,r in [('east',[0,0,-1,0,1,0,1,0,0]),('west',[0,0,1,0,1,0,-1,0,0])]:
    idx=(0,1,2,4,5,6,8,9,10);m=(a>=r[0]-1e-5)&(a<=r[0]+1e-5)
    for j,k in zip(idx[1:],r[1:]):
     v=x[j:j+len(a)];m&=(v>=k-1e-5)&(v<=k+1e-5)
    for i in np.flatnonzero(m):
     xyz=tuple(round(float(x[i+j]),4) for j in (3,7,11));xx,y,zz=xyz
     if abs(abs(xx)-8)<1e-5 or abs(abs(xx)-12)<1e-5:
      if y in (-5.5,0,5.5) and zz in (-8.5,-20.5,-32.5,-44.5,-56.5,-68.5,-80.5):matches[(side,*xyz)].append(int(begin+i*4))
 return {'sha256':hashlib.sha256(raw).hexdigest(),'resident_model_names':names,'grid':[{'side':k[0],'translation':list(k[1:]),'count':len(v),'first_offset':v[0]} for k,v in sorted(matches.items()) if len(v)>=3]}

def main():
 a=argparse.ArgumentParser(description=__doc__);a.add_argument('state',type=Path,nargs='+');a.add_argument('--output',type=Path,required=True);x=a.parse_args(); assert len(x.state)>=2
 results=[inspect(p) for p in x.state];sets=[{(v['side'],*v['translation']) for v in r['grid']} for r in results];common=sorted(set.intersection(*sets)); assert len(common)>=15
 out={'states':results,'common_shop_grid_transforms':[list(v) for v in common],'scope':'Rigid repeated grid transform witnesses only; storefront model binding, entrance floor and exact source collision remain separate.'};x.output.write_text(json.dumps(out,indent=2)+'\n',encoding='utf8');print('shared transforms',len(common),common)
if __name__=='__main__':main()
