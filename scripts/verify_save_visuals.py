"""Verify the published save-editor atlases and dispatch actual retail icon routines."""
import argparse
import json
import mmap
from pathlib import Path
import struct

from ndspy import codeCompression
from ndspy.code import MainCodeFile
from PIL import Image
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn import arm_const as arm

from build_save_visuals import Retail, SITE, members, lzs

LAB = 0x03000000
DATABASE = LAB + 0x1000
ITEM = LAB + 0x12000
SOURCE_ACTORS = LAB + 0x20000
RANKING = LAB + 0x40000
STOP = LAB + 0xf0000


def check_mappings(game, mapping, table, encoding):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.ctl_set_cpu_model(arm.UC_CPU_ARM_946)
    cpu.mem_map(0x01ff8000, 0x408000)
    cpu.mem_map(0x027e0000, 0x4000)
    cpu.mem_map(LAB, 0x100000)
    start, _, addr, size = struct.unpack_from('<4I', game, 0x20)
    for section in MainCodeFile(game[start:start+size], addr).sections:
        cpu.mem_write(section.ramAddress, bytes(section.data))
    data = bytearray(table)
    for i in range(39):
        at = 4 + 4*i
        ptr = struct.unpack_from('<I', data, at)[0]
        if ptr:
            struct.pack_into('<I', data, at, ptr + DATABASE)
    cpu.mem_write(DATABASE, bytes(data))
    cpu.mem_write(0x020b6c00, struct.pack('<I', DATABASE))
    checked = 0
    for iid, stored in encoding.items():
        tile = mapping['itemIcons'][int(iid)]
        if tile < 0:
            assert 10000 <= stored <= 10021
            continue
        variants = range(8) if int(iid) in mapping['variantItems'] else (0,)
        for variant in variants:
            token = struct.pack('<H4B', stored, 0xf8, 0xf8, variant << 1, 1)
            cpu.mem_write(ITEM, token)
            cpu.reg_write(arm.UC_ARM_REG_SP, STOP - 0x1000)
            cpu.reg_write(arm.UC_ARM_REG_LR, STOP | 1)
            cpu.reg_write(arm.UC_ARM_REG_R0, ITEM)
            cpu.emu_start(0x02052c55, STOP, count=50000)
            assert cpu.reg_read(arm.UC_ARM_REG_PC) == STOP
            actual = cpu.reg_read(arm.UC_ARM_REG_R0)
            expected = (tile - 444) * 4 + 466 + variant if variant else tile
            assert actual == expected, (stored, variant, actual, expected)
            checked += 1

    fat = struct.unpack_from('<I', game, 0x48)[0]
    ovt = struct.unpack_from('<I', game, 0x50)[0]
    _, load, _, _, _, _, fid, flags = struct.unpack_from('<8I', game, ovt + 59 * 32)
    lo, hi = struct.unpack_from('<II', game, fat + 8*fid)
    overlay = codeCompression.decompress(game[lo:hi]) if flags >> 24 & 1 else game[lo:hi]
    cpu.mem_write(load, bytes(overlay))
    for i in range(140):
        slot = i % 11
        cpu.mem_write(SOURCE_ACTORS + slot*0x104 + 0xf2, struct.pack('<H', 1000+i))
        cpu.reg_write(arm.UC_ARM_REG_R4, slot)
        cpu.reg_write(arm.UC_ARM_REG_R5, RANKING)
        cpu.reg_write(arm.UC_ARM_REG_R6, slot)
        cpu.reg_write(arm.UC_ARM_REG_R7, SOURCE_ACTORS)
        cpu.emu_start(0x021570fb, 0x0215711a)
        cpu.reg_write(arm.UC_ARM_REG_R4, RANKING)
        cpu.mem_write(RANKING+0x37, bytes([slot]))
        cpu.emu_start(0x02155c61, 0x02155c82)
        assert cpu.reg_read(arm.UC_ARM_REG_R2) == i+2
        assert bytes(cpu.mem_read(cpu.reg_read(arm.UC_ARM_REG_R1), 24)) == b'trendranking/npcicon.ofs\0'[:24]
    return checked


def check_images(rows, palette, depth, atlas):
    path = SITE / 'public' / atlas['file']
    with Image.open(path) as source:
        img = source.convert('RGBA')
    offset = 24 + struct.unpack_from('<I', palette, 0x24)[0]
    colors = []
    for i in range(1 << depth):
        value = struct.unpack_from('<H', palette, offset + 2*i)[0]
        colors.append(tuple(((value >> shift) & 31)*255//31 for shift in (0,5,10))+(255,) if i else (0,0,0,0))
    assert img.size == (atlas['width'], atlas['height'])
    assert len(rows) == atlas['count']
    for i, raw in enumerate(rows):
        at = 24 + struct.unpack_from('<I',raw,0x2c)[0]
        for y in range(32):
            for x in range(32):
                tile = (y//8*4+x//8)*64 + (y%8)*8+x%8
                index = raw[at+tile] if depth == 8 else raw[at+tile//2] >> (4*(tile&1)) & 15
                actual = img.getpixel((i%16*32+x,i//16*32+y))
                assert actual == colors[index], (i, x, y, actual, colors[index])


def verify(path):
    mapping = json.loads((SITE/'public/data/save_visuals.json').read_text())
    encoding = json.loads((SITE/'public/data/inventory_encoding.json').read_text())['mapping_iid_to_stored']
    with path.open('rb') as fh, mmap.mmap(fh.fileno(),0,access=mmap.ACCESS_READ) as game:
        rom = Retail(game)
        banks = members(lzs.decompress(rom.get('global.lzs')))
        got = check_mappings(game, mapping, banks[7], encoding)
        check_images(members(rom.get('item/itemicon.ofs')), banks[5], 8, mapping['itemAtlas'])
        rank = members(rom.get('trendranking/npcicon.ofs'))
        check_images(rank[2:], rank[1], 4, mapping['residentAtlas'])
        assert len(mapping['furniture']) == 908 and all(str(i) in mapping['characters'] for i in range(1000,1140))
        assert len(mapping['surfaces']) == 175
        assert '2345' in mapping['furniture'] and '1522' in mapping['merchandise']
        # Some original meshes are intentionally invisible (e.g. Removed
        # Skirt and blank player designs); the UI uses the item's bag symbol.
        for stored in (2260, 2308):
            iid = next(iid for iid, value in encoding.items() if value == stored)
            assert iid not in mapping['merchandise'] and mapping['itemIcons'][int(iid)] >= 0
        print(f'{got} native item calls and all 140 native resident selections matched; '
              'all 816,128 atlas pixels matched independent cartridge decoding.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rom', type=Path)
    verify(parser.parse_args().rom)
