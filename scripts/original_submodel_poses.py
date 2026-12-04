"""Recover original rigid vertex coordinates for newly extracted zero-rest submodels."""

from collections import Counter, defaultdict
from copy import deepcopy
from io import BytesIO
import hashlib
import json
import struct

import numpy as np
from PIL import Image
from original_ds_resources import TRANSLATION
from original_ds_packs import PackWriter
from restore_original_model_motion import restore_vertices, glb, encode, add_motion
from src.translator._3d_render import render, read_accessor
from src.translator._3d_animations_v2 import bind_of, world_matrices, _mat3_to_quat
from src.translator.nsbca_decode import parse_bca0, pose_at
from src.translator.nsbmd_to_gltf import parse_bmd0


def posed_positions(doc, binary, model, anim, frame):
    bind = bind_of(model)
    pose = [
        dict(t=b.translation, q=_mat3_to_quat(b.rotation_3x3) if b.rotation_3x3 else (0, 0, 0, 1), s=b.scale)
        for b in model.bones
    ]
    for track, value in zip(anim.bones, pose_at(anim, frame, bind)):
        pose[track.index] = value
    worlds = world_matrices(model, pose)
    result = bytearray(binary)
    for prim in doc["meshes"][0]["primitives"]:
        attrs = prim["attributes"]
        acc = doc["accessors"][attrs["POSITION"]]
        view = doc["bufferViews"][acc["bufferView"]]
        off = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
        vertices = read_accessor(doc, binary, attrs["POSITION"]).copy()
        joints = read_accessor(doc, binary, attrs["JOINTS_0"])[:, 0]
        for joint in np.unique(joints):
            select = joints == joint
            xyz = vertices[select]
            vertices[select] = (worlds[int(joint)][:3, :3] @ xyz.T).T + worlds[int(joint)][:3, 3]
        result[off : off + 12 * len(vertices)] = vertices.astype("<f4").tobytes()
    return result


def visible(doc, raw):
    for yaw, pitch in [(25, -12), (0, -25), (80, -10), (125, 50)]:
        image = render(dict(doc, _bin=raw), size=192, yaw_deg=yaw, pitch_deg=pitch)
        box = image.getchannel("A").getbbox()
        if box and (box[2] - box[0]) * (box[3] - box[1]) > 9:
            return image, (yaw, pitch)
    return None, None


def recover(records, work, prefix):
    from build_original_media import local_bytes, png, pack

    directory = work / "packs"
    out = PackWriter(directory, prefix)
    hidden = {
        r["model"]["sha256"]
        for r in records
        if r["kind"] == "model"
        and r.get("model")
        and r.get("status_note", "").startswith("The exported original rest pose")
    }
    source = {
        r["model"]["sha256"]: r
        for r in records
        if r["kind"] == "model" and r.get("model") and r["model"]["sha256"] in hidden
    }
    motions = defaultdict(list)
    for row in records:
        if row.get("animation") and row.get("model") and row["model"]["sha256"] in hidden:
            motions[row["model"]["sha256"]].append(row)
    updates = {}
    counts = Counter()
    skipped = []
    for sha, record in source.items():
        native = local_bytes(directory, record["original"])
        model = parse_bmd0(native)[0][record["model_index"]]
        doc, binary = glb(local_bytes(directory, record["model"]))
        if doc.get("skins"):
            restore_vertices(doc, binary, model)
        thumb = None
        pose = {}
        clip_names = set()
        for link in motions[sha]:
            name = link["animation_clip"]
            if name in clip_names:
                continue
            clip_names.add(name)
            anim = next(
                (
                    a
                    for a in parse_bca0(local_bytes(directory, link["original"])).animations
                    if a.name == name
                ),
                None,
            )
            if anim is None:
                continue
            if doc.get("skins"):
                try:
                    add_motion(doc, binary, local_bytes(directory, link["animation"]))
                except (ValueError, KeyError, AssertionError):
                    continue
            if thumb is not None:
                continue
            for frame in dict.fromkeys(
                [anim.num_frames // 2, anim.num_frames // 4, anim.num_frames * 3 // 4, anim.num_frames - 1, 0]
            ):
                thumb, angle = visible(doc, posed_positions(doc, binary, model, anim, frame))
                if thumb is not None:
                    pose = dict(status="native_motion", clip=name, frame=frame, time=frame / 30, angles=angle)
                    break
        if thumb is None:
            for i, prim in enumerate(doc["meshes"][0]["primitives"]):
                shape_doc = {**doc, "meshes": [{"primitives": [prim]}]}
                thumb, angle = visible(shape_doc, binary)
                if thumb is not None:
                    pose = dict(
                        status="native_shape",
                        shape=i,
                        shape_name=prim.get("extras", {}).get("native_shape", ""),
                        angles=angle,
                    )
                    break
        transformed = (
            pack(out, encode(doc, binary), "model/gltf-binary") if doc.get("skins") else record["model"]
        )
        change = dict(model=transformed)
        if thumb is not None:
            change.update(
                preview=pack(out, png(thumb), "image/png"),
                width=192,
                height=192,
                status="preview",
                pose=pose,
                status_note=(
                    f"Frame {pose['frame']} from the original {pose['clip']} motion."
                    if pose["status"] == "native_motion"
                    else f"Original local shape {pose['shape_name'] or pose['shape']}."
                ),
            )
            counts[pose["status"]] += 1
        else:
            skipped.append(record["id"])
            counts["hidden_rest_pose"] += 1
        updates[sha] = change
    for row in records:
        if row.get("model") and row["model"]["sha256"] in updates:
            row.update(updates[row["model"]["sha256"]])
    out.finish()
    return {"unique_meshes": len(hidden), "decisions": dict(counts), "hidden": skipped}
