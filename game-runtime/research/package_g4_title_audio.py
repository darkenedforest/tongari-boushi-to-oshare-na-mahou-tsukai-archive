"""Package the existing captured native title audio after the actual intro silence.
No source reconstruction, synthesis, or loop invention.
"""
from pathlib import Path
import hashlib,json,subprocess,struct,wave
ROOT=Path(__file__).resolve().parents[1]
def main():
 src=ROOT/'tests/recordings/g4-title-audio';proof=json.loads((src/'capture.json').read_text());wav=src/'native-title-source.wav';assert proof['source_unchanged'] and proof['sample_rate']==32728 and proof['frames']==4200
 with wave.open(str(wav)) as f:assert hashlib.sha256(f.readframes(f.getnframes())).hexdigest()==proof['pcm_sha256']
 out=ROOT/'assets/title';out.mkdir(exist_ok=True);dest=out/'native-title-audio.m4a'
 # Intro door SFX end 11.68s; original title music resumes after measured silence
 # at 17.84417s. Keep 0.1s of source silence before it. No invented repeat.
 start=17.74
 subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-ss',str(start),'-i',str(wav),'-c:a','aac','-b:a','96k','-movflags','+faststart',str(dest)],check=True)
 meta={'path':dest.relative_to(ROOT).as_posix(),'bytes':dest.stat().st_size,'sha256':hashlib.sha256(dest.read_bytes()).hexdigest(),'mime':'audio/mp4','source_pcm_sha256':proof['pcm_sha256'],'source_state_sha256':proof['source_state_sha256'],'source_begin_seconds':start,'source_duration_seconds':proof['duration_seconds']-start,'scope':'Original local native captured title audio only; finite source recording, no generated score or unverified loop.'}
 (out/'native-title-audio.json').write_text(json.dumps(meta,indent=2),encoding='utf8');print(meta)
if __name__=='__main__':main()
