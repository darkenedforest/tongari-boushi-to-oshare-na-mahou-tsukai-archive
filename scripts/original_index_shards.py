"""Create gzip-encoded, immutable JSON pages for the original DS media archive."""

import base64
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import secrets
from urllib import error, request

from original_ds_packs import media_url
from upload_patches import BUCKET, existing_md5, token


def write_shards(records, directory, prefix, chunk_size=500):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    groups = defaultdict(list)
    for record in records:
        visible = record.get("status") == "preview" or bool(
            record.get("preview") or record.get("png_path") or record.get("audio_path")
        )
        groups[(record["kind"], record["category"], not visible)].append(record)
    pages = []
    # Homogeneous pages keep native-only dictionary records out of preview-only requests.
    for (kind, category, component), items in sorted(groups.items()):
        items.sort(key=lambda r: (r["source_container"], r["member"], r["id"]))
        batch = []
        encoded = []
        encoded_bytes = len(b'{"records":[]}')

        def emit():
            raw = b'{"records":[' + b",".join(encoded) + b"]}"
            data = gzip.compress(raw, compresslevel=6, mtime=0)
            name = hashlib.sha256(data).hexdigest() + ".json.gz"
            path = directory / name
            if not path.exists():
                path.write_bytes(data)
            pages.append(
                {
                    "url": media_url(f"{prefix}/{name}"),
                    "count": len(batch),
                    "kind": kind,
                    "category": category,
                    "label": category,
                    "status": "component" if component else "preview",
                    "preview_count": 0 if component else len(batch),
                    "source_first": batch[0]["source_container"],
                    "source_last": batch[-1]["source_container"],
                    "formats": sorted({r["format"] for r in batch}),
                }
            )

        for record in items:
            row = json.dumps(record, ensure_ascii=False, separators=(",", ":")).encode()
            if batch and (len(batch) >= chunk_size or encoded_bytes + len(row) + 1 > 2 << 20):
                emit()
                batch.clear()
                encoded.clear()
                encoded_bytes = len(b'{"records":[]}')
            batch.append(record)
            encoded.append(row)
            encoded_bytes += len(row) + 1
        if batch:
            emit()
    return pages


def publish_shards(directory, prefix, workers=4):
    headers = {"Authorization": "Bearer " + token()}

    def upload(path):
        data = path.read_bytes()
        if path.name != hashlib.sha256(data).hexdigest() + ".json.gz":
            raise ValueError(f"Unexpected catalog page hash: {path.name}")
        md5 = base64.b64encode(hashlib.md5(data).digest()).decode()
        key = f"{prefix}/{path.name}"
        previous = existing_md5(headers, key)
        if previous is None:
            boundary = secrets.token_hex(16)
            meta = json.dumps(
                {
                    "name": key,
                    "contentType": "application/json; charset=utf-8",
                    "contentEncoding": "gzip",
                    "cacheControl": "public, max-age=31536000, immutable",
                    "md5Hash": md5,
                }
            ).encode()
            body = (
                f"--{boundary}\r\nContent-Type: application/json; charset=utf-8\r\n\r\n".encode()
                + meta
                + f"\r\n--{boundary}\r\nContent-Type: application/json; charset=utf-8\r\n\r\n".encode()
                + data
                + f"\r\n--{boundary}--\r\n".encode()
            )
            url = f"https://storage.googleapis.com/upload/storage/v1/b/{BUCKET}/o?uploadType=multipart&ifGenerationMatch=0"
            req = request.Request(
                url,
                method="POST",
                data=body,
                headers={**headers, "Content-Type": f"multipart/related; boundary={boundary}"},
            )
            try:
                with request.urlopen(req, timeout=100) as response:
                    previous = json.load(response)["md5Hash"]
            except error.HTTPError as exc:
                if exc.code != 412:
                    raise
                previous = existing_md5(headers, key)
        if previous != md5:
            raise ValueError(f"Remote catalog checksum mismatch: {key}")
        return key

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(upload, sorted(Path(directory).glob("*.json.gz"))))
