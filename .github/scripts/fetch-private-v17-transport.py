"""Review-only protected private transport retrieval, no URL or secret logging.
Expected bucket/object/generation/hash pins supplied independently via protected environment.
"""
import base64,datetime as dt,hashlib,json,os,pathlib,re,sys,time,urllib.parse,urllib.request
TAR_BYTES=804679680
TAR_SHA="dbd0c272a710a33e2b44036fdcad4c6a1a1e065fa754e2152e00449c239ca207"
PROOF_BYTES=10399498
PROOF_SHA="1a95665148febf3a35f82c0923be0939cb7baaeb25f59fa744e534515ed1c81e"
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def env(k):
    v=os.environ.get(k,'');need(bool(v),'missing protected pin '+k);return v
def hexpin(v):need(bool(re.fullmatch('[0-9a-f]{64}',v)),'invalid exact digest')
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):raise RuntimeError('private object redirect refused')
def signed_url(url,bucket,obj,generation):
    need(isinstance(url,str) and len(url)<8192,'invalid private URL')
    u=urllib.parse.urlsplit(url);need(u.scheme=='https' and u.netloc=='storage.googleapis.com' and not u.fragment and u.path=='/'+bucket+'/'+urllib.parse.quote(obj,safe='/'),'wrong exact private object')
    pairs=urllib.parse.parse_qsl(u.query,strict_parsing=True,keep_blank_values=True);keys=[k for k,v in pairs];need(len(keys)==len(set(keys)),'duplicate signed query');q=dict(pairs)
    required={'generation','X-Goog-Algorithm','X-Goog-Credential','X-Goog-Date','X-Goog-Expires','X-Goog-SignedHeaders','X-Goog-Signature'}
    need(set(q)==required and q['generation']==generation and q['X-Goog-Algorithm']=='GOOG4-RSA-SHA256' and q['X-Goog-SignedHeaders']=='host' and re.fullmatch('[0-9a-fA-F]+',q['X-Goog-Signature']) and len(q['X-Goog-Signature'])>=128,'wrong signed generation/fields')
    issued=dt.datetime.strptime(q['X-Goog-Date'],'%Y%m%dT%H%M%SZ').replace(tzinfo=dt.timezone.utc);ttl=int(q['X-Goog-Expires']);now=dt.datetime.now(dt.timezone.utc);need(0<ttl<=900 and issued<=now<issued+dt.timedelta(seconds=ttl),'private URL expired or overlong')
    return url
def one(url,bucket,obj,generation,expected_bytes,expected_sha,out):
    hexpin(expected_sha);need(re.fullmatch('[1-9][0-9]*',generation) and 0<expected_bytes<1_000_000_000,'wrong size/generation')
    url=signed_url(url,bucket,obj,generation);out=pathlib.Path(out);need(not out.exists() and out.parent.is_dir() and not out.parent.is_symlink(),'unsafe output')
    req=urllib.request.Request(url,headers={'Accept-Encoding':'identity','Cache-Control':'no-cache'});op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect());start=time.monotonic();h=hashlib.sha256();n=0
    with op.open(req,timeout=30) as r:
        need(r.status==200 and r.geturl()==url and r.headers.get('x-goog-generation')==generation and r.headers.get('Content-Length')==str(expected_bytes) and r.headers.get('Content-Encoding','identity') in ('','identity'),'wrong actual private object response')
        with out.open('xb') as f:
            while True:
                need(time.monotonic()-start<900,'private download bounded timeout')
                b=r.read(min(1024*1024,expected_bytes-n+1))
                if not b:break
                n+=len(b);need(n<=expected_bytes,'oversized private object');h.update(b);f.write(b)
    need(n==expected_bytes and h.hexdigest()==expected_sha,'private object digest/size mismatch')
    print('Private exact object verified bytes',n)
def main():
    need(len(sys.argv)==3 and sys.argv[1] in ('all','proof-only'),'usage all|proof-only approved-directory')
    kind=sys.argv[1];dest=pathlib.Path(sys.argv[2]);need(dest.is_dir() and not dest.is_symlink(),'wrong private destination')
    # One protected environment secret, independently pinned object identities outside it.
    raw=base64.b64decode(env('V17_PRIVATE_TRANSFER_JSON_B64'),validate=True);need(len(raw)<20000,'oversized private secret')
    secrets=json.loads(raw);need(set(secrets)=={'tarUrl','proofUrl'},'wrong private secret shape')
    bucket=env('APPROVED_PRIVATE_TRANSFER_BUCKET');prefix=env('APPROVED_V17_PRIVATE_OBJECT_PREFIX')
    need(re.fullmatch('[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]',bucket) and re.fullmatch('[A-Za-z0-9_./-]+',prefix) and not any(x in ('','.','..') for x in prefix.split('/')) and prefix.split('/')[-1]==TAR_SHA and env('APPROVED_V17_PRIVATE_TAR_SHA256')==TAR_SHA,'wrong independently protected transfer pins')
    if kind=='all':
        one(secrets['tarUrl'],bucket,prefix+'/release.tar',env('APPROVED_V17_TAR_GENERATION'),TAR_BYTES,TAR_SHA,dest/'transport.tar')
    one(secrets['proofUrl'],bucket,prefix+'/release-proof.json',env('APPROVED_V17_PROOF_GENERATION'),PROOF_BYTES,PROOF_SHA,dest/'proof.json')
if __name__=='__main__':
    try:main()
    except BaseException:
        # Never print URL-bearing urllib exception or secret data into Actions logs.
        print('Private transport verification failed (no URL/secret logged)',file=sys.stderr);raise SystemExit(1)
