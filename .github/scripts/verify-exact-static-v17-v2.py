"""Exact V17 file and immutable provider archive gate."""
import hashlib, json, pathlib, stat, sys, tarfile, zipfile, tempfile, shutil
P="1a95665148febf3a35f82c0923be0939cb7baaeb25f59fa744e534515ed1c81e"
R="513bb87e5a9f60ba831fa90ddc6f16a27e58b0f66f8c1d23b8c973332a6461d7"
N="e1e40c57993a22a9e63c2209506ff5554e8ba717cade36f524eaa931c877a604"
def require(ok,msg):
    if not ok: raise SystemExit(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
def safe_path(name):
    p=pathlib.PurePosixPath(name)
    require(name and not p.is_absolute() and chr(92) not in name and ":" not in name and all(x not in ("",".","..") for x in name.split("/")), "unsafe entry path")
    return name
def unlinked(path, want_dir=False):
    p=pathlib.Path(path).absolute()
    for a in reversed((p,*p.parents)):
        s=a.lstat()
        require(not stat.S_ISLNK(s.st_mode),"symlink in root path")
        if a!=p or want_dir: require(stat.S_ISDIR(s.st_mode),"not a directory")
        else: require(stat.S_ISREG(s.st_mode) and s.st_nlink==1,"nonregular/hardlinked file")
    return p
def exact_proof(path):
    p=unlinked(path).read_bytes()
    require(sha(p)==P,"wrong approved proof")
    d=json.loads(p); m=d["filesManifest"]
    require(len(m)==61042 and d["rawFingerprint"]==R and d["normalizedFingerprint"]==N,"wrong proof identity")
    require(all(safe_path(x) for x in m),"unsafe proof")
    return m
def verify(m, records, read):
    require(set(records)==set(m),"exact membership mismatch")
    raw=hashlib.sha256(); rows={}; total=0
    for k in sorted(records):
        b=read(records[k]); row={"bytes":len(b),"sha256":sha(b)}
        require(m[k]==row,"member digest/size differs: "+k)
        require(b"http://127.0.0.1:55931" not in b,"stage literal: "+k)
        rows[k]=row; total+=len(b); raw.update(k.encode()+b"\0"+b)
    norm=sha(json.dumps(rows,sort_keys=True,separators=(",",":")).encode())
    require(total==757901005 and total<1_000_000_000 and raw.hexdigest()==R and norm==N,"exact root identity mismatch")
    return {"files":len(rows),"bytes":total,"raw":R,"normalized":N,"proof":P}
def verify_tree(root,proof):
    root=unlinked(root,True); proof=unlinked(proof)
    require(not proof.is_relative_to(root),"private proof inside artifact")
    m=exact_proof(proof); files={}
    for f in root.rglob("*"):
        s=f.lstat(); k=safe_path(f.relative_to(root).as_posix())
        if stat.S_ISDIR(s.st_mode): continue
        require(stat.S_ISREG(s.st_mode) and s.st_nlink==1,"symlink/nonregular/hardlink")
        files[k]=f
    return verify(m, files, lambda p:p.read_bytes())
def verify_download(zip_path,proof,expected_zip_sha):
    p=unlinked(zip_path); m=exact_proof(proof)
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""): h.update(b)
    require(h.hexdigest()==expected_zip_sha,"wrong immutable remote digest")
    allowed_dirs={str(a) for k in m for a in pathlib.PurePosixPath(k).parents}
    with zipfile.ZipFile(p) as z, tempfile.TemporaryDirectory() as td:
        members=z.infolist()
        require(len(members)==1 and members[0].filename=="artifact.tar","unexpected wrapper membership")
        zi=members[0]; mode=(zi.external_attr>>16)&0xffff
        require(not zi.is_dir() and stat.S_IFMT(mode) in (0,stat.S_IFREG) and zi.file_size<=950_000_000,"invalid archive wrapper")
        tarpath=pathlib.Path(td)/"artifact.tar"
        with z.open(zi) as src, tarpath.open("xb") as dst:
            n=0
            while True:
                b=src.read(min(1024*1024,zi.file_size-n+1))
                if not b:break
                n+=len(b);require(n<=zi.file_size,"ZIP inflated beyond declared size");dst.write(b)
        require(tarpath.stat().st_size==zi.file_size,"zip length mismatch")
        with tarfile.open(tarpath,"r:") as t:
            records={}; seen=set()
            for item in t:
                name=item.name
                if name in (".","./"):
                    require(item.isdir() and "." not in seen,"duplicate/invalid root")
                    seen.add("."); continue
                if name.startswith("./"): name=name[2:]
                if item.isdir(): name=name.rstrip("/")
                name=safe_path(name)
                require(name not in seen,"duplicate normalized member")
                seen.add(name)
                if item.isdir():
                    require(name in allowed_dirs,"unexpected directory"); continue
                require(item.isreg() and not item.issym() and not item.islnk() and not item.issparse(),"nonregular/link/sparse tar entry")
                require(name in m and item.size==m[name]["bytes"],"unknown/incorrect tar entry")
                records[name]=item
            # No tar extraction to filesystem. Read exact regular member streams.
            parsed_end=t.offset
            require(0<parsed_end<tarpath.stat().st_size,"missing tar EOF")
            with tarpath.open("rb") as tail:
                tail.seek(parsed_end);remaining=tail.read()
                require(len(remaining)>=1024 and len(remaining)<=11264 and not any(remaining),"noncanonical tar trailing data")
            result=verify(m, records, lambda x:t.extractfile(x).read(m[x.name[2:] if x.name.startswith("./") else x.name]["bytes"]+1))
    return result|{"downloadDigest":expected_zip_sha}
if __name__=="__main__":
    require(len(sys.argv) in (4,5),"verify tree ROOT PROOF or download ZIP PROOF EXPECTED_SHA")
    mode=sys.argv[1]
    require((mode=="tree" and len(sys.argv)==4) or (mode=="download" and len(sys.argv)==5),"invalid mode")
    print(json.dumps(verify_tree(*sys.argv[2:]) if mode=="tree" else verify_download(*sys.argv[2:])))

