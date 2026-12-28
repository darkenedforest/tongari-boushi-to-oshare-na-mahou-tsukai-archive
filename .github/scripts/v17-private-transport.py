"""Exact V17 private transport unpack and canonical stream verification."""
import argparse,hashlib,json,os,pathlib,stat,tarfile,time,concurrent.futures,io
from pathlib import Path,PurePosixPath
P="622a203f5d81e2d7ace6fc9292f1bcd8fe86b228121eeac17b2dc2b8c4ca6521"
R="89c175bab839054a995bd8ea55f2f9a494606f585995fbd46a8819406dd263cc"
N="23b332813d89c0e5c1aed8a90f250f99f934dfa8787151ee61489cfe2b17773b"
COUNT=61042; SIZE=757916259
def need(ok,msg):
    if not ok: raise RuntimeError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def safe(k):
    need(isinstance(k,str) and k and not PurePosixPath(k).is_absolute() and '\\' not in k and ':' not in k and all(x not in ('','.','..') for x in k.split('/')),'unsafe path')
    return k
def unlinked(p,dir=False):
    p=Path(p).absolute()
    for a in reversed((p,*p.parents)):
        s=a.lstat();need(not stat.S_ISLNK(s.st_mode) and not(getattr(s,'st_file_attributes',0)&0x400),'link/reparse path')
        need(stat.S_ISDIR(s.st_mode) if a!=p or dir else stat.S_ISREG(s.st_mode) and s.st_nlink==1,'nonregular/hardlink')
    return p
def manifest(p):
    b=unlinked(p).read_bytes();need(sha(b)==P,'proof mismatch');j=json.loads(b);m=j['filesManifest'];need(len(m)==COUNT and j['files']==COUNT and j['bytes']==SIZE and j['rawFingerprint']==R and j['normalizedFingerprint']==N and not j['publicDeployment'],'manifest identity');need(all(safe(k) for k in m),'membership');return m
def rows(root,m):
    root=unlinked(root,True);r={}
    def go(d):
        with os.scandir(d) as es:
            for e in es:
                p=Path(e.path);z=p.lstat();need(not stat.S_ISLNK(z.st_mode) and not(getattr(z,'st_file_attributes',0)&0x400),'link/reparse member')
                if stat.S_ISDIR(z.st_mode):go(p)
                else:
                    need(stat.S_ISREG(z.st_mode) and z.st_nlink==1,'nonregular/hardlink');r[safe(p.relative_to(root).as_posix())]=p
    go(root);need(set(r)==set(m),'exact membership');return r
def read_regular(p,size):
    st=p.lstat();need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and not(getattr(st,'st_file_attributes',0)&0x400) and st.st_size==size,'source member changed')
    with p.open('rb') as f:
        z=os.fstat(f.fileno());need(stat.S_ISREG(z.st_mode) and z.st_nlink==1 and z.st_size==size and (z.st_dev,z.st_ino)==(st.st_dev,st.st_ino),'source identity changed')
        b=f.read(size+1);need(len(b)==size,'source size mismatch')
    return b
def accumulate(raw,measured,k,b,m):
    r={'bytes':len(b),'sha256':sha(b)};need(r==m[k],'member mismatch: '+k);need(b'http://127.0.0.1:55931' not in b,'private stage literal: '+k);measured[k]=r;raw.update(k.encode()+b'\0'+b)
def result(raw,measured):
    norm=sha(json.dumps(measured,sort_keys=True,separators=(',',':')).encode());total=sum(z['bytes'] for z in measured.values());need(len(measured)==COUNT and total==SIZE and raw.hexdigest()==R and norm==N,'root identity');return {'files':len(measured),'bytes':total,'raw':R,'normalized':N,'proof':P}
def verified(m,records,visit=lambda k,b:None,tag='tree'):
    raw=hashlib.sha256();measured={};need(set(records)==set(m),'membership mismatch');ks=sorted(m)
    def one(k):return k,read_regular(records[k],m[k]['bytes'])
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for i in range(0,len(ks),128):
            for k,b in pool.map(one,ks[i:i+128]):accumulate(raw,measured,k,b,m);visit(k,b)
            if i%10240==0:print(tag,i,flush=True)
    return result(raw,measured)
def header(k,n):
    v=tarfile.TarInfo(k);v.size=n;v.mode=0o644;v.uid=v.gid=0;v.uname=v.gname='';v.mtime=0
    return v.tobuf(format=tarfile.GNU_FORMAT,encoding='utf-8',errors='strict')
def zero_pad(n):return (-n)%tarfile.BLOCKSIZE
def archive_length(m):
    n=sum(len(header(k,z['bytes']))+z['bytes']+zero_pad(z['bytes']) for k,z in m.items())+2*tarfile.BLOCKSIZE
    return n+(-n)%tarfile.RECORDSIZE
def file_sha(p):
    p=unlinked(p);h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def inspect_tar(archive,m,dest=None):
    archive=unlinked(archive);expected_length=archive_length(m);need(archive.stat().st_size==expected_length and expected_length<1_000_000_000,'noncanonical transport length')
    if dest:
        dest=Path(dest).absolute();need(not dest.exists(),'destination exists');unlinked(dest.parent,True);dest.mkdir()
    raw=hashlib.sha256();measured={};digest=hashlib.sha256()
    with archive.open('rb') as f:
        def take(n):
            b=f.read(n);need(len(b)==n,'truncated tar');digest.update(b);return b
        for i,k in enumerate(sorted(m)):
            n=m[k]['bytes'];hd=header(k,n);need(take(len(hd))==hd,'unexpected tar header: '+k)
            b=take(n);accumulate(raw,measured,k,b,m);pad=zero_pad(n);need(take(pad)==bytes(pad),'nonzero tar entry pad')
            if dest:
                q=dest/k;need(q.resolve().is_relative_to(dest.resolve()),'path escape')
                # Existing destination tree is exclusively ours; still verify
                # each actual parent path and exclusive child create.
                q.parent.mkdir(parents=True,exist_ok=True);unlinked(q.parent,True)
                with q.open('xb') as out:out.write(b)
            if i%10000==0:print('canonical tar readback',i,flush=True)
        tail=expected_length-f.tell();need(tail>=2*tarfile.BLOCKSIZE and take(tail)==bytes(tail) and f.read(1)==b'','noncanonical trailing tar bytes')
    r=result(raw,measured)
    if dest:need(verified(m,rows(dest,m),tag='unpacked OUT')==r,'extracted tree mismatch')
    return r,digest.hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument('cmd',choices=['unpack']);p.add_argument('--archive',type=Path,required=True);p.add_argument('--proof',type=Path,required=True);p.add_argument('--sha256',required=True);p.add_argument('--target',type=Path,required=True);x=p.parse_args()
    need(x.sha256=="3f8b8be1cc2a87d53f7bbd45d2ae432cf3ea0a971585b82c2a93a344b7ff04f9" and file_sha(x.archive)==x.sha256,'transport hash mismatch')
    r,digest=inspect_tar(x.archive,manifest(x.proof),x.target);need(digest==x.sha256,'transport changed during unpack');print(json.dumps(r))
if __name__=='__main__':main()
