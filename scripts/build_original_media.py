"""Catalog original DS models, textures, animations and scene sidecars from a retail cartridge.

Build with a verified Japanese Rev 1 dump. Existing browser models are references only
after their original geometry/texture fingerprints and embedded GLB images agree.
The original field always identifies the exact unwrapped retail member.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import struct
from urllib.parse import unquote

from PIL import Image
from original_ds_resources import RETAIL_SHA, leaves, open_retail
from original_ds_packs import PackWriter, publish
from original_index_shards import write_shards, publish_shards
from src.translator._3d_convert_all import categorize
from src.translator._3d_export_v2 import geometry_key
from src.translator._3d_pair_textures import _candidates_for_model
from src.translator._3d_render import render
from src.translator.btx0_decode import decode_texture, parse_btx0
from src.translator.nsbmd_to_gltf import _image_has_content, model_to_gltf, parse_bmd0, parse_nitro_dict

SITE = Path(__file__).resolve().parents[1]
MIRROR = SITE.parent / "Tongari boushi translation app claude" / "notes" / "3d_models_v2"
PREFIX = "assets/ds/original-3d"
BASE = "/tongari-boushi-to-oshare-na-mahou-tsukai-archive"
NATIVE = {
    b"BMD0": ("model", "NSBMD"),
    b"BTX0": ("texture", "NSBTX"),
    b"BCA0": ("animation", "NSBCA"),
    b"BTA0": ("animation", "NSBTA"),
    b"BMA0": ("animation", "NSBMA"),
    b"BTP0": ("animation", "NSBTP"),
    b"BVA0": ("animation", "NSBVA"),
}
NITRO_2D = {
    b"RGCN",
    b"RLCN",
    b"RCSN",
    b"RECN",
    b"RNAN",
    b"RTFN",
    b"NFTR",
    b"RCMN",
    b"RNMN",
    b"RLCM",
    b"ABNK",
    b"KBEC",
    b"PMCP",
}
SIDECARS = {"map", "model"}
CATEGORIES = {
    "clothing": "Player avatars",
    "npc": "Townsfolk",
    "uma": "Statues and visitors",
    "item": "Items and furniture",
    "environment": "Environment",
    "shop": "Shops",
    "creature_fish": "Fish",
    "creature_insect": "Insects",
    "meffect": "Magic effects",
    "charmake": "Character creation",
    "title": "Title",
    "magazine": "Magazines",
    "ucc": "Crafting",
    "minigame": "Minigames",
    "other": "Other 3D assets",
}


def qualified(path, member):
    return path + "".join(f"#{i}" for i in member)


def category(path):
    return CATEGORIES.get(categorize("extracted/nds/data/" + path), "Other 3D assets")


def clean_name(value):
    return re.sub(r"[^a-zA-Z0-9_.-]+", "_", value)[:100] or "resource"


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def image_hash(image):
    return hashlib.md5(f"{image.size}".encode() + image.convert("RGBA").tobytes()).hexdigest()[:12]


def pack(writer, data, mime):
    ref = writer.add(data, mime)
    if "sha256" not in ref:
        ref["sha256"] = digest(data)
    return ref


def local_bytes(directory, ref):
    location = unquote(ref["url"].split("/o/", 1)[1].split("?", 1)[0])
    with (directory / location.split("/")[-1]).open("rb") as handle:
        handle.seek(ref["offset"])
        data = handle.read(ref["length"])
    if digest(data) != ref["sha256"]:
        raise ValueError("Local pack range differs from its original digest")
    return data


def is_drawable(btx, texture):
    # DS texture dictionaries may describe a separately bound texture with no image bytes.
    formats = {1: 8, 2: 2, 3: 4, 4: 8, 5: 2, 6: 8, 7: 16}
    if texture.format not in formats:
        return False
    start = btx.tex0_offset
    data_size = struct.unpack_from("<H", btx.raw, start + (0x1C if texture.format == 5 else 0xC))[0] * 8
    return (
        texture.tex_data_offset + texture.width * texture.height * formats[texture.format] // 8 <= data_size
    )


def png(image):
    out = BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def source_label(path, member):
    return Path(path).stem + (" " + ".".join(map(str, member)) if member else "")


def base_record(kind, fmt, path, member, native, label, suffix=""):
    where = qualified(path, member)
    filename = clean_name(where.replace("/", "_").replace("#", "_")) + "." + fmt.lower()
    return {
        "id": f"{kind}:{where}{suffix}",
        "kind": kind,
        "category": category(path),
        "source_container": path,
        "member": list(member),
        "format": fmt,
        "label_en": label,
        "status": "component",
        "original": native,
        "_filename": filename,
    }


class Catalog:
    def __init__(self, directory, index):
        self.directory = directory
        self.packdir = directory / "packs"
        self.native = PackWriter(self.packdir, PREFIX)
        self.textures = PackWriter(self.packdir, PREFIX)
        self.derived = PackWriter(self.packdir, PREFIX)
        self.records = []
        self.corrections = json.loads((SITE / "public/data/3d-binding-corrections.json").read_bytes())[
            "models"
        ]
        pose_manifest = SITE / "public/data/3d-pose-previews.json"
        self.repaired_poses = (
            json.loads(pose_manifest.read_bytes())["models"] if pose_manifest.is_file() else {}
        )
        self.legacy = {}
        for model in index["models"]:
            for source in [model, *model["aliases"]]:
                self.legacy[source["qpath"].removeprefix("extracted/nds/data/")] = model
        self.by_name = defaultdict(list)
        self.texture_map = {}
        self.texture_templates = {}
        self.pixel_refs = {}
        self.pixel_signatures = {}
        self.model_templates = {}
        self.geometry = {}
        self.glb_checked = {}
        self.pack_rows = []
        self.files = {}
        self.notes = Counter()
        self.failures = []
        self.formats = Counter()
        self.model_native = []

    def texture_records(self, data, path, member, native, embedded=False):
        sha = digest(data)
        if sha not in self.texture_templates:
            btx = parse_btx0(data)
            templ = []
            for tex in btx.textures:
                item = {
                    "name": tex.name,
                    "width": tex.width,
                    "height": tex.height,
                    "format": tex.format,
                    "transparent0": tex.color0_transparent,
                }
                if is_drawable(btx, tex):
                    image = decode_texture(btx, tex).convert("RGBA")
                    key = image_hash(image)
                    item.update(pixel=key, empty=image.getbbox() is None, colored=_image_has_content(image))
                    signature = digest(struct.pack("<II", *image.size) + image.tobytes())
                    if self.pixel_signatures.setdefault(key, signature) != signature:
                        raise ValueError("Legacy texture fingerprint collision")
                    if key not in self.pixel_refs:
                        self.pixel_refs[key] = pack(
                            self.textures if not embedded else self.derived, png(image), "image/png"
                        )
                templ.append(item)
            self.texture_templates[sha] = templ
        templ = self.texture_templates[sha]
        for i, tex in enumerate(templ):
            fmt = "NSBMD" if embedded else "NSBTX"
            row = base_record("texture", fmt, path, member, native, tex["name"], f":texture:{i}")
            row.update(width=tex["width"], height=tex["height"], texture_index=i)
            if "pixel" in tex:
                if embedded and not tex["colored"]:
                    row["status_note"] = (
                        "The model carries blank texture data; a separately bound material may supply the visible image."
                    )
                else:
                    row.update(status="preview", preview=self.pixel_refs[tex["pixel"]])
                if tex["empty"]:
                    row["status_note"] = "The original image is fully transparent."
                if not embedded:
                    self.texture_map[(path, member, tex["name"])] = tex
                    self.by_name[tex["name"]].append(
                        {
                            "container": "extracted/nds/data/" + path,
                            "entry_idx": member[0] if member else 0,
                            "lod_idx": member[1] if len(member) > 1 else None,
                            "member": member,
                            "tex": tex,
                        }
                    )
            else:
                row["status_note"] = (
                    "Texture dictionary entry. Image pixels are supplied separately at runtime."
                )
            self.records.append(row)
        return templ

    def animation_records(self, data, path, member, native, fmt):
        blk = struct.unpack_from("<I", data, 16)[0]
        clips = parse_nitro_dict(data, blk + 8)
        if not clips:
            self.records.append(
                base_record("animation", fmt, path, member, native, source_label(path, member))
            )
        for i, clip in enumerate(clips):
            pos = blk + struct.unpack_from("<I", clip.payload)[0]
            frames = struct.unpack_from("<H", data, pos + 4)[0]
            row = base_record("animation", fmt, path, member, native, clip.name, f":clip:{i}")
            row.update(frames=frames, clip_index=i)
            if fmt == "NSBVA":
                tracks = struct.unpack_from("<H", data, pos + 6)[0]
                size = struct.unpack_from("<I", data, pos + 8)[0]
                bits = data[pos + 12 : pos + size]
                if frames and tracks and len(bits) >= (frames * tracks + 7) // 8:
                    w, h = min(frames, 512), min(tracks, 128)
                    mask = Image.new("RGB", (w, h))
                    mask.putdata(
                        [
                            (145, 213, 175) if (bits[k // 8] >> (k % 8)) & 1 else (44, 49, 66)
                            for y in range(h)
                            for x in range(w)
                            for k in [(y * tracks // h) + (x * frames // w) * tracks]
                        ]
                    )
                    row.update(
                        status="preview",
                        preview=pack(self.derived, png(mask), "image/png"),
                        status_note="Visibility timeline. Columns are frames and rows are model nodes.",
                        width=w,
                        height=h,
                    )
            if fmt == "NSBCA" and path == "model/player/anim/mtpc.ofs" and member:
                row["animation_set"] = f"player_set{member[0]:02d}"
                row["animation_clip"] = clip.name
                row["model_id"] = "pmd00_00_00__35cf08d4"
                row["png_path"] = BASE + "/images/3d/clothing/pmd00_00_00__35cf08d4.png"
                row["status"] = "preview"
            self.records.append(row)

    def scan(self, cart):
        with open_retail(cart) as (game, files):
            for path, (start, end) in files.items():
                result = Counter()
                for leaf in leaves(game[start:end]):
                    data, member = leaf.data, tuple(leaf.path)
                    magic = data[:4]
                    if magic in NATIVE:
                        kind, fmt = NATIVE[magic]
                        native = pack(self.native, data, "application/octet-stream")
                        self.formats[fmt] += 1
                        result[kind] += 1
                        if kind == "model":
                            self.model_native.append((path, member, native))
                        elif kind == "texture":
                            self.texture_records(data, path, member, native)
                        else:
                            self.animation_records(data, path, member, native, fmt)
                    elif (
                        path.split("/", 1)[0] in SIDECARS
                        and magic not in NITRO_2D
                        and magic != b"EVSC"
                        and data
                        and not data.startswith(b"dummy")
                    ):
                        tag = (leaf.tag or Path(path).suffix[1:] or "data").strip("\x00")
                        native = pack(self.native, data, "application/octet-stream")
                        row = base_record(
                            "data", clean_name(tag).upper(), path, member, native, source_label(path, member)
                        )
                        self.records.append(row)
                        result["data"] += 1
                    else:
                        result["other"] += 1
                self.files[path] = dict(result)
        self.pack_rows += self.native.finish()
        self.pack_rows += self.textures.finish()

    def existing_textures(self, model):
        result = {}
        for name, (container, entry, lod, expected) in model["sources"].items():
            path = container.removeprefix("extracted/nds/data/")
            member = (entry, lod) if lod is not None else (entry,)
            tex = self.texture_map.get((path, member, name)) or self.texture_map.get((path, (), name))
            if tex and tex["pixel"] == expected:
                result[name] = tex
            else:
                self.notes["legacy_texture_binding_requires_rebuild"] += 1
        return result

    def choose_textures(self, model, path, member, old):
        result = self.existing_textures(old) if old else {}
        for mat in model.materials:
            name = mat.texture_name
            if not name or name in result:
                continue
            source = {
                "category": categorize("extracted/nds/data/" + path),
                "name": model.name,
                "source_container": "extracted/nds/data/" + qualified(path, member),
            }
            candidates = _candidates_for_model(source, self.by_name, name)
            for c in candidates:
                if not c["tex"].get("empty"):
                    result[name] = c["tex"]
                    break
        return result

    @lru_cache(maxsize=512)
    def image_from_hash(self, key):
        return Image.open(BytesIO(local_bytes(self.packdir, self.pixel_refs[key]))).convert("RGBA")

    def compatible_glb(self, old, geom, embedded, sources):
        ident = old["id"]
        embedded_hashes = {t["name"]: t["pixel"] for t in embedded if "pixel" in t and t["colored"]}
        if (
            geom != old["geom"]
            or embedded_hashes != old["embedded"]
            or any(
                name not in sources or sources[name]["pixel"] != ref[3]
                for name, ref in old["sources"].items()
            )
        ):
            return False
        if ident in self.glb_checked:
            return self.glb_checked[ident]
        thumb = SITE / global_thumb(old)
        glb = SITE / "public/3d" / old["category"] / (ident + ".glb")
        expected = dict(embedded_hashes, **{n: sources[n]["pixel"] for n in old["sources"]})
        mirror_glb = MIRROR / old["category"] / glb.name
        mirror_thumb = MIRROR / old["category"] / thumb.name
        valid = (
            thumb.is_file()
            and glb.is_file()
            and mirror_glb.is_file()
            and mirror_thumb.is_file()
            and thumb.read_bytes() == mirror_thumb.read_bytes()
        )
        if valid:
            raw = glb.read_bytes()
            if raw != mirror_glb.read_bytes():
                self.glb_checked[ident] = False
                return False
            try:
                n = struct.unpack_from("<I", raw, 12)[0]
                js = json.loads(raw[20 : 20 + n])
                buf = 20 + n + 8
                for im in js.get("images", []):
                    v = js["bufferViews"][im["bufferView"]]
                    pos = buf + v.get("byteOffset", 0)
                    data = raw[pos : pos + v["byteLength"]]
                    if im["name"] not in expected or encoded_image_hash(data) != expected[im["name"]]:
                        valid = False
                        break
                valid = valid and js["extras"]["tongari"]["model"] == old["name"]
            except (KeyError, IndexError, ValueError, struct.error):
                valid = False
        self.glb_checked[ident] = valid
        return valid

    def model_records(self):
        scratch_glb = self.directory / "render.glb"
        for nth, (path, member, native) in enumerate(self.model_native):
            old = self.legacy.get(qualified(path, member))
            data = local_bytes(self.packdir, native)
            models, tex_data = parsed_model(data)
            if not models:
                row = base_record("model", "NSBMD", path, member, native, source_label(path, member))
                row["status_note"] = "Empty native model dictionary."
                self.records.append(row)
                continue
            if native["sha256"] not in self.geometry:
                self.geometry[native["sha256"]] = geometry_key(models)
            geom = self.geometry[native["sha256"]]
            embedded = (
                self.texture_records(tex_data, path, member, native, True) if tex_data is not None else []
            )
            for i, model in enumerate(models):
                src = self.choose_textures(model, path, member, old)
                row = base_record("model", "NSBMD", path, member, native, model.name, f":model:{i}")
                row.update(model_index=i, bones=len(model.bones), materials=len(model.materials))
                if i == 0 and qualified(path, member) in self.corrections:
                    fixed = self.corrections[qualified(path, member)]
                    row.update(
                        status="preview", model_id=fixed["id"], png_path=BASE + "/" + fixed["thumbnail"]
                    )
                    self.notes["native_binding_model_occurrences"] += 1
                elif (
                    i == 0
                    and old
                    and (
                        (old["id"] in self.repaired_poses and geom == old["geom"])
                        or self.compatible_glb(old, geom, embedded, src)
                    )
                ):
                    row.update(
                        status="preview",
                        model_id=old["id"],
                        png_path=BASE + "/" + global_thumb(old).removeprefix("public/"),
                    )
                    self.notes["verified_legacy_model_occurrences"] += 1
                else:
                    # Same bytes can be bound to different companion textures in different slots.
                    key = (native["sha256"], i, tuple(sorted((n, t["pixel"]) for n, t in src.items())))
                    if key not in self.model_templates:
                        try:
                            tex = {
                                n: (
                                    self.image_from_hash(t["pixel"]),
                                    {
                                        "source": "retail companion",
                                        "format": t["format"],
                                        "width": t["width"],
                                        "height": t["height"],
                                    },
                                )
                                for n, t in src.items()
                            }
                            if tex_data:
                                btx = parse_btx0(tex_data)
                                for nt in btx.textures:
                                    if is_drawable(btx, nt):
                                        img = decode_texture(btx, nt)
                                        if _image_has_content(img):
                                            tex[nt.name] = (
                                                img,
                                                {
                                                    "source": "embedded",
                                                    "format": nt.format,
                                                    "width": nt.width,
                                                    "height": nt.height,
                                                },
                                            )
                            gltf, stats = model_to_gltf(
                                model,
                                tex,
                                str(scratch_glb),
                                include_skin=True,
                                source=qualified(path, member),
                            )
                            thumb = render(gltf, size=192)
                            glb = scratch_glb.read_bytes()
                            if "meshes" not in gltf or not stats.get("triangle_count"):
                                raise ValueError("Native model has no polygon surface.")
                            self.model_templates[key] = {
                                "status": "preview",
                                "model": pack(self.derived, glb, "model/gltf-binary"),
                                "preview": pack(self.derived, png(thumb), "image/png"),
                                "width": 192,
                                "height": 192,
                            }
                        except (ValueError, IndexError, KeyError, ZeroDivisionError, struct.error) as exc:
                            reason = str(exc)
                            self.model_templates[key] = {"status": "component", "status_note": reason}
                            self.failures.append([qualified(path, member), i, model.name, reason])
                    row.update(self.model_templates[key])
                    self.notes["new_model_occurrences"] += 1
                self.records.append(row)
            if nth and nth % 2000 == 0:
                print(f"Models {nth}/{len(self.model_native)}", flush=True)
        scratch_glb.unlink(missing_ok=True)
        self.pack_rows += self.derived.finish()


@lru_cache(maxsize=96)
def parsed_model(data):
    return parse_bmd0(data)


@lru_cache(maxsize=2048)
def encoded_image_hash(payload):
    return image_hash(Image.open(BytesIO(payload)))


def global_thumb(old):
    return f"public/images/3d/{old['category']}/{old['id']}.png"


def generate(rom, directory, publish_files):
    directory.mkdir(exist_ok=True, parents=True)
    if not (MIRROR / "_INDEX_v2.json").is_file():
        raise ValueError("Missing existing model export index")
    cat = Catalog(directory, json.loads((MIRROR / "_INDEX_v2.json").read_bytes()))
    cat.scan(rom)
    print("Native members", dict(cat.formats), "records so far", len(cat.records), flush=True)
    cat.model_records()
    data = cat.records
    for row in data:
        row["original"] = {**row["original"], "filename": row.pop("_filename")}
    from original_model_motion import enrich, label_pose_previews

    cat.notes.update(enrich(data, directory, PREFIX, SITE))
    poses = label_pose_previews(data, directory, SITE)
    from original_submodel_poses import recover

    recovered_poses = recover(data, directory, PREFIX)
    prefix = PREFIX + "/index"
    shards = write_shards(data, directory / "index", prefix)
    cats = Counter(r["category"] for r in data)
    kinds = Counter(r["kind"] for r in data)
    index = {
        "schema": 1,
        "source": {"romSha256": RETAIL_SHA, "revision": "Japanese Rev 1"},
        "rest_pose": poses,
        "submodel_poses": recovered_poses,
        "categories": [{"id": k, "label": k, "count": v} for k, v in sorted(cats.items())],
        "source_members": dict(cat.formats),
        "kinds": dict(kinds),
        "count": len(data),
        "shards": shards,
        "motion": {
            k: v
            for k, v in cat.notes.items()
            if k in ("paired_native_motion", "playable_existing_player", "static_bind_pose")
        },
        "formats": sorted({r["format"] for r in data}),
        "preview_count": sum(s["preview_count"] for s in shards),
        "coverageUrl": BASE + "/data/original-media-coverage.json",
    }
    (directory / "original-media.json").write_text(
        json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
    )
    report = {
        "counts": dict(cat.formats),
        "kinds": dict(kinds),
        "notes": cat.notes,
        "native_unique": len(cat.native.seen),
        "pack_count": len(cat.pack_rows),
        "model_export_diagnostics": cat.failures,
        "containers": cat.files,
    }
    (directory / "coverage.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    print("Finished", kinds, "coverage", cat.notes, "new model diagnostics", len(cat.failures), flush=True)
    from verify_original_media import verify

    verify(rom, directory, directory / "original-media.json", directory / "index")
    if publish_files:
        publish(cat.packdir, PREFIX)
        publish_shards(directory / "index", prefix)
        shutil.copyfile(
            directory / "original-media-coverage.json", SITE / "public/data/original-media-coverage.json"
        )
        shutil.copyfile(directory / "original-media.json", SITE / "public/data/original-media.json")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("rom", type=Path)
    ap.add_argument("work", type=Path)
    ap.add_argument("--publish", action="store_true")
    args = ap.parse_args()
    generate(args.rom, args.work, args.publish)
