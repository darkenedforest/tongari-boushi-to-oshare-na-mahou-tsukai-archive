"""Attach original motion to a verified compatible model, and apply corrected retail bindings."""

from collections import Counter, defaultdict
from functools import lru_cache
import hashlib
import json
from pathlib import Path
from original_ds_resources import TRANSLATION  # Registers the existing original-format decoders.
from original_ds_packs import PackWriter
from src.translator.nsbca_decode import parse_bca0
from src.translator._3d_animations_v2 import set_glb
from src.translator.nsbmd_to_gltf import parse_bmd0


def enrich(records, directory, prefix, site):
    from build_original_media import BASE, local_bytes, pack, qualified

    packdir = directory / "packs"
    new = PackWriter(packdir, prefix)
    lookup = json.loads((site / "public/data/3d-binding-corrections.json").read_bytes())["models"]
    groups = defaultdict(list)
    outer_groups = defaultdict(list)
    models_by_key = {}
    stats = Counter()
    cache = {}
    model_manifest = json.loads((site / "public/data/3d-manifest.json").read_bytes())
    player_sets = {s["id"]: set(s["clips"]) for s in model_manifest["anim_sets"]}
    refs = {}
    for row in records:
        if row["kind"] != "model":
            continue
        q = qualified(row["source_container"], row["member"])
        if not row["model_index"] and q in lookup:
            fixed = lookup[q]
            row["model_id"] = fixed["id"]
            row["png_path"] = BASE + "/" + fixed["thumbnail"]
            row["status"] = "preview"
            row.pop("model", None)
            row.pop("preview", None)
            if not fixed["verified"]:
                row["status_note"] = "Unbound native materials are shown without a texture."
            stats["models_with_binding_provenance"] += 1
        parent = (row["source_container"], tuple(row["member"][:-1]))
        if row["status"] == "preview":
            groups[parent].append(row)
            if row["member"]:
                outer_groups[(row["source_container"], row["member"][0])].append(row)
            models_by_key[(q, row["model_index"])] = row
        refs[row["original"]["sha256"]] = row["original"]

    @lru_cache(maxsize=72)
    def model_data(sha):
        return parse_bmd0(local_bytes(packdir, refs[sha]))[0]

    @lru_cache(maxsize=48)
    def motions(sha):
        return parse_bca0(local_bytes(packdir, refs[sha])).animations

    filepath = directory / "motion.glb"
    for i, row in enumerate(records):
        if row["kind"] != "animation":
            continue
        if row["format"] != "NSBCA":
            if row.get("animation_set"):
                for k in ("model_id", "animation_set", "animation_clip", "png_path"):
                    row.pop(k, None)
                row["status"] = "component"
            continue
        if "matched_model" in row:
            stats["paired_native_motion" if "animation" in row else "static_bind_pose"] += 1
            continue
        label = row["label_en"]
        if row.get("animation_set"):
            if label in player_sets.get(row["animation_set"], ()):
                stats["playable_existing_player"] += 1
                continue
            for k in ("model_id", "animation_set", "animation_clip", "png_path"):
                row.pop(k, None)
            row["status"] = "component"
            stats["player_not_in_prior_set"] += 1
        member = row["member"]
        path = row["source_container"]
        parent = (path, tuple(member[:-1]))
        choices = groups.get(parent, []) if len(member) >= 2 else []
        # The separate player/visitor motion banks select their model by entry.
        expression_bank = path in ("model/player/anim/mtpc.ofs", "model/uma/anim/mtuma.ofs")
        if expression_bank and member:
            meshpath = (
                "model/player/model/pc.ofs" if path.startswith("model/player/") else "model/uma/model/uma.ofs"
            )
            rig = models_by_key.get(
                (qualified(meshpath, [0 if path.startswith("model/player/") else member[0]]), 0)
            )
            if rig:
                choices = [rig]
        if not choices and member:
            # Deeper nested map groups can share a model only if the animation
            # dictionary names the same model. Never guess among stage props.
            choices = [r for r in outer_groups.get((path, member[0]), []) if r["label_en"] == label]
        if not choices:
            continue
        sha = row["original"]["sha256"]
        refs[sha] = row["original"]
        try:
            curves = motions(sha)
            anim = next((a for a in curves if a.name == label), None)
            if anim is None:
                continue
            # The native joint record targets explicit indices. A partial
            # track animates those joints while later joints keep their bind pose.
            bound = max((t.index for t in anim.bones), default=-1) + 1
            if not bound:
                continue
            same_rig = [c for c in choices if c["bones"] >= bound]
            named = [c for c in same_rig if c["label_en"] == label]
            if len(named) == 1:
                matched = named[0]
            elif len(choices) == 1 and len(same_rig) == 1:
                matched = same_rig[0]
            else:
                continue
            key = (sha, row["clip_index"], matched["original"]["sha256"], matched["model_index"])
            if key not in cache:
                models = model_data(matched["original"]["sha256"])
                model = models[matched["model_index"]]
                gltf = set_glb(model, [(label, anim)], str(filepath))
                if gltf["animations"]:
                    cache[key] = pack(new, filepath.read_bytes(), "model/gltf-binary")
                else:
                    cache[key] = None
            for attr in ("model", "model_id", "png_path", "preview", "width", "height"):
                if attr in matched:
                    row[attr] = matched[attr]
            row["status"] = "preview"
            row["matched_model"] = matched["id"]
            if cache[key]:
                row["animation"] = cache[key]
                row["animation_clip"] = label
                row["status_note"] = "Preview uses an original companion mesh with compatible joint indices."
                stats["paired_native_motion"] += 1
            else:
                row["status_note"] = "The sampled native motion holds the modelÃ¢â‚¬â„¢s bind pose."
                stats["static_bind_pose"] += 1
        except (IndexError, KeyError, ValueError, ArithmeticError, BufferError):
            stats["clip_decode_errors"] += 1
            row["status_note"] = "Native animation available for download."
    filepath.unlink(missing_ok=True)
    new.finish()
    return stats


