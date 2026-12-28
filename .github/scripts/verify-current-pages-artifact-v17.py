"""Review-only exact current GitHub Actions artifact metadata/readback; no writes.
Requires protected job GITHUB_* identity and GitHub-issued job token, never a personal token.
"""
import hashlib,json,os,pathlib,re,subprocess,sys,select,time
def need(v,m):
    if not v:raise SystemExit(m)
def gh(*args):return subprocess.check_output(['gh','api','--method','GET',*args],stderr=subprocess.DEVNULL,timeout=45)
def digest(p):
    h=hashlib.sha256()
    with pathlib.Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def fetch(artifact_id,output,metadata):
    repo=os.environ['GITHUB_REPOSITORY'];run=int(os.environ['GITHUB_RUN_ID']);attempt=int(os.environ['GITHUB_RUN_ATTEMPT']);commit=os.environ['GITHUB_SHA']
    need(repo=='darkenedforest/tongari-boushi-to-oshare-na-mahou-tsukai-archive' and run>0 and attempt>0 and re.fullmatch('[0-9a-f]{40}',commit),'wrong current workflow identity')
    need(artifact_id>0,'wrong artifact id');name=f'github-pages-v28-cookie-gallery-{run}-{attempt}'
    base='repos/'+repo+'/actions/'
    artifact=json.loads(gh(base+'artifacts/'+str(artifact_id)));run_info=json.loads(gh(base+'runs/'+str(run)))
    pages=json.loads(gh('--paginate','--slurp',base+'runs/'+str(run)+'/artifacts?per_page=100'));listings=[a for page in pages for a in page['artifacts']];need(all(page['total_count']==len(listings) for page in pages),'incomplete artifact list')
    matches=[a for a in listings if a['name']==name]
    need(len(matches)==1 and matches[0]['id']==artifact_id and matches[0]['digest']==artifact['digest'],'nonunique artifact')
    d=artifact['digest'];need(isinstance(d,str) and re.fullmatch('sha256:[0-9a-f]{64}',d),'missing digest')
    need(artifact['id']==artifact_id and artifact['name']==name and artifact['expired'] is False and artifact['workflow_run']['id']==run and artifact['workflow_run']['head_sha']==commit,'wrong artifact/run')
    need(run_info['id']==run and run_info['run_attempt']==attempt and run_info['head_sha']==commit and run_info['head_repository']['full_name']==repo,'wrong current attempt')
    need(0<artifact['size_in_bytes']<1_000_000_000,'unbounded provider artifact')
    metadata=pathlib.Path(metadata);need(not metadata.exists(),'metadata already exists')
    if output!='metadata-only':
        output=pathlib.Path(output);need(not output.exists(),'download output exists')
        # Bounded streamed actual provider archive; never log redirect or token.
        expected=artifact['size_in_bytes'];limit=time.monotonic()+600;total=0;stream_hash=hashlib.sha256()
        proc=subprocess.Popen(['gh','api','--method','GET',base+'artifacts/'+str(artifact_id)+'/zip'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        try:
            with output.open('xb') as f:
                while True:
                    remaining=limit-time.monotonic();need(remaining>0,'provider artifact timeout')
                    ready,_,_=select.select([proc.stdout],[],[],min(remaining,30));need(bool(ready),'provider stream stalled')
                    b=os.read(proc.stdout.fileno(),min(1024*1024,expected-total+1))
                    if not b:break
                    total+=len(b);need(total<=expected,'provider archive exceeded exact size');stream_hash.update(b);f.write(b)
            need(proc.wait(timeout=max(1,limit-time.monotonic()))==0 and total==expected and stream_hash.hexdigest()==d[7:] and output.stat().st_size==expected and digest(output)==d[7:],'actual archive size/digest differs')
        finally:
            if proc.poll() is None:proc.kill();proc.wait()

    with metadata.open('x',encoding='utf8') as f:json.dump({'artifact':artifact,'run':run_info,'artifacts':listings},f)
    print(d[7:])
if __name__=='__main__':
    need(len(sys.argv)==4,'usage: artifact_id OUTPUT|metadata-only METADATA')
    fetch(int(sys.argv[1]),sys.argv[2],sys.argv[3])
