"""Prepare original G4 mall components for later native placement verification.
Only the geometry-inspection copy has its texture dictionary detached; the
source model/texture bytes are untouched and texture mips decoded separately.
"""
import argparse,hashlib,json,struct,subprocess,sys
from pathlib import Path
import numpy as np
from render_g4_startroom_inspection import source_room
ROOT=Path(__file__).resolve().parents[1]
MEMBERS=['Concourse.bcres','Escalator.bcres','ShopNPC00.bcres','ShopNPC00Door.bcres','ShopDoor.bcres','ShopBoard.bcres','Board_L.bcres','Board_R.bcres','ShopPC06.bcres','ShopPC06Board.bcres','ShopPC00.bcres','ShopDLPre00.bcres','ShopDLPre00Board.bcres','ShopDLPre01.bcres','ShopDLPre01Board.bcres']+[f'ShopNPC{i:02d}.bcres' for i in range(1,8)]+[f'ShopNPC{i:02d}Board.bcres' for i in range(1,8)]+[f'ShopDef{i:02d}.bcres' for i in range(1,7)]+[f'ShopDef{i:02d}_Door.bcres' for i in range(1,7)]
def main():
 p=argparse.ArgumentParser();p.add_argument('online',type=Path);p.add_argument('--models',nargs='+');a=p.parse_args();on=a.online.resolve();sys.path[:0]=[str(on/'Engineering/Research'),str(on/'Engineering/Convert')]
 from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
 from cgfx_bind_geometry import geometry
 sha=lambda x:hashlib.sha256(x).hexdigest();raw,entries=tbaf_members(G4/'model/map/shoppingmall/map_shoppingmall_model.tarc');assert sha(raw)=='4912d1330b6f70c6050c5d12ef709ee1f7cd7b50d20681113dd0e787797fc3bc'
 out=ROOT/'tests/recordings/g4-mall-source-models';out.mkdir(exist_ok=True);texdir=out/'textures';texdir.mkdir(exist_ok=True);catalog=json.loads((out/'catalog.json').read_text(encoding='utf8')) if a.models and (out/'catalog.json').is_file() else {}
 for n in (a.models or MEMBERS):
  b=member(raw,entries[n]);b=decompress_lz11(b) if b[0]==17 else b;folder=out/Path(n).stem;folder.mkdir(exist_ok=True);source=folder/n;source.write_bytes(b);copy=bytearray(b);assert b[20:24]==b'DATA';count,ptr=struct.unpack_from('<II',b,36);assert count and ptr;struct.pack_into('<II',copy,36,0,0);assert copy[:36]==b[:36] and copy[44:]==b[44:];geometry_only=folder/'geometry-only.bcres';geometry_only.write_bytes(copy)
  rep=folder/'geometry-inspection.json';tr=folder/'texture-inspection.json';subprocess.run([str(on/'Checks/InspectCgfx.exe'),str(geometry_only),str(rep)],check=True,stdout=subprocess.DEVNULL);subprocess.run([str(on/'Checks/InspectCgfxTextures.exe'),str(source),str(tr)],check=True,stdout=subprocess.DEVNULL);m=json.loads(rep.read_text(encoding='utf-8-sig'));t=json.loads(tr.read_text(encoding='utf-8-sig'));assert m['source_sha256']==sha(copy) and t['source_sha256']==sha(b);assert len(m['models'])>=1
  m['textures']=[dict(x,decoded_path=x['levels'][0]['decoded_path']) for x in t['textures']];draws=[dict(draw,source_model=model['Name']) for model in m['models'] for draw in source_room(dict(m,models=[model]),geometry)];blob=bytearray();md=[];textures={};points=[]
  for d in draws:
   pixels=np.round(d['tex']*255).astype('uint8');h,w,_=pixels.shape;data=pixels.tobytes();key=sha(data);tex=texdir/(key+'.rgba');tex.write_bytes(data);textures[key]={'path':tex.relative_to(out).as_posix(),'sha256':key,'width':w,'height':h,'bytes':len(data)};v=np.asarray(d['vertices'],dtype='<f4');material=next(mat for mo in m['models'] if mo['Name']==d['source_model'] for mat in mo['materials'] if mat['Name']==d['name']);tev=material['FragmentShader']['TextureEnvironments'][0]['RawCommands'];ignore_vertex_rgb=(tev[0]&0xfff)==0xe31 and (tev[3]&0xffff)==1 and not material['IsVertexLightEnabled'];v[:,5:8]=1 if ignore_vertex_rgb else v[:,5:8];ix=np.asarray(d['indices'],dtype='<u4');assert v.shape[1]==9 and ix.max()<len(v);points.append(v[:,:3]);vo=len(blob);blob.extend(v.tobytes());io=len(blob);blob.extend(ix.tobytes());md.append({'model':d['source_model'],'mesh':d['mesh_node'],'material':d['name'],'texture':key,'vertex_stride':9,'vertex_offset':vo,'vertex_count':len(v),'index_offset':io,'index_count':ix.size,'wrap_u':d['wrap_u'],'wrap_v':d['wrap_v'],'blend':d['blend'],'cull':d['cull'],'alpha_test_raw':[int(d['alpha_test'])],'native_tev_source_primary_fragment':ignore_vertex_rgb})
  V=np.concatenate(points);gf=folder/'geometry.bin';gf.write_bytes(blob);meta={'source_sha256':sha(b),'geometry_inspection_sha256':sha(copy),'geometry':{'path':gf.relative_to(out).as_posix(),'sha256':sha(blob),'bytes':len(blob)},'bounds':[V.min(0).tolist(),V.max(0).tolist()],'textures':textures,'draws':md,'scope':'Native local geometry/materials only; world instances and routes await source witness.'};(folder/'model.json').write_text(json.dumps(meta,indent=2),encoding='utf8');catalog[n]={'source_sha256':sha(b),'draws':len(md),'bounds':meta['bounds'],'triangles':sum(x['index_count']//3 for x in md),'textures':count};print(n,catalog[n],flush=True)
 (out/'catalog.json').write_text(json.dumps(catalog,indent=2),encoding='utf8')
if __name__=='__main__':main()




