"""Verify clean DS media catalog coverage, packed extents and legacy retail texture previews."""

import argparse
from collections import Counter
from contextlib import ExitStack
import gzip
import hashlib
from io import BytesIO
import json
import mmap
from pathlib import Path
from urllib.parse import unquote

from PIL import Image
from original_ds_resources import open_retail, leaves
from build_original_media import BASE, MIRROR, NATIVE, NITRO_2D, SITE, digest


def page_name(url):
    return unquote(url.split("/o/", 1)[1].split("?", 1)[0]).split("/")[-1]


def verify(rom, work, root, shard_dir):
    index = json.loads(root.read_bytes())
    old_textures = json.loads((MIRROR / "_TEXTURES_v2.json").read_bytes())["textures"]
    legacy = {}
    for item in old_textures:
        path = item["container"].removeprefix("extracted/nds/data/")
        member = (item["entry"], item["lod"]) if item["lod"] is not None else (item["entry"],)
        legacy[(path, member, item["name"])] = item
    old_ok = set()
    legacy_pngs = {}
    previews = {}
    missing_old = []
    extents = set()
    seen_ids = set()
    check_source = {}
    new_counts = Counter()
    kinds = Counter()
    total = 0
    previews_count = 0
    categories = Counter()
    model_kinds = Counter()
    with ExitStack() as files:
        packs = {}
        for file in (work / "packs").glob("*.pack"):
            stream = files.enter_context(file.open("rb"))
            data = files.enter_context(mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ))
            assert hashlib.sha256(data).hexdigest() == file.stem
            packs[file.name] = data

        def payload(ref):
            key = page_name(ref["url"])
            p = packs[key]
            o, n = ref["offset"], ref["length"]
            assert 0 <= o < o + n <= len(p)
            return p[o : o + n]

        for shard in index["shards"]:
            filename = page_name(shard["url"])
            data = (shard_dir / filename).read_bytes()
            assert hashlib.sha256(data).hexdigest() + ".json.gz" == filename
            page = json.loads(gzip.decompress(data))["records"]
            assert len(page) == shard["count"]
            if "preview_count" in shard:
                assert shard["preview_count"] in (0, len(page))
            previews_count += shard.get("preview_count", 0)
            for row in page:
                total += 1
                assert row["id"] not in seen_ids, row["id"]
                seen_ids.add(row["id"])
                kinds[row["kind"]] += 1
                categories[row["category"]] += 1
                for field in ("original", "model", "preview", "animation"):
                    ref = row.get(field)
                    if not ref:
                        continue
                    ident = (ref["url"], ref["offset"], ref["length"])
                    if ident not in extents:
                        assert digest(payload(ref)) == ref["sha256"]
                        extents.add(ident)
                path = row["source_container"]
                member = tuple(row["member"])
                bank = (path, member)
                sha = row["original"]["sha256"]
                assert check_source.setdefault(bank, sha) == sha
                if row["kind"] == "model":
                    model_kinds[
                        "viewer" if row.get("model_id") else "glb" if row.get("model") else "native"
                    ] += 1
                    if row.get("png_path"):
                        assert (SITE / "public" / row["png_path"].removeprefix(BASE + "/")).is_file()
                if row["kind"] == "texture" and row["format"] == "NSBTX" and row.get("preview"):
                    key = (path, member or (0,), row["label_en"])
                    previous = legacy.get(key)
                    if previous:
                        ref = row["preview"]
                        if ref["sha256"] not in previews:
                            im = Image.open(BytesIO(payload(ref))).convert("RGBA")
                            previews[ref["sha256"]] = hashlib.md5(im.tobytes()).hexdigest()[:12]
                        expected = previews[ref["sha256"]]
                        legacy_path = previous["png"].split("/textures/", 1)[1]
                        if legacy_path not in legacy_pngs:
                            old = Image.open(SITE / "public/3d-tex" / legacy_path).convert("RGBA")
                            legacy_pngs[legacy_path] = hashlib.md5(old.tobytes()).hexdigest()[:12]
                        if previous["pixels"] != expected or legacy_pngs[legacy_path] != expected:
                            missing_old.append((path, member, row["label_en"], legacy_path))
                        old_ok.add(key)
        assert total == index["count"] == len(seen_ids) and dict(kinds) == index["kinds"]
        # Verify the represented source occurrences directly against the clean file
        # system, including original aliases even when they share a remote byte range.
        coverage = []
        unseen = set(check_source)
        with open_retail(rom) as (cart, archive):
            for path, (a, b) in archive.items():
                counts = Counter()
                for leaf in leaves(cart[a:b]):
                    bts = leaf.data
                    key = (path, tuple(leaf.path))
                    magic = bts[:4]
                    if key in check_source:
                        assert digest(bts) == check_source[key], key
                        unseen.discard(key)
                    if magic in NATIVE:
                        kind, fmt = NATIVE[magic]
                        assert key in check_source, (path, key, fmt)
                        new_counts[fmt] += 1
                        counts[kind] += 1
                    elif magic in NITRO_2D:
                        counts["2d"] += 1
                    elif magic == b"SDAT":
                        counts["audio"] += 1
                    elif key in check_source:
                        counts["sidecar"] += 1
                    elif bts.startswith(b"dummy"):
                        counts["placeholder"] += 1
                    elif path.startswith(("message/", "onemsg/", "talk/", "talkstart/")):
                        counts["dialogue"] += 1
                    elif magic == b"EVSC" or path.startswith("script/"):
                        counts["event"] += 1
                    elif path.startswith("dwc/"):
                        counts["program"] += 1
                    else:
                        counts["other"] += 1
                coverage.append({"path": path, "bytes": b - a, "members": dict(counts)})
        assert not unseen, list(unseen)[:5]
    assert dict(new_counts) == index["source_members"]
    result = {
        "catalog_rows": total,
        "native_members": new_counts,
        "media_kinds": kinds,
        "model_views": model_kinds,
        "hashed_unique_extents": len(extents),
        "hashed_source_occurrences": len(check_source),
        "retail_texture_records_checked": len(old_ok),
        "unique_legacy_texture_images": len(legacy_pngs),
        "legacy_texture_differences": missing_old,
        "legacy_texture_records_unmatched": list(set(legacy) - old_ok),
        "preview_rows": previews_count,
        "shards": len(index["shards"]),
    }
    (work / "verified-media-report.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    cov = {
        "source": index["source"],
        "named_files": len(coverage),
        "media_source_occurrences": dict(new_counts),
        "catalog_entries": dict(kinds),
        "areas": {
            "original_2d": BASE + "/assets/",
            "original_media": BASE + "/assets/",
            "sound": BASE + "/assets/",
            "text": BASE + "/translation/",
            "technical": BASE + "/field-guide/how-the-game-works/overlay-knowledgebase/",
        },
        "files": coverage,
    }
    (work / "original-media-coverage.json").write_text(
        json.dumps(cov, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf8"
    )
    print(
        json.dumps(
            {
                **result,
                "legacy_texture_differences": len(missing_old),
                "legacy_texture_records_unmatched": len(set(legacy) - old_ok),
            },
            indent=2,
        )
    )
    if missing_old or set(legacy) - old_ok:
        raise ValueError("Review legacy texture differences before publishing")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("rom", type=Path)
    ap.add_argument("work", type=Path)
    ap.add_argument("--index", type=Path)
    ap.add_argument("--shards", type=Path)
    args = ap.parse_args()
    verify(
        args.rom,
        args.work,
        args.index or args.work / "original-media.json",
        args.shards or args.work / "index",
    )
