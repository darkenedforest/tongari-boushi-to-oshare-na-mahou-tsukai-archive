"""Build the planted Garden atlas from the original field models and textures."""
import argparse
from copy import copy
import hashlib
import json
from math import ceil
import mmap
from pathlib import Path
import struct
import sys

from ndspy import fnt
from PIL import Image

RETAIL_SHA = "f23309b01a333c97fd6da0af64ddc1190f9c61e0d6b4ac2ec5460d59103c9386"
CELL = 48
COLUMNS = 8


def collect_models(game):
    from src.archive import lzs, reso
    from src.translator.btx0_decode import parse_btx0
    from src.translator.nsbmd_to_gltf import parse_bmd0, parse_nitro_dict

    names_at, names_size, fat, _ = struct.unpack_from("<4I", game, 0x40)
    names = fnt.load(game[names_at:names_at + names_size])

    def unpack(data):
        return lzs.decompress(data) if lzs.is_lzs(data) else data

    def cartridge_file(path):
        start, end = struct.unpack_from("<II", game, fat + 8 * names.idOf(path))
        return unpack(game[start:end])

    def members(path):
        data = cartridge_file(path)
        return [unpack(data[e.data_offset:e.data_offset + e.length]) for e in reso.parse(data)]

    models = {}

    def register(geometry, pixels, model_path, texture_path, member=None):
        entries, _ = parse_bmd0(geometry)
        textures = parse_btx0(pixels)
        section = textures.tex0_offset
        palette_offset, = struct.unpack_from("<I", pixels, section + 0x34)
        palette_names = [p.name for p in parse_nitro_dict(pixels, section + palette_offset)]
        for index, model in enumerate(entries):
            if model.name in models:
                raise ValueError(f"Duplicate native model {model.name}")
            models[model.name] = model, index, textures, palette_names, model_path, texture_path, member

    geometry_path = "model/map/obj/model/omdgrp0.ofs"
    texture_path = "model/map/obj/tex/tex0/otxgrp0.ofs"
    geometries, textures = members(geometry_path), members(texture_path)
    for member in range(1, 13):
        register(geometries[member], textures[member], geometry_path, texture_path, member)

    geometry_path = "model/item/fielditem.lzs"
    texture_path = "model/item/Tfielditem.lzs"
    register(cartridge_file(geometry_path), cartridge_file(texture_path), geometry_path, texture_path)
    return models


def material_images(model, bank, palette_names):
    from src.translator.btx0_decode import decode_texture

    images = {}
    for material in model.materials:
        name = material.texture_name
        if not name or name in images:
            continue
        matches = [texture for texture in bank.textures if texture.name == name]
        if len(matches) != 1:
            raise ValueError(f"Missing exact texture {model.name}/{name}")
        texture = copy(matches[0])
        if texture.format != 7:
            palettes = [i for i, label in enumerate(palette_names) if label == material.palette_name]
            if len(palettes) == 1:
                texture.palette_index = palettes[0]
            elif len(palette_names) == 1:
                texture.palette_index = 0
            elif texture.palette_index is None:
                raise ValueError(f"Missing palette {model.name}/{material.palette_name}")
        image = decode_texture(bank, texture).convert("RGBA")
        images[name] = image, {
            "width": texture.width, "height": texture.height, "format": texture.format,
            "color0_transparent": texture.color0_transparent,
        }
    return images


def render_cell(model, images):
    from src.translator._3d_render import render
    from src.translator.nsbmd_to_gltf import model_to_gltf

    gltf, _ = model_to_gltf(model, images, None, include_skin=False)
    # The native field hides harvested berries below ground. Keep the same
    # visibility when framing the standalone reference on a transparent tile.
    for mesh in gltf["meshes"]:
        visible = []
        for primitive in mesh["primitives"]:
            bounds = gltf["accessors"][primitive["attributes"]["POSITION"]]
            if bounds["max"][1] >= 0 and bounds["min"] != bounds["max"]:
                visible.append(primitive)
        mesh["primitives"] = visible
    image = render(gltf, size=128, yaw_deg=0, pitch_deg=18)
    bounds = image.getchannel("A").getbbox()
    if not bounds:
        raise ValueError(f"Empty planted view {model.name}")
    image = image.crop(bounds)
    image.thumbnail((CELL - 2, CELL - 2), Image.Resampling.LANCZOS)
    cell = Image.new("RGBA", (CELL, CELL))
    cell.paste(image, ((CELL - image.width) // 2, (CELL - image.height) // 2))
    return cell


def generate(rom, toolkit, binding, output):
    sys.path.insert(0, str(toolkit.resolve()))
    with rom.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as game:
        if hashlib.sha256(game).hexdigest() != RETAIL_SHA:
            raise ValueError("Expected the original Japanese DS revision 1")
        sources = collect_models(game)

    bindings = json.loads(binding.read_text(encoding="utf-8"))
    names = sorted({name for states in bindings.values() for name, _ in states.values()})
    cells = {name: i for i, name in enumerate(names)}
    mapped = {}
    for item, states in bindings.items():
        mapped[item] = {}
        for attributes, (name, ordinal) in states.items():
            if ordinal != sources[name][1]:
                raise ValueError(f"Native submodel mismatch for {item}")
            mapped[item][attributes] = cells[name]

    atlas = Image.new("RGBA", (COLUMNS * CELL, ceil(len(cells) / COLUMNS) * CELL))
    evidence = {}
    for name, i in cells.items():
        model, index, textures, palettes, model_path, texture_path, member = sources[name]
        images = material_images(model, textures, palettes)
        atlas.paste(render_cell(model, images), ((i % COLUMNS) * CELL, (i // COLUMNS) * CELL))
        evidence[name] = dict(model=model_path, texture=texture_path, entry=member,
                              submodel=index, materials=list(images))

    picture = output / "images/save-editor/garden.webp"
    picture.parent.mkdir(parents=True, exist_ok=True)
    atlas.save(picture, "WEBP", lossless=True, method=6)
    with Image.open(picture) as decoded:
        if decoded.convert("RGBA").convert("RGBa").tobytes() != atlas.convert("RGBa").tobytes():
            raise ValueError("Atlas pixels changed during WebP encoding")

    manifest = dict(width=atlas.width, height=atlas.height, cell=CELL, columns=COLUMNS,
                    revision=hashlib.sha256(picture.read_bytes()).hexdigest()[:16], bindings=mapped)
    destination = output / "data/save_garden_art.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(manifest, separators=(",", ":")) + "\n", encoding="utf-8")
    return evidence


if __name__ == "__main__":
    site = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--toolkit", type=Path, default=site.parent / "Tongari boushi translation app claude")
    parser.add_argument("--bindings", type=Path, default=site / "src/data/outdoor_art_bindings.json")
    parser.add_argument("--output", type=Path, default=site / "public")
    parser.add_argument("--evidence", type=Path)
    args = parser.parse_args()
    sources = generate(args.rom, args.toolkit, args.bindings, args.output)
    if args.evidence:
        args.evidence.write_text(json.dumps(sources, indent=2) + "\n", encoding="utf-8")
    print(f"Rendered {len(sources)} distinct original field models")
