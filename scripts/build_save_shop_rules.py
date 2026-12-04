"""Rebuild shop_product_rules.json from DS Rev 1's own selling checks.

An input checkpoint must be inside a player-owned shop, with the retail item
metadata loaded. The ROM and save remain private. Requires py-desmume and
Unicorn. Existing inventory and room tables supply bag and surface eligibility.
"""
import argparse
import itertools
import json
import os
from pathlib import Path
import random
import struct
from tempfile import TemporaryDirectory

from desmume.emulator import DeSmuME
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_SP

ROOT = Path(__file__).resolve().parents[1]
SLOT = 0x03001000
RETURN = 0x03000800


def snapshot(rom, state):
    previous = Path.cwd()
    with TemporaryDirectory(dir=state.parent) as temporary:
        directory = Path(temporary)
        test_rom = directory / 'shop-rule-check.nds'
        os.link(rom, test_rom)
        os.chdir(directory)
        emu = DeSmuME()
        try:
            emu.open(str(test_rom))
            emu.savestate.load_file(str(state))
            u = emu.memory.unsigned
            return bytes(u[0x02000000:0x02400000]), bytes(u[0x01ff8000:0x02000000])
        finally:
            emu.destroy()
            os.chdir(previous)


class ShopChecks:
    def __init__(self, ram, itcm):
        self.cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        for address, data in [(0x02000000, ram), (0x01ff8000, itcm)]:
            self.cpu.mem_map(address, len(data))
            self.cpu.mem_write(address, data)
        self.cpu.mem_map(0x03000000, 0x10000)

    def call(self, pc, *args):
        for register, arg in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2), args):
            self.cpu.reg_write(register, arg)
        self.cpu.reg_write(UC_ARM_REG_SP, 0x0300f000)
        self.cpu.reg_write(UC_ARM_REG_LR, RETURN | 1)
        self.cpu.emu_start(pc | 1, RETURN, count=50000)
        if self.cpu.reg_read(UC_ARM_REG_PC) != RETURN:
            raise ValueError(f'Native call {pc:#x} did not return.')
        return self.cpu.reg_read(UC_ARM_REG_R0)

    def rejected(self, item, attributes):
        self.cpu.mem_write(SLOT, struct.pack('<H', item) + attributes.to_bytes(3, 'little'))
        return bool(self.call(0x02056400, SLOT))

    def sale_mask(self, item, rng):
        self.call(0x0202cbc8, SLOT, item, 0)
        if self.cpu.mem_read(SLOT, 5) != struct.pack('<HBBB', item, 0, 0, 0):
            raise ValueError(f'Unexpected item construction for {item}.')
        # ev1217/10 uses native command 357 for the merchant's decision.
        # At 021e3a34 the mannequin branch requires separately linked clothing.
        if self.call(0x0202d9c8, SLOT) or self.rejected(item, 0):
            return None
        row = self.call(0x020452b0, item)
        if not row or not (struct.unpack('<H', self.cpu.mem_read(row + 2, 2))[0] & 0x8000):
            return None
        mask = 0
        if self.call(0x02054b98, item) == 1:
            for bit in range(24):
                if self.rejected(item, 1 << bit):
                    mask |= 1 << bit
        for _ in range(5):
            variation = rng.randrange(1 << 24)
            if self.rejected(item, variation) != bool(mask & variation):
                raise ValueError(f'Variation rule mismatch for {item}.')
        return mask


def load_data(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))


def generate(rom, state):
    runtime = ShopChecks(*snapshot(rom, state))
    layout = load_data('src/data/room_placement_rules.json')
    shape = {c['first'] + i: int(v, 16) for c in layout['categories'] for i, v in enumerate(c['rules'])}
    inventory = load_data('src/data/inventory_rules.json')['rules']
    carry = {i for first, last, flags in inventory if flags & 4 and flags & 32 for i in range(first, last + 1)}
    encoding = load_data('public/data/inventory_encoding.json')['mapping_iid_to_stored']
    rng = random.Random(501)
    allowed = {}
    for item in sorted(set(map(int, encoding.values()))):
        if shape.get(item) == 0 and item in carry:
            mask = runtime.sale_mask(item, rng)
            if mask is not None:
                allowed[item] = mask
    if len(allowed) != 1773:
        raise ValueError(f'Expected the verified 1,773 counter products; got {len(allowed)}.')
    ranges = []
    for _, entries in itertools.groupby(enumerate(allowed), lambda row: (row[1] - row[0], allowed[row[1]])):
        ids = [item for _, item in entries]
        ranges.append([ids[0], ids[-1], allowed[ids[0]]])
    return '[\n' + ',\n'.join('  ' + json.dumps(row, separators=(',', ':')) for row in ranges) + '\n]\n'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rom', type=Path)
    parser.add_argument('shop_state', type=Path)
    parser.add_argument('--output', type=Path, default=ROOT/'src/data/shop_product_rules.json')
    args = parser.parse_args()
    args.output.write_text(generate(args.rom.resolve(), args.shop_state.resolve()), encoding='utf-8')
