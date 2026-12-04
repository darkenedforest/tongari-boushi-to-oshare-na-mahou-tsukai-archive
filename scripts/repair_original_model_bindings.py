"""Replace filename-matched defaults with the model's own native item or resident banks.

The retail functions select the stored item index in room/shop and its T-prefixed
companion. Resident ID ranges select one body bank and expression row zero from
the matching face family. A transparent native texture is a valid binding.
"""

import argparse
from collections import Counter, defaultdict
from copy import copy
from functools import lru_cache
from io import BytesIO
import hashlib
import json
from pathlib import Path
import struct

from PIL import Image
from original_ds_resources import open_retail, leaves
from src.archive import lzs, reso
from src.translator.btx0_decode import decode_texture, parse_btx0
from src.translator.nsbmd_to_gltf import model_to_gltf, parse_bmd0, parse_nitro_dict
from src.translator._3d_render import render
from build_3d_assets import pool_key

SITE = Path(__file__).resolve().parents[1]
MIRROR = SITE.parent / "Tongari boushi translation app claude" / "notes/3d_models_v2"
FAMILIES = {
    "model/npc/model/npc.ofs": ("model/npc/tex/def/tnpc.ofs", "model/npc/tex/face/tfnpc.ofs"),
    "model/npc/model/npccmn.ofs": ("model/npc/tex/def/tnpccmn.ofs", "model/npc/tex/face/tfnpccmn.ofs"),
    "model/npc/model/npcguest.ofs": ("model/npc/tex/def/tnpcguest.ofs", "model/npc/tex/face/tfnpcguest.ofs"),
    "model/uma/model/uma.ofs": ("model/uma/tex/def/tuma.ofs", "model/uma/tex/face/tfuma.ofs"),
    "model/item/room.ofs": ("model/item/Troom.ofs",),
    "model/item/shop.ofs": ("model/item/Tshop.ofs",),
}
ROOT_PREFIX = "extracted/nds/data/"


def pix(image):
    return hashlib.md5(str(image.size).encode() + image.convert("RGBA").tobytes()).hexdigest()[:12]


def original_path(qpath):
    return qpath.removeprefix(ROOT_PREFIX)


class Resources:
    def __init__(self, rom, files):
        self.rom = rom
        self.files = files

    @lru_cache(maxsize=24)
    def container(self, path):
        a, b = self.files[path]
        value = self.rom[a:b]
        if lzs.is_lzs(value):
            value = lzs.decompress(value)
        return value, reso.parse(value)

    def row(self, path, n):
        raw, entries = self.container(path)
        if n >= len(entries):
            return b""
        e = entries[n]
        value = raw[e.data_offset : e.data_offset + e.length]
        return lzs.decompress(value) if lzs.is_lzs(value) else value

    def model(self, path, member):
        buf = self.row(path, member[0])
        for i in member[1:]:
            e = reso.parse(buf)[i]
            buf = buf[e.data_offset : e.data_offset + e.length]
            if lzs.is_lzs(buf):
                buf = lzs.decompress(buf)
        return parse_bmd0(buf)

    @lru_cache(maxsize=32)
    def bank(self, path, first, face):
        value = self.row(path, first)
        result = {}
        if not value:
            return result
        for leaf in leaves(value):
            if leaf.data[:4] != b"BTX0":
                continue
            # Other face rows are live expressions, not alternative default identities.
            if face and leaf.path and leaf.path[0] != 0:
                continue
            btx = parse_btx0(leaf.data)
            # A one-palette Nitro dictionary uses a four-byte entry even though its
            # names section begins at offset 8. Read names from the declared stride.
            section = btx.tex0_offset
            pd = struct.unpack_from("<I", btx.raw, section + 0x34)[0]
            palette_names = [p.name for p in parse_nitro_dict(btx.raw, section + pd)]
            for t in btx.textures:
                result.setdefault(t.name, (btx, t, palette_names, (first, *leaf.path)))
        return result


def correct_texture(banks, material):
    for path, bank in banks:
        if material.texture_name not in bank:
            continue
        btx, t, names, member = bank[material.texture_name]
        t = copy(t)
        pal = None
        if t.format != 7:
            matches = [i for i, k in enumerate(names) if k == material.palette_name]
            if len(matches) == 1:
                t.palette_index = matches[0]
            elif len(names) == 1:
                t.palette_index = 0
            if t.palette_index is None:
                return None
            pal = names[t.palette_index]
        img = decode_texture(btx, t).convert("RGBA")
        return img, dict(
            texture=t.name,
            container=path,
            member=list(member),
            palette=pal,
            width=t.width,
            height=t.height,
            format=t.format,
            pixels=pix(img),
        )
    return None


