"""Identify exact title-state resident G4 field mesh records before building its backdrop."""
from pathlib import Path
import argparse,sys,struct,hashlib,json,collections,zstandard as zstd

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);a=p.parse_args();on=a.online.resolve();sys.path.insert(0,str(on/'Engineering/Research'))
 from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
 source=on/'Checks/G4_Runtime_8c19dc8383634628b7200c37de449c19.state';b=source.read_bytes();sha=lambda x:hashlib.sha256(x).hexdigest();assert sha(b)=='6494a0b6877fa0941a92ac86fae6fbe94a520e82fc5c022ae1c2d6645997c3fb';state=zstd.ZstdDecompressor().decompress(b[256:]);resident=collections.defaultdict(list);at=0
 while (at:=state.find(b'CGFX\xff\xfe\x14\x00',at))>=0:
  length=struct.unpack_from('<I',state,at+12)[0]
  if 24<=length<=len(state)-at:resident[length].append(at)
  at+=8
 result=[];near=[]
 for folder in ('model/map/ground','model/map/object','model/map/shoppingmall','model/char'):
  for arc in sorted((G4/folder).rglob('*.tarc')):
   if folder=='model/char' and arc.name not in ('npc_model_base.tarc','pc_model_base.tarc'):continue
   raw,entries=tbaf_members(arc)
   for name in entries:
    if not name.endswith(('.bcmdl','.bcres')):continue
    clip=member(raw,entries[name]);clip=decompress_lz11(clip) if clip[0]==0x11 else clip
    positions=[at for at in resident[len(clip)] if state[at:at+len(clip)]==clip]
    if positions:
     result.append({'archive':arc.relative_to(G4).as_posix(),'member':name,'sha256':sha(clip),'positions':positions});print(result[-1]['archive'],name,positions,flush=True)
    elif name.startswith(('shopping_mall','mall_out','tree_mall')):
     witnesses=[(off,state.find(clip[off:off+128])) for off in (int(len(clip)*f) for f in (.55,.65,.75,.85,.9)) if len(set(clip[off:off+128]))>30]
     if sum(pos>=0 for _,pos in witnesses)>=2:near.append({'archive':arc.relative_to(G4).as_posix(),'member':name,'sha256':sha(clip),'witnesses':witnesses});print('partial',name,witnesses,flush=True)
 out=Path(__file__).resolve().parents[1]/'tests/recordings/g4-enrollment-ui/title-camera/resident-models.json';out.write_text(json.dumps({'source_state_sha256':sha(b),'exact':result,'partial':near},indent=2),encoding='utf8');print('exact models',len(result),'partial',len(near))
if __name__=='__main__':main()
