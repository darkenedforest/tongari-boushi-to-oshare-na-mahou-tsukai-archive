"""Rank native clothing source texture candidates by actual rendered color evidence."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse,json,sys,shutil,subprocess,struct
from PIL import Image
import numpy as np

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);a=p.parse_args();on=a.online.resolve();sys.path.insert(0,str(on/'Engineering/Research'))
    from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
    root=Path(__file__).resolve().parents[1];base=root/'tests/recordings/g4-enrollment-ui/native-creator-female';im=np.asarray(Image.open(base/'18-NONE-120.png').convert('RGB'))
    target={'upper':im[135:163,187:213], 'lower':im[171:183,184:216], 'shoes':im[188:208,182:219]}
    target={k:v.reshape(-1,3).astype(np.int16) for k,v in target.items()}
    target['upper']=target['upper'][(target['upper'][:,0]>100)&(target['upper'][:,0]>2*target['upper'][:,1])];target['lower']=target['lower'][(target['lower'][:,0]>100)&(target['lower'][:,0]>1.4*target['lower'][:,2])&(target['lower'][:,2]<100)];target['shoes']=target['shoes'][(target['shoes'].max(1)<160)&(target['shoes'][:,0]>target['shoes'][:,1])]
    result={k:[] for k in target}
    with TemporaryDirectory(prefix='g4-uniform-palette-') as tmp:
        work=Path(tmp);dll=work/'CGFXModel.dll';shutil.copy2(on/'Checks/CGFXModel.dll',dll);dec=work/'DecodeTchnk.exe'
        subprocess.run([r'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe','/nologo','/target:exe',f'/reference:{dll}',f'/out:{dec}',str(root/'research/decode_g4_tchnk.cs')],check=True,stdout=subprocess.DEVNULL)
        for arc_name in ('upper1','upper2','skirt','pants','onepiece1','onepiece2','shoes'):
            arc=G4/'model/char'/f'char_wearchnk_{arc_name}.tarc';raw,entries=tbaf_members(arc);folder=work/arc_name;folder.mkdir();files=[]
            for name in entries:
                if not name.endswith('.tchnk'):continue
                b=member(raw,entries[name]);b=decompress_lz11(b) if b[0]==0x11 else b
                if len(b)<16:continue
                fmt,w,h,n=struct.unpack_from('<4I',b)
                if fmt!=3 or len(b)!=16+w*h or n!=len(b):continue
                f=folder/name;f.write_bytes(b);files.append((f,w,h))
            for off in range(0,len(files),32):subprocess.run([str(dec),*[str(f) for f,_,_ in files[off:off+32]]],check=True,stdout=subprocess.DEVNULL)
            for f,w,h in files:
                a=np.asarray(Image.frombytes('RGBA',(w,h),Path(str(f)+'.bgra').read_bytes(),'raw','BGRA')).reshape(-1,4);a=np.unique(a[a[:,3]>200,:3],axis=0).astype(np.int16)
                if not len(a):continue
                for k in (('upper','lower') if arc_name.startswith('onepiece') else ('upper',) if arc_name.startswith('upper') else ('shoes',) if arc_name=='shoes' else ('lower',)):
                    dist=np.square(target[k][:,None,:].astype(np.int32)-a[None,:,:]).sum(2).min(1);row={'archive':arc_name,'member':f.name,'exact':float((dist==0).mean()),'near':float((dist<25).mean()),'mean':float(dist.mean()),'size':[w,h]};result[k].append(row)
            print(arc_name,len(files),flush=True)
    for k in result:result[k].sort(key=lambda a:(-a['exact'],-a['near'],a['mean']));print(k,result[k][:6],flush=True)
    (base/'uniform-palette-rank.json').write_text(json.dumps(result,indent=2),encoding='utf8')
if __name__=='__main__':main()
