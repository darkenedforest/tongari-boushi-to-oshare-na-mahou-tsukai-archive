"""Content-addressed byte-range media for original DS asset galleries."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib import error, parse, request
import base64
import hashlib
import json

from upload_patches import BUCKET, existing_md5, token


def media_url(name):
    return f'https://storage.googleapis.com/download/storage/v1/b/{BUCKET}/o/{parse.quote(name, safe="")}?alt=media'


class PackWriter:
    def __init__(self, output_dir, prefix, target_bytes=16 << 20):
        self.directory = Path(output_dir)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.prefix = prefix.strip('/')
        self.target = target_bytes
        self.file = None
        self.hash = None
        self.pending = []
        self.seen = {}
        self.packs = []

    def reuse(self, previous):
        """Reuse verified byte ranges from an earlier clean build of this media set."""
        import gzip
        from urllib.parse import unquote, urlsplit
        previous = Path(previous)
        audit = json.loads((previous/'audit.json').read_text(encoding='utf8'))
        by_pack = {}
        for pack in audit['packs']:
            if media_url(self.prefix+'/'+pack['sha256']+'.pack') != pack['url']:
                raise ValueError('Previous media belongs to a different archive prefix')
            by_pack[pack['url']] = (pack,set())
        def collect(obj):
            if isinstance(obj,list):
                for v in obj:collect(v)
            elif isinstance(obj,dict):
                if {'url','mime','offset','length'} <= obj.keys():
                    by_pack[obj['url']][1].add((obj['offset'],obj['length'],obj['mime']))
                else:
                    for v in obj.values():collect(v)
        for page in audit['summary']['shards']:
            filename=unquote(urlsplit(page['url']).path).split('/')[-1]
            content=(previous/'shards'/filename).read_bytes()
            if hashlib.sha256(content).hexdigest()+'.json.gz' != filename:
                raise ValueError('Previous index was modified')
            collect(json.loads(gzip.decompress(content))['records'])
        for url,(pack,references) in by_pack.items():
            source=previous/'packs'/(pack['sha256']+'.pack')
            data=source.read_bytes()
            if hashlib.sha256(data).hexdigest()!=pack['sha256']:
                raise ValueError('Previous pack was modified')
            for pos,n,mime in references:
                if pos<0 or n<=0 or pos+n>len(data):raise ValueError('Invalid previous range')
                digest=hashlib.sha256(memoryview(data)[pos:pos+n]).digest()
                self.seen[digest,mime]=dict(offset=pos,length=n,mime=mime,url=url)
            output=self.directory/source.name
            if not output.exists():output.hardlink_to(source)
            self.packs.append(pack)

    def add(self, payload, mime):
        if not payload:
            raise ValueError('Cannot pack empty data')
        key = (hashlib.sha256(payload).digest(), mime)
        if key in self.seen:
            return self.seen[key]
        if self.file and self.file.tell() + len(payload) > self.target:
            self._close()
        if self.file is None:
            self.file = NamedTemporaryFile(dir=self.directory, suffix='.partial', delete=False)
            self.hash = hashlib.sha256()
        entry = dict(offset=self.file.tell(), length=len(payload), mime=mime)
        self.pending.append(entry)
        self.file.write(payload)
        self.hash.update(payload)
        self.seen[key] = entry
        return entry

    def _close(self):
        size = self.file.tell()
        self.file.close()
        digest = self.hash.hexdigest()
        dest = self.directory / (digest + '.pack')
        partial = Path(self.file.name)
        if dest.exists():
            with dest.open('rb') as existing:
                matches = hashlib.file_digest(existing, 'sha256').hexdigest() == digest
            if dest.stat().st_size != size or not matches:
                raise ValueError(f'Invalid existing pack: {dest.name}')
            partial.unlink()
        else:
            partial.rename(dest)
        url = media_url(self.prefix + '/' + dest.name)
        for ref in self.pending:
            ref['url'] = url
        self.packs.append(dict(sha256=digest, bytes=size, url=url))
        self.pending.clear()
        self.file = None

    def finish(self):
        if self.file is not None:
            self._close()
        return self.packs


def publish(pack_dir, prefix, workers=3):
    """Create only absent immutable objects and verify Google's computed MD5."""
    headers = {'Authorization': 'Bearer ' + token()}
    def send(path):
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() + '.pack' != path.name:
            raise ValueError(f'Invalid pack filename: {path.name}')
        key = prefix.strip('/') + '/' + path.name
        md5 = base64.b64encode(hashlib.md5(data).digest()).decode()
        current = existing_md5(headers, key)
        if current is None:
            url = f'https://storage.googleapis.com/upload/storage/v1/b/{BUCKET}/o?'
            url += parse.urlencode(dict(uploadType='media', name=key, ifGenerationMatch=0))
            req = request.Request(url, data=data, method='POST', headers={
                **headers, 'Content-Type': 'application/octet-stream', 'Content-MD5': md5})
            try:
                with request.urlopen(req, timeout=300) as response:
                    current = json.load(response)['md5Hash']
            except error.HTTPError as exc:
                if exc.code != 412:
                    raise
                current = existing_md5(headers, key)
        if current != md5:
            raise ValueError(f'Cloud pack digest mismatch: {path.name}')
        return key
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(send, sorted(Path(pack_dir).glob('*.pack'))))
