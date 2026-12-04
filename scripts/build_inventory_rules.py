"""Generate the DS item admission/stack tables from the Japanese Rev 1 cartridge.

Pass the translation-tool checkout to reuse its RESO and LZS readers.
The generated runs contain IDs and rules only. No artwork or player data is used.
"""
from argparse import ArgumentParser
from pathlib import Path
import hashlib
import json
import mmap
import struct
import sys

from ndspy.code import MainCodeFile
from ndspy import fnt


def generate(rom, translation_repo):
    sys.path.insert(0, str(translation_repo))
    from src.archive import lzs, reso

    with rom.open("rb") as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as cart:
        if hashlib.sha256(cart).hexdigest() != "f23309b01a333c97fd6da0af64ddc1190f9c61e0d6b4ac2ec5460d59103c9386":
            raise ValueError("Expected the original Rev 1 cartridge")
        offset, _, ram, size = struct.unpack_from("<4I", cart, 32)
        arm = MainCodeFile(cart[offset:offset + size], ram).sections[0].data
        names, names_size, fat = struct.unpack_from("<3I", cart, 0x40)
        index = fnt.load(cart[names:names + names_size]).idOf("global.lzs")
        lo, hi = struct.unpack_from("<II", cart, fat + 8 * index)
        package = lzs.decompress(cart[lo:hi])
    entry = reso.parse(package)[7]
    rows = package[entry.data_offset:entry.data_offset + entry.length]
    counts = struct.unpack_from("<39I", rows, 160)
    assert counts[0] == 0 and sum(counts) == 3324
    starts = struct.unpack_from("<39H", arm, 0x0209ccc4 - ram)
    forbidden = struct.unpack_from("<5H", arm, 0x020a1458 - ram)
    seen_ranges = []
    for cat in arm[0x020a1209 - ram:0x020a1209 - ram + 20]:
        seen_ranges.append([starts[cat], counts[cat]])
    assert sum(n for _, n in seen_ranges) == 0x928

    # Low two bits: stockroom tab; 3 = no tab. Remaining bits select the
    # normal bag writer's admission, single-item stacks, crafted variant,
    # normal inventory form and chest/dustbox transfer permission.
    # The field pickup routine (overlay 127, 02168E40) also checks bit 0
    # of byte 8. Stockroom-eligible items can be produced/transferred in
    # the shop without a floor pickup. Nine source objects become a different
    # carried item via ARM9 0202D268 when picked up (seedlings / fruit trees).
    world_forms = {320, 321, 322, 329, 330, 331, 332, 333, 334}
    ids_and_rules = []
    for cat, count in enumerate(counts):
        offset = struct.unpack_from("<I", rows, 4 + cat * 4)[0]
        for i in range(count):
            record = rows[offset + i * 12:offset + i * 12 + 12]
            value, = struct.unpack_from("<H", record)
            assert value == starts[cat] + i
            kind, sub = record[5], record[6]
            tab = (record[10] >> 5) & 3            # ARM9 0202D670
            bag = sub not in (37, 38, 39, 40) and value not in forbidden  # 0202D72C
            single = (kind == 29 and sub != 26) or kind == 30 or sub == 44 or 0x1606 <= value < 0x1615
            decorated = record[9] & 15 == 1        # 02056430; byte 4 bits 1..3 at 0202CE90
            pickable = value not in world_forms and (tab != 3 or bool(record[8] & 1))
            flags = tab | (int(bag) << 2) | (int(single) << 3) | (int(decorated) << 4) | (int(pickable) << 5) | (int(bool(record[8] & 0x20)) << 6)
            ids_and_rules.append((value, flags))
    runs = []
    for value, flags in ids_and_rules:
        if runs and runs[-1][1] + 1 == value and runs[-1][2] == flags:
            runs[-1][1] = value
        else:
            runs.append([value, value, flags])
    return {"rules": runs, "acquiredCategories": seen_ranges}


def verify_native(rom, translation_repo, result):
    """Execute the game’s admission, acquisition, and default conversion code."""
    sys.path.insert(0, str(translation_repo / "tools/crowd_performance"))
    from verify_shop_lookup import cpu, relocated_table, LAB, ROWS, DATABASE
    from unicorn import arm_const as reg

    machine = cpu(rom)
    machine.mem_map(LAB, 0x100000)
    machine.mem_write(ROWS, bytes(relocated_table(rom, machine)))
    machine.mem_write(DATABASE, struct.pack("<I", ROWS))
    token = LAB + 0x30000

    def call(address, *args):
        for register, value in zip((reg.UC_ARM_REG_R0, reg.UC_ARM_REG_R1), args):
            machine.reg_write(register, value)
        machine.reg_write(reg.UC_ARM_REG_SP, LAB + 0xf0000)
        machine.reg_write(reg.UC_ARM_REG_LR, LAB | 1)
        machine.emu_start(address | 1, LAB, count=200000)
        assert machine.reg_read(reg.UC_ARM_REG_PC) == LAB
        return machine.reg_read(reg.UC_ARM_REG_R0)

    for first, last, flags in result["rules"]:
        for value in range(first, last + 1):
            tab = call(0x0202d670, value)
            assert (flags & 3) == (3 if tab == 0xffffffff else tab)
            assert bool(flags & 4) == (call(0x0202d72c, value) == 0)
            ptr = call(0x0200bb10, value)
            assert ptr
            machine.mem_write(token, struct.pack("<HBBBB", value, 0, 0, 0, 1))
            assert bool(flags & 64) == (bool(machine.mem_read(ptr + 8, 1)[0] & 0x20))
            actual_carried = call(0x0202d268, token) & 0xffff
            available = tab != 0xffffffff or machine.mem_read(ptr + 8, 1)[0] & 1
            assert bool(flags & 32) == (bool(available) and actual_carried == value)
            for appearance in (0, 8):
                machine.mem_write(token, struct.pack("<HBBBB", value, 0xf8, 0xf8, appearance, 1))
                stackable = bool(call(0x0202d01c, token))
                assert stackable == (not flags & 8 and not (flags & 16 and appearance & 14))
            found = call(0x0201bbcc, value, token + 8)
            bit = 0
            for start, count in result["acquiredCategories"]:
                if start <= value < start + count:
                    assert found and int.from_bytes(machine.mem_read(token + 8, 2), "little") == bit + value - start
                    break
                bit += count
            else:
                assert not found
    for token_value in range(60000, 60312):
        assert call(0x02033430, token_value) == 1460 + (60311 - token_value) % 12
    print("3,324 native item rules and 6,648 stack limits verified.")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("translation_repo", type=Path)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[1] / "src/data/inventory_rules.json")
    parser.add_argument("--verify-native", action="store_true", help="compare every rule with native ARM9 execution")
    args = parser.parse_args()
    result = generate(args.rom, args.translation_repo)
    if args.verify_native:
        verify_native(args.rom, args.translation_repo, result)
    args.output.write_text(json.dumps(result, separators=(",", ":")) + "\n", encoding="utf-8")
