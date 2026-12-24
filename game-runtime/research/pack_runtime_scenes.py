"""Build deterministic compressed scene packs, independently of the browser loader.

The original decoded bytes are preserved. Scene roots come from runtime catalogs,
not arbitrary file splits. Boot contains common player/metadata and hall assets;
every other group can be loaded separately. Nothing is published by this tool.
"""
from __future__ import annotations
import argparse
from collections import defaultdict
import gzip
import hashlib
import json
import re
from pathlib import Path
import shutil
import struct
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def asset_groups(root: Path):
    assets = root / "assets"
    def read(path):
        return json.loads((root / path).read_text(encoding="utf-8-sig"))
    def checked(path):
        p = (root / path).resolve()
        if not p.is_relative_to(assets.resolve()) or not p.is_file():
            raise ValueError(f"Invalid runtime asset path: {path}")
        return p.relative_to(root).as_posix()
    def dependencies(path):
        files = {checked(path)}
        def visit(value):
            if isinstance(value, dict):
                for k, v in value.items():
                    if k == "path" and isinstance(v, str) and v.startswith("assets/"):
                        files.add(checked(v))
                    else:
                        visit(v)
            elif isinstance(value, list):
                for v in value:
                    visit(v)
        visit(read(path))
        return files
    groups = defaultdict(set)
    boot = groups["boot"]
    for folder in ("world", "dialogue", "locales"):
        boot.update(p.relative_to(root).as_posix() for p in (assets/folder).rglob("*") if p.is_file())
    boot.update(p.relative_to(root).as_posix() for p in (assets/"scenes").rglob("collision.json"))
    boot.add(checked("assets/scenes/dorm_exterior/door_motion.json"))
    boot.add(checked("assets/scenes/dorm_exterior/school_door_motion.json"))
    boot.add(checked("assets/scenes/dorm_exterior/magic_door_motion.json"))
    boot.add(checked("assets/scenes/dorm_exterior/bank_post_door_motion.json"))
    if (assets/"scenes/dorm_exterior/mall_door_motion.json").is_file():boot.add(checked("assets/scenes/dorm_exterior/mall_door_motion.json"))
    if (assets/"scenes/shopping_mall/pastry_door_motion.json").is_file():boot.add(checked("assets/scenes/shopping_mall/pastry_door_motion.json"))
    for model in ("assets/characters/player/player.json", "assets/characters/shadow/shadow.json"):
        boot.update(dependencies(model))
    scenes = {14: ("boot", "assets/scenes/gateway_hall/scene.json"),
              22: ("room", "assets/scenes/pc_room_00/scene.json"),
              24: ("room", "assets/scenes/pc_room_00/scene.json"),
              20: ("garden", "assets/scenes/ryo_garden/scene.json"),
              1000: ("field", "assets/scenes/dorm_exterior/scene.json")}
    for name in ("school_scenes", "town_scenes"):
        for row in read(f"assets/world/{name}.json")["scenes"]:
            key = row["id"]
            group = (f"scene-{key}", row["asset"])
            if key in scenes and scenes[key] != group:
                raise ValueError(f"duplicate/conflicting scene {key}")
            scenes[key] = group
    for group, path in scenes.values():
        groups[group].update(dependencies(path))
    groups["field"].update(dependencies("assets/scenes/dorm_exterior/sky/sky.json"))
    for name in ("npcs", "residents"):
        for actor in read(f"assets/world/{name}.json")["actors"]:
            # Main uses each staff model's small metadata to calculate hit boxes.
            if name == "npcs":
                boot.add(checked(actor["model"]))
            groups[scenes[actor["scene"]][0]].update(dependencies(actor["model"]))
    # Opening is its own presentation, not a traversable town scene. Keep it
    # lazy and optional until title, approved dialogue and enrollment are ready.
    if (assets/"scenes/opening_room/room.json").is_file():
        for name in ("room","sol"):
            groups["opening"].update(dependencies(f"assets/scenes/opening_room/{name}.json"))
        groups["opening"].add(checked("assets/scenes/opening_room/camera.json"))
    if (assets/"title/scene.json").is_file():
        groups["title"].update(dependencies("assets/title/scene.json"))
        actor=read("assets/title/scene.json").get("actor")
        if actor:
            groups["title"].update(dependencies(actor["model"]["path"]))
    if (assets/"creator/ui.json").is_file():
        groups["creator-ui"].update(dependencies("assets/creator/ui.json"))
    if (assets/"creator/appearance.json").is_file():
        appearance="assets/creator/appearance.json"
        groups["creator-appearance"].update(dependencies(appearance))
        for row in read(appearance)["hair"].values():
            groups["creator-appearance"].update(dependencies(row["path"]))
    if (assets/"creator/female-appearance.json").is_file():
        appearance="assets/creator/female-appearance.json"
        directory=read(appearance)
        group=groups["creator-female-appearance"]
        group.update(dependencies(appearance))
        group.update(dependencies(directory["body"]["path"]))
        for row in directory["hair"].values():
            group.update(dependencies(row["path"]))
        # Only the creator loads the shared palette/face textures. Leave
        # common stock actor assets in boot, and move only the creator-only
        # overlaps into its already-required UI pack.
        male=groups["creator-appearance"]
        shared=(male & group)-boot
        groups["creator-ui"].update(shared)
        male.difference_update(shared);group.difference_update(shared)
    if (assets/"singing/source.json").is_file():
        groups["singing"].update(dependencies("assets/singing/source.json"))
        audience=read("assets/singing/source.json").get("audience")
        if audience:
            actor_files=dependencies(audience["path"])
            groups["singing"].difference_update(actor_files)
            groups["title"].difference_update(actor_files)
            groups["singing-resident"].update(actor_files)
    # Shared files are loaded once with boot. Their original bytes/paths remain intact.
    memberships = defaultdict(set)
    for group, files in groups.items():
        for path in files:
            memberships[path].add(group)
    for path, owners in memberships.items():
        if len(owners) > 1:
            boot.add(path)
            for group in owners - {"boot"}:
                groups[group].discard(path)
    return dict(groups), {str(scene): group for scene, (group, _) in scenes.items()}


