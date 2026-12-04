"""Compare the browser's room footprint table with the retail Thumb calculation on Rev 1."""
import argparse
from pathlib import Path
import json
import struct
import sys

from ndspy import codeCompression, fnt
from ndspy.code import MainCodeFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP

ROOT = Path(__file__).resolve().parents[1]


def test(rom, tools):
    sys.path.insert(0, str(tools))
    from src.archive import lzs, reso
    with rom.open('rb') as game:
        header = game.read(512)
        off, _, start, size = struct.unpack_from('<4I', header, 0x20)
        game.seek(off)
        main = MainCodeFile(game.read(size), start)
        names, name_size, fat = struct.unpack_from('<III', header, 0x40)
        game.seek(names)
        index = fnt.load(game.read(name_size)).idOf('global.lzs')
        def asset(file_id):
            game.seek(fat + 8 * file_id)
            begin, end = struct.unpack('<II', game.read(8))
            game.seek(begin)
            return game.read(end - begin)
        archive = lzs.decompress(asset(index))
        row = reso.parse(archive)[7]
        db = archive[row.data_offset:row.data_offset + row.length]
        game.seek(struct.unpack_from('<I', header, 0x50)[0] + 138*32)
        _, address, _, _, _, _, file_id, flags = struct.unpack('<8I', game.read(32))
        blob = asset(file_id)
        data = codeCompression.decompress(blob) if flags >> 24 & 1 else blob

    mc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    mc.mem_map(0x02000000, 0x00400000)
    s = main.sections[0]
    mc.mem_write(s.ramAddress, bytes(s.data))
    mc.mem_write(address, data)
    dest, token, metadata, stack, end = 0x023e0000, 0x023e0100, 0x023e0200, 0x023f0000, 0x023fe000

    info = json.loads((ROOT/'src/data/room_placement_rules.json').read_text())
    lookup = {row['first']+i:int(d,16) for row in info['categories'] for i,d in enumerate(row['rules'])}
    cases = 0
    for category in range(1,39):
        offset, = struct.unpack_from('<I',db,4+4*category)
        count, = struct.unpack_from('<I',db,160+4*category)
        for i in range(count):
            record = db[offset+12*i:offset+12*i+12]
            item, = struct.unpack_from('<H',record)
            mc.mem_write(token, struct.pack('<HBBB',item,0,0,0)); mc.mem_write(metadata,record)
            shape = lookup[item] >> 2
            for d in range(4):
                mc.reg_write(UC_ARM_REG_SP, stack)
                mc.mem_write(stack,struct.pack('<III',5,metadata,0))
                mc.reg_write(UC_ARM_REG_R0,dest); mc.reg_write(UC_ARM_REG_R1,token)
                mc.reg_write(UC_ARM_REG_R2,d); mc.reg_write(UC_ARM_REG_R3,4)
                mc.reg_write(UC_ARM_REG_LR,end|1)
                mc.emu_start(0x0218bc0d,end,count=500)
                n = mc.reg_read(UC_ARM_REG_R0)
                assert 1 <= n <= 4
                actual = list(struct.iter_unpack('<hh',mc.mem_read(dest,4*n)))
                expected = [(4,5)]
                if shape==2: expected.append([(5,5),(4,4),(3,5),(4,6)][d])
                if shape==3: expected.extend([(5,5),(5,4),(4,4)])
                assert actual==expected,(item,d,actual,expected)
                cases+=1
    # Native outfit selector and the first unused 31-byte outfit record for Torso.
    context, records, outfits = 0x023d0000, 0x023d1000, 0x023d2000
    mc.mem_write(context+0x0c,struct.pack('<I',records))
    mc.mem_write(context+0x14,struct.pack('<I',outfits))
    for mask in range(16):
        mc.mem_write(records,bytes([255])*288)
        for index in range(4):
            if mask & (1 << index):
                mc.mem_write(records+index*9,struct.pack('<H7B',3886,index<<4,0,0,1+index,2,0,0))
        mc.mem_write(dest,struct.pack('<I',999))
        mc.reg_write(UC_ARM_REG_SP,stack)
        mc.reg_write(UC_ARM_REG_LR,end|1)
        mc.reg_write(UC_ARM_REG_R0,context); mc.reg_write(UC_ARM_REG_R1,dest)
        mc.emu_start(0x0218bf25,end,count=5000)
        first=next((i for i in range(4) if not mask & (1<<i)),255)
        assert struct.unpack('<I',mc.mem_read(dest,4))[0]==first
        assert mc.reg_read(UC_ARM_REG_R0)==(0 if first==255 else outfits+0x1f*first)
    print('16 native mannequin-slot occupancy masks matched.')
    print(f'{len(lookup)} native item records, {cases} correctly oriented room footprints.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rom',type=Path)
    parser.add_argument('translation_tools',type=Path)
    args=parser.parse_args()
    test(args.rom,args.translation_tools)
