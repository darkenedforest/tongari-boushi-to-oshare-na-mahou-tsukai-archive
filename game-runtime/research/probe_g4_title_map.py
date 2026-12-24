"""Recover the G4 native title map tables and candidate 5-byte object grids.
The two runtime grids differ at dynamic items; do not substitute a G3 save grid.
"""
from pathlib import Path
import sys,struct,json,hashlib,zstandard as zstd,argparse
import numpy as np

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);a=p.parse_args();on=a.online.resolve();sys.path[:0]=[str(on/'Engineering/Research'),str(on/'Engineering/Convert')]
 from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11,parse_szl_payload,parse_reso
 from probe_gateway_scene_assets import nested
 from g3_field_layout import ground_layout
 sha=lambda x:hashlib.sha256(x).hexdigest();raw,e=tbaf_members(G4/'map/field/map_field_place.tarc');dec={n:decompress_lz11(member(raw,x)) for n,x in e.items()};A=dec['map_area_tbl.mart'];B=dec['map_block_tbl.mblt'];M=dec['map_masu_tbl.mmst'];assert (len(A),len(B),len(M))==(3584,9360,130560)
 blob=(on/'Checks/G4_Runtime_8c19dc8383634628b7200c37de449c19.state').read_bytes();assert sha(blob)=='6494a0b6877fa0941a92ac86fae6fbe94a520e82fc5c022ae1c2d6645997c3fb';d=zstd.ZstdDecompressor().decompress(blob[256:]);area=A[:112];expected,meta=ground_layout(area,B);m=146508964;assert d[m:m+120]==meta;grid=d[m-1144:m];native=np.frombuffer(grid,dtype='<u2');original=np.frombuffer(expected,dtype='<u2');diff=[{'cell':[int(i)%22,int(i)//22],'source':int(original[i]),'runtime':int(native[i])} for i in np.flatnonzero(native!=original)];assert len(diff)==10
 assert d.find(A)==146026236 and d.find(B)==146030012
 gb=decompress_lz11((G4/'global.lzs').read_bytes()[16:]);es=parse_reso(gb);gd=gb[es[9].data_offset:es[9].data_offset+es[9].length];od=gb[es[10].data_offset:es[10].data_offset+es[10].length];assert gd==nested(parse_szl_payload((on/'Engineering/Source/g3/data/global.lzs').read_bytes()),[9]) and od==nested(parse_szl_payload((on/'Engineering/Source/g3/data/global.lzs').read_bytes()),[10])
 # The candidate title grid locations are anchored by fixed objects that occur in both
 # original area0's source template and the independently witnessed G3 same-area map.
 # The recovered title grids themselves come from the G4 title state, not the G3 grid.
 a=np.frombuffer(area[:56],np.uint8).reshape(8,7);masu=np.frombuffer(M,dtype='<u2').reshape(255,16,16);template=np.block([[masu[bid] for bid in line] for line in a])[16:112,16:96].reshape(-1)
 report=json.loads((on/'Checks/Dorm_Exterior_ItemGrid_Source.json').read_text());old=(on/report['grid']['path']).read_bytes();assert sha(old)==report['grid']['sha256'];old_ids=np.frombuffer(old,dtype=np.dtype([('type','<u2'),('rest','V3')]))['type'];anchors=np.flatnonzero((template==old_ids)&(template!=0));assert len(anchors)==32
 out=Path(__file__).resolve().parents[1]/'tests/recordings/g4-enrollment-ui/title-camera';out.mkdir(exist_ok=True);rows=[];types=[]
 for off in (161127460,142210288):
  item=d[off:off+38400];ids=np.frombuffer(item,dtype=np.dtype([('type','<u2'),('rest','V3')]))['type'];assert int(np.count_nonzero(ids[anchors]==template[anchors]))==27;types.append(ids.copy());name=f'item-grid-{off}.bin';(out/name).write_bytes(item);rows.append({'offset':off,'file':name,'sha256':sha(item),'nonzero_cells':int(np.count_nonzero(ids)),'static_anchor_matches':27,'extent':[80,96,5]})
 assert np.count_nonzero(types[0]==types[1])==7618
 # Native title scene configuration contains rounded endpoints for all 7 viewpoints,
 # not proof of which one the original is actively using.
 cameras=[]
 for j in range(7):
  offset=141862556+j*100;v=struct.unpack_from('<23f',d,offset);cameras.append({'source_offset':offset,'target_xyz':list(v[:3]),'upper_endpoint_xyz':list(v[17:20]),'lower_endpoint_xyz':list(v[20:23]),'tail_hex':d[offset+92:offset+100].hex()})
 result={'state_sha256':sha(blob),'source_table_sha256':{n:sha(b) for n,b in dec.items()},'ground':{'metadata_offset':m,'grid_offset':m-1144,'matched_cells':562,'overrides':diff,'area_hex':area.hex(),'runtime_grid_hex':grid.hex(),'metadata_hex':meta.hex()},'items':rows,'same_item_types':7618,'ground_definitions_sha256':sha(gd),'object_definitions_sha256':sha(od),'title_camera_config':cameras};(out/'title-map.json').write_text(json.dumps(result,indent=2),encoding='utf8');print('PASS native G4 tile map 562/572 with 10 runtime overrides; two 80x96x5 item grids with 27/32 static anchors; 7618 same types.')
if __name__=='__main__':main()
