"""Adapt the actual native main-menu enrollment button: replace only its baked label."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse,hashlib,json,struct,subprocess,shutil,sys
import numpy as np
from PIL import Image,ImageOps
from package_g4_skill_ui import parse_layout
sha=lambda b:hashlib.sha256(b).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('online',type=Path);a=p.parse_args();on=a.online.resolve();root=Path(__file__).resolve().parents[1];out=root/'assets/title';out.mkdir(parents=True,exist_ok=True)
 sys.path.insert(0,str(on/'Engineering/Research'))
 from probe_gateway_crosswalk import G4,tbaf_members,member,decompress_lz11
 from formats import darc
 raw,e=tbaf_members(G4/'ui/menu_mainmenu.tarc');assert sha(raw)=='7988f11e9e386356d3025e7fba9c83ba2ccb36c8f898f6a00846037c08ef0246'
 arc=member(raw,e['mainmenu.arc']);arc=decompress_lz11(arc) if arc[0]==0x11 else arc;assert sha(arc)=='df0049d2b38721261c381f1761654c53574be34b90658561b36291dc90c0e1ae'
 entries={r['name']:bytes.fromhex(r['original_payload_hex']) for r in darc.parse(arc)['entries'] if not r['is_dir']}
 layout=parse_layout(entries['main_btn_01.bclyt']);assert [(p['texture'],p['size']) for p in layout['panes'] if p['kind']=='pic1']==[('main_btn_02.bclim',(256.,64.))]
 native=np.array(Image.open(on/'Checks/G4_Runtime_fa51d76ad5684263a13ae6a6e6c0beea_Step0.png').convert('RGB'))[264:328,72:328];assert native.shape==(64,256,3)
 meta={'source_archive_sha256':sha(raw),'source_layout_sha256':layout['sha256'],'native_source_position':[72,264],'source_artwork':{},'scope':'Exact original enrollment menu button trim, geometry, colors and repeating diamond motif; original Japanese baked label removed using its own 16-pixel repeating source artwork. English label is drawn from source bitmap font in runtime.'}
 with TemporaryDirectory(prefix='title-source-button-') as tmp:
  work=Path(tmp);dll=work/'CGFXModel.dll';shutil.copy2(on/'Checks/CGFXModel.dll',dll);exe=work/'DecodeBclim.exe'
  subprocess.run([r'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe','/nologo','/target:exe',f'/reference:{dll}',f'/out:{exe}',str(root/'research/decode_g4_bclim.cs')],check=True,stdout=subprocess.DEVNULL)
  for name,source in [('normal','main_btn_02.bclim'),('highlight','main_btn_03.bclim')]:
   data=entries[source];assert struct.unpack_from('<HHII',data,len(data)-12)==(256,64,8,32768)
   file=work/source;file.write_bytes(data);subprocess.run([str(exe),str(file)],check=True,stdout=subprocess.DEVNULL)
   orig=np.array(ImageOps.flip(Image.frombytes('RGBA',(256,64),Path(str(file)+'.bgra').read_bytes(),'raw','BGRA')))
   mask=orig[:,:,3]==255;mask[:,75:185]=False;mask[:,:45]=False;mask[:,210:]=False
   if name=='normal':
    mae=float(np.abs(native[mask].astype(int)-orig[:,:,:3][mask].astype(int)).mean());assert mae<2.;meta['native_rgb_mae']=mae
   art=orig.copy()
   for x in range(77,179):art[19:45,x]=orig[19:45,48+(x-48)%16]
   untouched=np.ones(orig.shape[:2],bool);untouched[19:45,77:179]=False;assert np.array_equal(orig[untouched],art[untouched])
   dest=out/('menu-button-'+name+'.png');Image.fromarray(art).save(dest);meta['source_artwork'][name]={'path':dest.relative_to(root).as_posix(),'bytes':dest.stat().st_size,'sha256':sha(dest.read_bytes()),'source_sha256':sha(data)}
 (out/'menu-button.json').write_text(json.dumps(meta,indent=2),encoding='utf8');print('Original G4 menu button source RGB MAE',meta['native_rgb_mae'])
if __name__=='__main__':main()
