"""Measure the original opening eye closure events from dense native frames."""
from pathlib import Path
import argparse,hashlib,json,sys,subprocess
from PIL import Image
import cv2,numpy as np

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);a=p.parse_args()
    room=Path(__file__).resolve().parents[1]/'tests/recordings/g4-enrollment-ui/room-camera';d=room/'native-dense'
    if not (d/'capture-report.json').exists():
        subprocess.run([sys.executable,str(Path(__file__).with_name('capture_g4_opening_motion.py')),str(a.online),'--dense'],check=True)
    ref=json.loads((d/'capture-report.json').read_text());rows=[];closed=[]
    for n in range(85,421):
        path=d/f'native-{n:03d}.png';assert hashlib.sha256(path.read_bytes()).hexdigest()==ref['frames'][str(n)]['sha256']
        im=np.asarray(Image.open(path).convert('RGB'))[:140].astype(float)
        mask=((im[:,:,2]>im[:,:,0]*1.4)&(im[:,:,2]>75)&(im[:,:,1]>30)&(np.indices(im.shape[:2])[0]>30)).astype(np.uint8)
        _,_,stats,centers=cv2.connectedComponentsWithStats(mask)
        eyes=[s[4] for s,c in zip(stats[1:],centers[1:]) if 25<=s[4]<=200 and c[0]<300]
        assert len(eyes) in (0,2),(n,eyes)
        rows.append({'api_frame':n,'eyes_open':bool(eyes)})
        if not eyes:
            if closed and n==closed[-1][-1]+1:closed[-1].append(n)
            else:closed.append([n])
    ranges=[[g[0],g[-1]+1] for g in closed];assert ranges==[[130,146],[162,178],[310,326],[346,362]]
    # Camera alignment established source frame117 at native API180, source
    # rate 30 vs API60. Source frame0 therefore precedes the measured state's
    # API0 by54 half-frames. These are captured blink intervals, not a
    # claim about the original randomized controller outside the capture.
    output={'native_api_intervals':ranges,'opening_half_frame_intervals':[[i+54,j+54] for i,j in ranges],'capture_frames':rows}
    (d/'blink-verification.json').write_text(json.dumps(output,indent=2),encoding='utf8')
    print(output['opening_half_frame_intervals'])
if __name__=='__main__':main()
