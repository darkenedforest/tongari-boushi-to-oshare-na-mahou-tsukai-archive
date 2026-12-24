from pathlib import Path
import zstandard as zstd,numpy as np,struct,sys,json,hashlib
p=Path(sys.argv[1]);d=zstd.ZstdDecompressor().decompress(p.read_bytes()[256:]);rows=[]
for start in (0,1,2,3):
 for b in range(138000000+start,160000000,1000000):
  a=np.frombuffer(d,'<f4',count=250064,offset=b);q=a[:-16]; fy=a[1:len(q)+1]; fx=a[4:len(q)+4];mask=(np.abs(q)<1.e-4)&(fy>1)&(fy<10)&(fx<-.5)&(fx>-8)&(np.abs(fy+fx*5/3)<1e-4)
  for i in np.flatnonzero(mask):
   off=b+int(i)*4;pr=a[i:i+16].reshape(4,4);view=np.vstack([np.array(struct.unpack_from('<12f',d,off-96)).reshape(3,4),[0,0,0,1]]);pose=np.vstack([np.array(struct.unpack_from('<12f',d,off-48)).reshape(3,4),[0,0,0,1]])
   if not np.isfinite(view).all() or not np.isfinite(pose).all():continue
   if np.max(abs(view@pose-np.eye(4)))>1e-4:continue
   if np.max(abs(pose[:3,:3]@pose[:3,:3].T-np.eye(3)))>1e-4:continue
   eye=pose[:3,3];fwd=-pose[:3,2];row={'state_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'offset':off,'pose':pose.tolist(),'eye':eye.tolist(),'fwd':fwd.tolist(),'fov':float(np.rad2deg(2*np.arctan(1/pr[0,1]))),'fx':float(-pr[1,0]),'fy':float(pr[0,1])};rows.append(row); print(row,flush=True)
Path(sys.argv[2]).write_text(json.dumps(rows,indent=2))

