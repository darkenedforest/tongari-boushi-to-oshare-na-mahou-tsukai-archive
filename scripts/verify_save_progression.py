"""Run the original DS Rev 1 progression routines and count the license star artwork.

Usage: python verify_save_progression.py GAME.nds PATH_TO_TRANSLATION_TOOLS
Requires ndspy and Unicorn. No save or cartridge data is written.
"""
import argparse
import mmap
from pathlib import Path
import struct
import sys

from ndspy import codeCompression, fnt
from ndspy.code import MainCodeFile
from unicorn import Uc, UC_ARCH_ARM, UC_HOOK_MEM_WRITE, UC_MODE_ARM
from unicorn.arm_const import (
    UC_CPU_ARM_946, UC_ARM_REG_CPSR, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC,
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R6,
)


def verify(rom, translation_tools):
    sys.path.insert(0, str(translation_tools))
    from src.archive import lzs, reso
    from src.translator import _sprite_decode as sprites

    with rom.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as game:
        if game[0xc:0x10] != b'TB4J' or game[0x1e] != 1:
            raise ValueError('Expected Nintendo DS game TB4J, revision 1')
        arm_offset, _, base, size = struct.unpack_from('<4I', game, 0x20)
        arm = MainCodeFile(game[arm_offset:arm_offset+size], base)
        overlay_at = struct.unpack_from('<I', game, 0x50)[0]
        names_at, names_len, fat_at = struct.unpack_from('<3I', game, 0x40)
        names = fnt.load(game[names_at:names_at+names_len])

        def file(file_id):
            first, last = struct.unpack_from('<II', game, fat_at+8*file_id)
            return game[first:last]

        _, address, _, _, _, _, fid, flags = struct.unpack_from('<8I', game, overlay_at+91*32)
        overlay = file(fid)
        if flags >> 24 & 1:
            overlay = codeCompression.decompress(overlay)
        profile = lzs.decompress(file(names.idOf('makeprofile.lzs')))
        entries = reso.parse(profile)
        def member(i):
            row = entries[i]
            return profile[row.data_offset:row.data_offset+row.length]
        cells = sprites.parse_ncer(member(15))
        tiles = sprites.parse_ncgr(member(16))
        palette = sprites.parse_nclr(member(14))
        opaque_counts = [
            sum(value != 0 for value in sprites.compose_ncer_cell(
                cell, tiles, palette, cells.mapping_type).getchannel('A').tobytes())
            for cell in cells.cells
        ]
        assert len(opaque_counts) == 10 and opaque_counts == [58*i for i in range(1,11)]

    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.ctl_set_cpu_model(UC_CPU_ARM_946)
    cpu.mem_map(0x01ff0000, 0x410000)
    cpu.mem_map(0x04000000, 0x1000)
    for segment in arm.sections:
        if 0x01ff0000 <= segment.ramAddress < 0x02400000:
            cpu.mem_write(segment.ramAddress, bytes(segment.data))
    cpu.mem_write(address, overlay)
    def put(at, value):
        cpu.mem_write(at, struct.pack('<I', value))
    def byte(at):
        return cpu.mem_read(at, 1)[0]

    # The two retail Shop Info getters use the DS hardware divider. These cases
    # have nonnegative inputs and divide by ten in 32-bit mode.
    def divide(emu, access, addr, size, value, user):
        num, _, den = struct.unpack('<3I', cpu.mem_read(0x04000290, 12))
        assert den == 10 and num <= 50
        put(0x040002a0, num // den)
        put(0x040002a8, num % den)
    cpu.hook_add(UC_HOOK_MEM_WRITE, divide, begin=0x0400029c, end=0x0400029f)
    def run(pc, args=(), until=0x023f0000):
        cpu.reg_write(UC_ARM_REG_CPSR, 0x1f)
        cpu.reg_write(UC_ARM_REG_SP, 0x023ef000)
        cpu.reg_write(UC_ARM_REG_LR, 0x023f0001)
        for reg, arg in zip((UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3), args):
            cpu.reg_write(reg, arg)
        cpu.emu_start(pc | 1, until, count=12000)
        assert cpu.reg_read(UC_ARM_REG_PC) == until
        return cpu.reg_read(UC_ARM_REG_R0)

    slot = 0x02280000
    region_table = 0x02128c8c
    put(0x02128cbc, 2)
    put(0x02128cc0, region_table)
    put(region_table, 0x320)
    put(region_table+4, slot+0x1cad0)
    for player in range(4):
        record = slot+0x1cdf0+player*0x22f8
        put(region_table+8, 0x320)
        put(region_table+12, record+0x1fd8)
        put(0x020a3d14, record+0xbb4)
        cpu.mem_write(record+0xbb4, bytes([player]))
        for level in range(51):
            run(0x0201a1c4, (level,player))
            assert byte(slot+0x1cc3a+player) == level
            assert run(0x0201a1f0, (player,)) == level
            assert run(0x0201a220, (player,)) == min(level//10,5)
            assert run(0x0201a23c, (player,)) == level % 10
            cpu.mem_write(record+0x1fda, bytes([level]))
            run(0x0215d0e8, until=0x0215d110)
            star = cpu.reg_read(UC_ARM_REG_R4)
            badge = cpu.reg_read(UC_ARM_REG_R6)
            actual_stars = 0 if star == 0xffffffff else opaque_counts[star]//58
            assert actual_stars == (10 if level==50 else level % 10)
            assert (0 if badge == 0xffffffff else badge+1) == min(level//10,5)
        for rank in range(20):
            cpu.mem_write(record+0x1fdb, bytes([rank]))
            run(0x0215d2ce, until=0x0202c074)
            assert cpu.reg_read(UC_ARM_REG_R1) == 99
            assert cpu.reg_read(UC_ARM_REG_R2) == 11930+rank
        for rank in range(6):
            run(0x0201a3dc, (rank,))
            assert run(0x0201a428, (player,)) == rank
            assert byte(slot+0x1cde8+player) == rank
            assert [byte(record+0x117b+31*i) for i in range(12)] == [rank]*12
        for in_hand in (False, True):
            for hidden in (False, True):
                cpu.mem_write(record+0x20f7, bytes([(0x40 if in_hand else 0) | (0x20 if hidden else 0)]))
                selected = run(0x0215d304, (0x02308000,), until=0x0215d332)
                assert selected == (0 if hidden else record+0x1112+5*(6 if in_hand else 8))
        assert run(0x0215d378, until=0x0215d380) == record+0x1112+7*5
    for grade in range(26):
        for wand in range(12):
            token = run(0x020334d0, (wand,grade))
            assert token == 0xeb97 - 12*grade - wand and run(0x020334bc, (token,)) == wand
    print('Verified four character slots, 51 levels, all ranks and 312 wand encodings.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rom', type=Path)
    parser.add_argument('translation_tools', type=Path)
    args = parser.parse_args()
    verify(args.rom, args.translation_tools.resolve())