def sha256_file(path):
    h = hashlib.sha256()
    with path.open("rb") as reader:
        for block in iter(lambda: reader.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def pack(root: Path, output: Path):
    groups, scenes = asset_groups(root)
    output.mkdir(parents=True, exist_ok=True)
    manifest_path = output/"manifest.json"
    previous = json.loads(manifest_path.read_text(encoding="utf8")) if manifest_path.is_file() else {}
    manifest = {"schema": 1, "encoding": "gzip", "scenes": scenes, "groups": {}}
    for name, files in sorted(groups.items()):
        offset, entries = 0, []
        for path in sorted(files):
            source = root / path
            size = source.stat().st_size
            entries.append({"path":path, "offset":offset, "bytes":size, "sha256":sha256_file(source)})
            offset += size
        header = json.dumps(entries, ensure_ascii=True, separators=(",", ":")).encode("utf8")
        # A four-byte LE directory length, directory JSON, then raw files.
        with tempfile.NamedTemporaryFile(dir=output, suffix=".partial", delete=False) as tmp:
            target = Path(tmp.name)
            with gzip.GzipFile(fileobj=tmp, mode="wb", filename="", mtime=0, compresslevel=6) as gz:
                gz.write(struct.pack("<I", len(header)))
                gz.write(header)
                for row in entries:
                    with (root / row["path"]).open("rb") as src:
                        shutil.copyfileobj(src, gz)
        digest = sha256_file(target)
        filename = f"{name}-{digest[:16]}.pack.gz"
        target.replace(output / filename)
        manifest["groups"][name] = {"file": filename, "sha256": digest, "compressed_bytes": (output/filename).stat().st_size,
                                    "raw_bytes": offset, "files": len(entries)}
    # Only replace the directory after all new packs are present. Remove stale
    # content-addressed outputs explicitly named by the prior valid manifest.
    staged = output/"manifest.json.partial"
    staged.write_text(json.dumps(manifest, indent=2)+"\n", encoding="utf8")
    staged.replace(manifest_path)
    live = {g["file"] for g in manifest["groups"].values()}
    if previous.get("schema") == 1:
        for info in previous.get("groups", {}).values():
            name = info.get("file", "")
            if name not in live and re.fullmatch(r"[-a-z0-9]+-[0-9a-f]{16}\.pack\.gz",name):
                stale = (output/name).resolve()
                if stale.parent != output.resolve(): raise ValueError("invalid stale pack path")
                if stale.is_file() and sha256_file(stale)==info.get("sha256"):
                    stale.unlink()
    return manifest


def verify(root: Path, output: Path, manifest):
    seen = set()
    for group, info in manifest["groups"].items():
        file = output/info["file"]
        assert sha256_file(file) == info["sha256"]
        with gzip.open(file, "rb") as reader:
            rows = json.loads(reader.read(struct.unpack("<I",reader.read(4))[0]))
            expected_offset = 0
            for row in rows:
                path = row["path"]
                assert path not in seen and row["offset"] == expected_offset
                seen.add(path)
                h = hashlib.sha256()
                left = row["bytes"]
                while left:
                    block = reader.read(min(left,1024*1024))
                    assert block, path
                    h.update(block)
                    left -= len(block)
                assert h.hexdigest() == row["sha256"] == sha256_file(root/path)
                expected_offset += row["bytes"]
            assert expected_offset == info["raw_bytes"] and not reader.read(1)
    required, _ = asset_groups(root)
    assert seen == set().union(*required.values())
    return seen


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    result = pack(ROOT, args.output)
    paths = verify(ROOT, args.output, result)
    print(json.dumps({"asset_files":len(paths), "total_raw":sum(g["raw_bytes"] for g in result["groups"].values()),
                      "total_compressed":sum(g["compressed_bytes"] for g in result["groups"].values()),
                      "boot":result["groups"]["boot"], "field":result["groups"]["field"],
                      "groups":len(result["groups"])}, indent=2))

if __name__ == "__main__":
    main()
