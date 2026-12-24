"""Validate source-native creator control mapping, including visible selection.
The hair/face/skin evidence is from native differential model/texture witnesses.
Hair color is verified against exact decoded palette pixels, song selection only
against the native UI (no audio generated or played).
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse,hashlib,json,sys,struct,subprocess,shutil
import numpy as np
from PIL import Image
sha=lambda b:hashlib.sha256(b).hexdigest()
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);p.add_argument('--female',action='store_true');a=p.parse_args();on=a.online.resolve()
    root=Path(__file__).resolve().parents[1];base=root/'tests/recordings/g4-enrollment-ui';out=base/('native-creator-female-options' if a.female else 'native-creator-options')
    evidence=json.loads((out/'evidence.json').read_text(encoding='utf8'));controls=json.loads((base/('creator-female-lower-controls.json' if a.female else 'creator-lower-controls.json')).read_text(encoding='utf8'))
    assert evidence['source_state_sha256']==(json.loads((base/'native-creator-female/source-hashes.json').read_text(encoding='utf8'))['creator_state_sha256'] if a.female else '5055e472995bf95a981e4a6c977d5dc1a4e68750f74ccabbde151f25fa5f5fb9')
    sys.path.insert(0,str(on/'Engineering/Research'))
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
    raw,entries=tbaf_members(G4/'model/char/char_wearchnk.tarc');pal=[]
    with TemporaryDirectory(prefix='creator-hair-palette-') as tmp:
        work=Path(tmp);dll=work/'CGFXModel.dll';shutil.copy2(on/'Checks/CGFXModel.dll',dll);decoder=work/'DecodeTchnk.exe'
        compiler=Path(r'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe')
        subprocess.run([str(compiler),'/nologo','/target:exe',f'/reference:{dll}',f'/out:{decoder}',str(root/'research/decode_g4_tchnk.cs')],check=True,stdout=subprocess.DEVNULL)
        for i in range(8):
            name=f'ch00_hair_{i:02d}';b=member(raw,entries[name+'.tchnk']);b=decompress_lz11(b) if b[0]==0x11 else b;assert sha(b[16:])==evidence['source_witnesses'][name]
            path=work/(name+'.tchnk');path.write_bytes(b);subprocess.run([str(decoder),str(path)],check=True,stdout=subprocess.DEVNULL)
            _,w,h,_=struct.unpack_from('<4I',b);assert (w,h)==(32,32)
            im=np.array(Image.frombytes('RGBA',(w,h),Path(str(path)+'.bgra').read_bytes(),'raw','BGRA'))[:,:,:3];pal.append(np.unique(im.reshape(-1,3),axis=0))
    report={}
    for g,prefix,n,columns in [('hair','hair',10,5),('face','face',12,6),('haircolor','hcolor',8,4),('skin','fcolor',8,4),('song','song',4,4)]:
        rows=evidence['rows'][g];assert len(rows)==n+1
        for row in rows:assert sha((out/row['screen']).read_bytes())==row['screen_sha256']
        mapped={}
        for i,row in enumerate(rows[1:]):
            assert row['option']==i
            expected=i if g=='song' else 2*(i%columns)+i//columns
            screen=np.array(Image.open(out/row['screen']).convert('RGB'));crop=screen[240:,40:360]
            scores=[]
            for key,v in controls.items():
                if not key.startswith('Pos_'+prefix+'_'):continue
                t=np.array(Image.open(base/'menu_charmake'/(v['selected']+'.png')).convert('RGBA'));m=t[:,:,3]==255
                x,y=int(v['x'])-16,int(v['y'])-16;z=crop[y:y+32,x:x+32]
                scores.append((float((z[m]==t[:,:,:3][m]).all(1).mean()),int(key.split('_')[-1])))
            scores.sort(reverse=True);assert scores[0][1]==expected and scores[0][0]>.34 and scores[1][0]==0,(g,i,scores[:2])
            witness=[]
            if g=='hair':
                if i==0:witness=[k for k in rows[0]['source_matches'] if k.startswith('hair_03_00/' if a.female else 'hair_02_00/')]
                else:witness=row['new_witnesses']
                names={q.split('/')[0] for q in witness};assert len(witness)>=3 and len(names)==1
                source=next(iter(names))
            elif g=='face' or g=='skin':
                witness=([('faceSetPC000' if g=='face' else 'ch00_skin_01')] if i==0 else (['faceSetPC200'] if a.female and g=='face' and i==5 else row['new_witnesses']))
                assert len(witness)==1 and witness[0] in row['source_matches'];source=witness[0]
            elif g=='haircolor':
                pixels=screen[55:95,174:226].reshape(-1,3).astype(float);d=[np.square(pixels[:,None,:]-v[None,:,:]).sum(2).min(1) for v in pal]
                scores2=[float(np.median(s)) for s in d];best=int(np.argmin(scores2))
                assert scores2[best]==0 and sum(s==0 for s in scores2)==1 and int((d[best]<4).sum())>1800
                source=f'ch00_hair_{best:02d}';witness=[f'{int((d[best]<4).sum())}/2080 exact or near-exact native color pixels, median squared error 0']
            else:source=f'song_option_{i}';witness=['original selection highlight only; voice playback/controller not verified']
            mapped[f'{expected:02d}']={'source':source,'selection_witness':witness,'native_screen_sha256':row['screen_sha256']}
        report[g]=dict(sorted(mapped.items()));print(g,[v['source'] for v in report[g].values()])
    (base/('creator-female-source-options.json' if a.female else 'creator-male-source-options.json')).write_text(json.dumps(report,indent=2),encoding='utf8')
    print('PASS: all 42 native selections verified; source palette/geometry/face/skin mappings or voice UI index.')
if __name__=='__main__':main()
