"""Extract room footprint and supporting-surface flags from the retail DS item database."""
import argparse
from pathlib import Path
import hashlib
import json
import struct
import sys

from ndspy import fnt

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = "c0041a0083124b2d8c7c77fec3d32341663f0fb8baa4fb5205065bd2b465a1c4"


def extract(rom, toolkit):
    sys.path.insert(0, str(toolkit))
    from src.archive import lzs, reso
    with rom.open("rb") as game:
        game.seek(0x40)
        name_at, name_size, fat_at = struct.unpack("<III", game.read(12))
        game.seek(name_at)
        index = fnt.load(game.read(name_size)).idOf("global.lzs")
        game.seek(fat_at + 8 * index)
        start, end = struct.unpack("<II", game.read(8))
        game.seek(start)
        archive = lzs.decompress(game.read(end - start))
    entry = reso.parse(archive)[7]
    table = archive[entry.data_offset:entry.data_offset + entry.length]
    if hashlib.sha256(table).hexdigest() != EXPECTED:
        raise ValueError("Unexpected DS furniture metadata")
    categories = []
    for category in range(1, 39):
        offset, = struct.unpack_from("<I", table, 4 + 4 * category)
        count, = struct.unpack_from("<I", table, 160 + 4 * category)
        records = [table[i:i+12] for i in range(offset, offset+12*count, 12)]
        first = int.from_bytes(records[0][:2], "little")
        flags = []
        for index, record in enumerate(records):
            assert int.from_bytes(record[:2], "little") == first + index
            assert record[11] in (0, 2, 3)
            flags.append(format(record[11] * 4 + (record[10] & 3), "x"))
        categories.append({"first": first, "rules": "".join(flags)})
    return {"sourceSha256": EXPECTED, "categories": categories}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("translation_tools", type=Path)
    args = parser.parse_args()
    output = ROOT / "src/data/room_placement_rules.json"
    output.write_text(json.dumps(extract(args.rom, args.translation_tools), indent=2) + "\n", encoding="utf-8")
