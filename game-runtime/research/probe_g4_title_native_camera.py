"""Recover exact resident title view/inverse, projection and plaza grid witnesses."""
from pathlib import Path
import argparse,hashlib,struct,json,zstandard as zstd
import numpy as np

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);a=p.parse_args()
 root=Path(__file__).resolve().parents[1]/'tests/recordings/g4-enrollment-ui/title-camera';src=a.online/'Checks/G4_Runtime_8c19dc8383634628b7200c37de449c19.state';b=src.read_bytes();sha=hashlib.sha256(b).hexdigest();assert sha=='6494a0b6877fa0941a92ac86fae6fbe94a520e82fc5c022ae1c2d6645997c3fb'
 d=zstd.ZstdDecompressor().decompress(b[256:]);off=148164348
 def matrix(o):
  return np.vstack([np.array(struct.unpack_from('<12f',d,o)).reshape(3,4),[0,0,0,1]])
 view=matrix(off-48);pose=matrix(off);assert np.max(np.abs(view@pose-np.eye(4)))<1e-5
 assert np.array_equal(pose,matrix(161407860));assert np.allclose(pose[:3,3],[76,4.7,32],atol=1e-6)
 pr=np.array(struct.unpack_from('<16f',d,off+48)).reshape(4,4);fy=float(pr[0,1]);fx=float(-pr[1,0]);assert abs(fy/fx-400/240)<1e-5
 assert abs(fy-4.5107)<.001 and abs(fx-2.7064)<.001
 mall=matrix(147957948);assert np.array_equal(mall,matrix(147958236));assert np.array_equal(mall,matrix(146598548));assert np.array_equal(mall[:3,3],[75.5,3,6.5])
 grids=[d[o:o+38400] for o in (142210288,161127460)];objects=[]
 for z in range(0,17):
  for x in range(57,80):
   i=(z*80+x)*5;known=struct.unpack_from('<H',grids[0],i)[0]
   if known not in (4,68,69,70,71,72):continue
   assert grids[0][i:i+5]==grids[1][i:i+5]
   objects.append({'type':known,'origin':[x+4.5,3,z+4.5]})
 assert {'type':72,'origin':[75.5,3,6.5]} in objects
 data={'state_sha256':sha,'camera_pose_offset':off,'duplicate_camera_pose_offset':161407860,'camera_view_offset':off-48,'camera_inverse_error':float(np.max(np.abs(view@pose-np.eye(4)))),'camera_pose_row':pose.T.ravel().tolist(),'pica_projection':pr.ravel().tolist(),'projection_fx':fx,'projection_fy':fy,'vertical_fov_degrees':float(np.rad2deg(2*np.arctan(1/fy))),'mall_origin':mall[:3,3].tolist(),'mall_transform_witnesses':[146598548,147957948,147958236],'object_grid_positions':objects,'scope':'Exact resident view/inverse and projection, repeated mall transform and matching scene grid. Source model assignment to plaza item types still checked by actual render.'}
 (root/'title-native-placement.json').write_text(json.dumps(data,indent=2),encoding='utf8');print('native camera',pose[:3,3],'vertical FOV',data['vertical_fov_degrees'],'mall',mall[:3,3],'grid',objects)
if __name__=='__main__':main()