def label_pose_previews(records, directory, site):
    """Keep genuinely empty original texture defaults out of visual browsing."""
    from PIL import Image
    from io import BytesIO
    from build_original_media import local_bytes

    pose_file = site / "public/data/3d-pose-previews.json"
    poses = json.loads(pose_file.read_bytes())["models"] if pose_file.exists() else {}
    stats = Counter()
    pixels = {}
    for row in records:
        if row["kind"] not in ("model", "animation"):
            continue
        pose = poses.get(row.get("model_id"))
        if pose:
            status = pose["status"]
            if status in ("transparent_material", "hidden_rest_pose"):
                row["status"] = "component"
                row.pop("preview", None)
                row.pop("png_path", None)
                row["status_note"] = (
                    "The original material is transparent."
                    if status == "transparent_material"
                    else "The original rest pose has no visible surface."
                )
            elif status == "native_shape":
                row["status_note"] = "Thumbnail shows an original local model shape."
            elif status == "native_motion" and row["kind"] == "model":
                row["status_note"] = (
                    f"Thumbnail shows frame {pose['frame']} of the native {pose['clip']} motion."
                )
            stats[status] += 1
        elif row.get("model") and row.get("preview"):
            ref = row["preview"]
            key = ref["sha256"]
            if key not in pixels:
                img = Image.open(BytesIO(local_bytes(directory / "packs", ref))).convert("RGBA")
                pixels[key] = img.getchannel("A").getbbox() is not None
            if not pixels[key]:
                row["status_note"] = (
                    "The exported original rest pose has no visible thumbnail; the native model is available."
                )
                row["status"] = "component"
                row.pop("preview", None)
                stats["hidden_new_rest_pose"] += 1
    return stats
