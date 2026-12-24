"""Match original camera source curves to real native opening capture frames."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse,hashlib,json,subprocess,sys
from PIL import Image
import numpy as np
from render_g4_startroom_inspection import source_room,raster

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);a=p.parse_args()
    online=a.online.resolve();room=Path(__file__).resolve().parents[1]/'tests/recordings/g4-enrollment-ui/room-camera';out=room/'native-motion'
    if not (room/'verification.json').exists():subprocess.run([sys.executable,str(Path(__file__).with_name('verify_g4_startroom_camera.py')),str(online)],check=True)
    if not (out/'capture-report.json').exists():subprocess.run([sys.executable,str(Path(__file__).with_name('capture_g4_opening_motion.py')),str(online)],check=True)
    sys.path[:0]=[str(online/'Engineering/Research'),str(online/'Engineering/Convert')]
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
    from cgfx_bind_geometry import geometry
    sha=lambda b:hashlib.sha256(b).hexdigest()
    raw,es=tbaf_members(G4/'model/CharaMake/chara_make_model.tarc')
    assert sha(raw)=='9b7b8f23ee15a131d878f67fefeced41d0d5bc2993e0188dbb6566b86dd1db10'
    data=member(raw,es['startroom.bcres']);data=decompress_lz11(data) if data[0]==0x11 else data;assert sha(data)=='db8af892cff1f839458dfc11534d002f77ffc36949b2064c74b13fc36df40e00'
    with TemporaryDirectory(prefix='g4-camera-alignment-') as tmp:
        src=Path(tmp)/'startroom.bcres';dst=src.with_suffix('.json');src.write_bytes(data);subprocess.run([str(online/'Checks/InspectCgfx.exe'),str(src),str(dst)],check=True,stdout=subprocess.DEVNULL)
        d=source_room(json.loads(dst.read_text(encoding='utf-8-sig')),geometry)
    poses=np.array(json.loads((room/'verification.json').read_text())['samples_every_half_frame']['startroom_d']).reshape(-1,4,4)
    ref=json.loads((out/'capture-report.json').read_text());frames=list(range(45,241,5));assert all(sha((out/f'native-{n:03d}.png').read_bytes())==ref['frames'][str(n)]['sha256'] for n in frames)
    native=np.stack([np.asarray(Image.open(out/f'native-{n:03d}.png').crop((0,0,400,240)).resize((200,120),Image.Resampling.BILINEAR)).astype(float) for n in frames])
    scores=[]
    for i,pose in enumerate(poses):
        im=np.asarray(raster(d,pose,200,120).convert('RGB')).astype(float)
        # Clip per-pixel residuals to reduce influence of actor and moving flames.
        diff=np.abs(native-im).mean(-1);scores.append(np.minimum(diff,22).mean((1,2)))
        if i%50==0:print('camera sample',i,flush=True)
    scores=np.array(scores);rows=[]
    for k,n in enumerate(frames):
        best=int(np.argmin(scores[:,k]));rows.append({'api_frame':n,'source_frame':best/2,'error':float(scores[best,k]),'prior_frame_error':float(scores[int(np.clip((n-63)*2,0,300)),k])})
    assert [next(r['source_frame'] for r in rows if r['api_frame']==n) for n in (125,150,180,210,240)]==[89.5,101.,117.,131.,146.5]
    assert all(abs(r['source_frame']-(117+(r['api_frame']-180)*.5))<=1.5 for r in rows)
    (out/'source-camera-alignment.json').write_text(json.dumps(rows,indent=2),encoding='utf8');print('Verified 40 native frames against 301 camera samples; source clock approximately 30fps against 60fps capture.')
if __name__=='__main__':main()
