"""Trim the witnessed original locally authorized singing take at real silence.
No generated/transcribed/reconstructed music; no fabricated loop or public media.
"""
from pathlib import Path
import json,hashlib,subprocess,wave
ROOT=Path(__file__).resolve().parents[1]
def main():
 inp=ROOT/'tests/recordings/g4-singing-audio';wav=inp/'native-singing-source.wav';proof=json.loads((inp/'capture.json').read_text(encoding='utf8'));assert proof['source_unchanged'] and proof['frames']==6300 and proof['sample_rate']==32728
 with wave.open(str(wav)) as w:assert hashlib.sha256(w.readframes(w.getnframes())).hexdigest()==proof['pcm_sha256']=='d19d42570913476291b7a77376f9755cad44d0f51ec14ac3fea6f2a8eaa98d87'
 out=ROOT/'assets/singing';dest=out/'native-singing-audio.m4a';start,end=4.25,96.35
 # Exact original source silence 4.05-4.30; song onset 4.325. Original
 # performance trails to silence 96.25-96.35 before ordinary room BGM resumes.
 subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-ss',str(start),'-i',str(wav),'-t',str(end-start),'-c:a','aac','-b:a','96k','-movflags','+faststart',str(dest)],check=True)
 ref={'path':dest.relative_to(ROOT).as_posix(),'bytes':dest.stat().st_size,'sha256':hashlib.sha256(dest.read_bytes()).hexdigest(),'mime':'audio/mp4','source_pcm_sha256':proof['pcm_sha256'],'source_begin_seconds':start,'source_end_seconds':end,'chart_zero_seconds':.075,'scope':'Native original locally authorized performance audio; no invented or regenerated audio.'}
 (out/'native-singing-audio.json').write_text(json.dumps(ref,indent=2),encoding='utf8');print('Original recording trim',end-start,'seconds',ref['bytes'],'bytes')
if __name__=='__main__':main()