def encoded_images(raw):
    n = struct.unpack_from("<I", raw, 12)[0]
    js = json.loads(raw[20 : n + 20])
    base = n + 28
    images = {}
    for record in js.get("images", []):
        view = js["bufferViews"][record["bufferView"]]
        a = base + view.get("byteOffset", 0)
        img = Image.open(BytesIO(raw[a : a + view["byteLength"]])).convert("RGBA")
        images[record["name"]] = img
    return images


def main(rom):
    legacy = json.loads((MIRROR / "_INDEX_v2.json").read_bytes())["models"]
    main_path = SITE / "public/data/3d-manifest.json"
    tex_path = SITE / "public/data/3d-textures.json"
    manifest = json.loads(main_path.read_bytes())
    texture_manifest = json.loads(tex_path.read_bytes())
    legacy_file = SITE / "public/data/3d-binding-corrections.json"
    # A rerun starts from original historical representatives, retaining only
    # unrelated additions to the main manifest.
    representatives = {m["id"]: m for m in manifest["models"] if not m["id"].startswith("native-")}
    pools = texture_manifest["pools"]
    pool_map = {p["key"]: i for i, p in enumerate(pools)}
    corrections = {}
    diagnostics = []
    counts = Counter()
    additional = {}
    with open_retail(rom) as (game, files):
        reader = Resources(game, files)
        for old in legacy:
            targets = []
            for r in [old, *old["aliases"]]:
                qpath = original_path(r["qpath"])
                path, *members = qpath.split("#")
                if path in FAMILIES and members:
                    targets.append((qpath, path, tuple(map(int, members))))
            if not targets:
                continue
            ident = old["id"]
            cat = old["category"]
            base = representatives[ident]
            historical_glb = MIRROR / cat / (ident + ".glb")
            previous_images = encoded_images(historical_glb.read_bytes())
            variants = {}
            for qpath, path, member in targets:
                models, embedded = reader.model(path, member)
                if not models:
                    continue
                model = models[0]
                banks = [(p, reader.bank(p, member[0], "/face/" in p)) for p in FAMILIES[path]]
                info = {}
                textures = {}
                unbound = set()
                conflict = set()
                for mat in model.materials:
                    name = mat.texture_name
                    if not name:
                        continue
                    result = correct_texture(banks, mat)
                    if result:
                        img, row = result
                        if name in info and info[name]["pixels"] != row["pixels"]:
                            conflict.add(name)
                        info[name] = row
                        textures[name] = img
                    elif name in old.get("embedded", {}) and name in previous_images:
                        textures[name] = previous_images[name]
                    else:
                        unbound.add(name)
                # A shared table may legitimately omit runtime-only material switches.
                # An incomplete matched family has a deliberate untextured material.
                # Mark it explicitly instead of borrowing a different resident or item.
                if conflict:
                    diagnostics.append({"source": qpath, "multiple_palettes": sorted(conflict)})
                    continue
                old_pix = {k: pix(v) for k, v in previous_images.items()}
                new_pix = {k: pix(v) for k, v in textures.items()}
                wrong = old_pix != new_pix
                source_mismatch = any(
                    old.get("sources", {}).get(name, [None, None, None])[0:3]
                    != [
                        ROOT_PREFIX + row["container"],
                        row["member"][0],
                        row["member"][1] if len(row["member"]) > 1 else None,
                    ]
                    for name, row in info.items()
                )
                if not wrong and not source_mismatch:
                    continue
                main_source = qpath == original_path(old["qpath"])
                fingerprint = hashlib.sha256(json.dumps(sorted(new_pix.items())).encode()).hexdigest()[:12]
                new_id = ident if main_source else variants.get(fingerprint)
                if new_id is None:
                    primary = corrections.get(original_path(old["qpath"]))
                    if not wrong and (not primary or not primary["replaced"]):
                        new_id = ident
                    else:
                        new_id = "native-" + ident + "-" + fingerprint
                variants[fingerprint] = new_id
                must_output = wrong or new_id != ident
                glb = SITE / "public/3d" / cat / (new_id + ".glb")
                thumb = SITE / "public/images/3d" / cat / (new_id + ".png")
                if must_output:
                    args = {
                        k: (
                            v,
                            {
                                "source": info[k]["container"] if k in info else "embedded",
                                "entry": info[k]["member"][0] if k in info else None,
                                "lod": info[k]["member"][1]
                                if k in info and len(info[k]["member"]) > 1
                                else None,
                                "format": info.get(k, {}).get("format", 0),
                                "width": v.width,
                                "height": v.height,
                            },
                        )
                        for k, v in textures.items()
                    }
                    g, stats = model_to_gltf(
                        model, args, str(glb), include_skin=True, source=ROOT_PREFIX + qpath
                    )
                    render(g, size=192).quantize(colors=255, method=2).save(thumb, optimize=True)
                    baked = {k: pix(v) for k, v in encoded_images(glb.read_bytes()).items()}
                    assert baked == {k: v for k, v in new_pix.items() if k in baked}
                    counts["replaced_or_split_views"] += 1
                    if new_id != ident:
                        rec = dict(
                            base,
                            id=new_id,
                            n=model.name,
                            al=0,
                            kb=round(glb.stat().st_size / 1024),
                            tx=len(baked),
                        )
                        rec.pop("an", None)
                        additional[new_id] = rec
                    else:
                        base.update(kb=round(glb.stat().st_size / 1024), tx=len(baked))
                bound = []
                for m in model.materials:
                    name = m.texture_name
                    if not name:
                        continue
                    val = info.get(name)
                    pool_index = None
                    entry = None
                    lod = None
                    if val:
                        entry = val["member"][0]
                        lod = val["member"][1] if len(val["member"]) > 1 else None
                        key = pool_key(ROOT_PREFIX + val["container"], name, entry)
                        # The historic blacklist skipped transparent textures. Keep
                        # a content-addressed canonical alternative for the exact default.
                        if key not in pool_map:
                            pool_map[key] = len(pools)
                            pools.append({"key": key, "items": []})
                        pool_index = pool_map[key]
                        opts = pools[pool_index]["items"]
                        match = next((x for x in opts if x["e"] == entry and x.get("l") == lod), None)
                        verified = False
                        if match:
                            fn = SITE / "public/3d-tex" / match["f"]
                            verified = fn.exists() and pix(Image.open(fn)) == val["pixels"]
                        if not verified:
                            rel = "original/" + val["pixels"] + ".png"
                            f = SITE / "public/3d-tex" / rel
                            f.parent.mkdir(exist_ok=True)
                            if not f.exists():
                                textures[name].save(f)
                            item = {"e": entry, "l": lod, "w": val["width"], "h": val["height"], "f": rel}
                            if match:
                                match.update(item)
                            else:
                                opts.append(item)
                    im = textures.get(name)
                    bound.append(
                        {
                            "m": m.name,
                            "t": name,
                            "w": im.width if im else 0,
                            "h": im.height if im else 0,
                            "x": int(im is not None),
                            "e": entry,
                            "l": lod,
                            "p": pool_index,
                        }
                    )
                texture_manifest["slots"][new_id] = bound
                corrections[qpath] = {
                    "id": new_id,
                    "thumbnail": f"images/3d/{cat}/{new_id}.png",
                    "verified": not unbound,
                    "materials": list(info.values()),
                    "unbound": sorted(unbound),
                    "replaced": must_output,
                }
            if len(corrections) and len(corrections) % 500 == 0:
                print("checked", len(corrections), flush=True)
    if additional:
        bycat = defaultdict(list)
        for m in [*representatives.values(), *additional.values()]:
            bycat[m["c"]].append(m)
        manifest["models"] = [
            m for c in manifest["categories"] for m in sorted(bycat[c["id"]], key=lambda x: x["n"])
        ]
        manifest["model_count"] = len(manifest["models"])
        for c in manifest["categories"]:
            c["count"] = len(bycat[c["id"]])
    manifest["version"] = (
        "native-materials-"
        + hashlib.sha256(json.dumps(corrections, sort_keys=True).encode()).hexdigest()[:12]
    )
    texture_manifest["version"] = manifest["version"]
    for path, data in [
        (main_path, manifest),
        (tex_path, texture_manifest),
        (legacy_file, {"models": corrections, "diagnostics": diagnostics}),
    ]:
        path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf8")
    print(
        "Corrections",
        len(corrections),
        dict(counts),
        "new IDs",
        len(additional),
        "palette conflicts",
        len(diagnostics),
        flush=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("rom", type=Path)
    args = p.parse_args()
    main(args.rom)
