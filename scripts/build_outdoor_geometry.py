"""Build the normal-layout Garden mask from private retail field checkpoints.

Usage: python scripts/build_outdoor_geometry.py retail.nds outdoor1.dst outdoor2.dst \
    --output src/data/outdoor_geometry.json

Requires Python 3.11+, py-desmume and Unicorn. Checkpoints must already be on the ordinary
outdoor field of Japanese revision 1. The output contains terrain bits and
building types/positions. No battery, ROM data, screenshots or RAM are exported.
"""
import argparse
import hashlib
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP


RETAIL_SHA256 = "f23309b01a333c97fd6da0af64ddc1190f9c61e0d6b4ac2ec5460d59103c9386"
RAM = 0x02000000
ITCM = 0x01ff8000
TEST = 0x05000000


def probe_checkpoint(rom, checkpoint, work):
    from desmume.emulator import DeSmuME

    cart = work / f"outdoor-geometry-{os.getpid()}.nds"
    # Keeping the ROM read-only also isolates the emulator's automatically named battery.
    os.link(rom, cart)
    os.chdir(work)
    ds = DeSmuME()
    ds.open(str(cart))
    try:
        ds.savestate.load_file(str(checkpoint))
        ds.volume_set(0)
        mem = ds.memory
        u = mem.unsigned
        hero = u.read_long(0x021a55c0)
        world = u.read_long(hero + 0x24)
        if not (RAM < world < RAM + 0x400000) or u.read_short(world + 42) != 0xffff:
            raise ValueError("The checkpoint is outside the ordinary outdoor field.")
        grid = u.read_long(0x020a3d1c) + 0x498
        if u.read_short(grid + 38400) != 0:
            raise ValueError("Only outdoor layout zero is supported.")
        actor = u.read_long(hero + 0x4c)
        attributes = []
        def on_terrain(_address, _length):
            attributes.append(mem.register_arm9.r0 & 0xffffffff)
        mem.register_exec(0x0219db5c, on_terrain, 2)
        for _ in range(12):
            ds.cycle(False)
            if attributes:
                break
        if not attributes:
            raise ValueError("The ordinary field terrain reader did not run.")
        attr = attributes[0]
        table = u.read_long(attr)
        if u.read_long(table) != 0x02161b7d or u.read_long(world + 0x90c) != grid:
            raise ValueError("Unexpected tile grid or terrain lookup.")
        ram = b"".join(bytes(u[p:p+0x10000]) for p in range(RAM, RAM + 0x400000, 0x10000))
        tcm = bytes(u[ITCM:ITCM+0x8000])
        return ram, tcm, attr, actor, grid
    finally:
        ds.destroy()


def math_registers(cpu, _operation, address, _size, _value, _context):
    if not 0x04000280 <= address < 0x040002c0:
        raise ValueError(f"Unexpected hardware register {address:#x}")
    def read(p, size, signed=False):
        return int.from_bytes(cpu.mem_read(p, size), "little", signed=signed)
    if 0x040002a0 <= address < 0x040002b0:
        mode = read(0x04000280, 2) & 3
        num = read(0x04000290, 4 if mode == 0 else 8, True)
        den = read(0x04000298, 8 if mode >= 2 else 4, True)
        if den:
            q = abs(num) // abs(den)
            if (num < 0) != (den < 0):
                q = -q
        else:
            q = -1 if num >= 0 else 1
        mask = (1 << 64) - 1
        cpu.mem_write(0x040002a0, struct.pack("<QQ", q & mask, (num - q * den) & mask))
    elif address == 0x040002b4:
        size = 8 if read(0x040002b0, 1) & 1 else 4
        cpu.mem_write(address, struct.pack("<I", math.isqrt(read(0x040002b8, size))))


def classify(ram, tcm, attributes, actor, grid):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, data in ((RAM, ram), (ITCM, tcm)):
        cpu.mem_map(address, len(data))
        cpu.mem_write(address, data)
    cpu.mem_map(TEST, 0x40000)
    cpu.mem_map(0x04000000, 0x1000)
    cpu.hook_add(UC_HOOK_MEM_READ, math_registers, begin=0x04000000, end=0x04000fff)
    def call(address, r0, r1=0):
        cpu.reg_write(UC_ARM_REG_R0, r0)
        cpu.reg_write(UC_ARM_REG_R1, r1)
        cpu.reg_write(UC_ARM_REG_LR, TEST | 1)
        cpu.reg_write(UC_ARM_REG_SP, TEST + 0x3f000)
        cpu.emu_start(address | 1, TEST, count=60000)
        if cpu.reg_read(UC_ARM_REG_PC) != TEST:
            raise ValueError(f"Field routine at {address:#x} did not return.")
        return cpu.reg_read(UC_ARM_REG_R0)
    def center(x, z):
        return struct.pack("<3i", (x + 4) * 4096 + 2048, 0, (z + 4) * 4096 + 2048)
    soil = bytearray(960)
    structures = []
    for index in range(7680):
        x, z = index % 80, index // 80
        address = grid + index * 5
        token = ram[address-RAM:address-RAM+5]
        item = int.from_bytes(token[:2], "little")
        if 30 <= item <= 91:
            structures.append(index * 128 + item)
        if item and item not in (324, 334) and not 400 <= item <= 415:
            continue
        position = center(x, z)
        cpu.mem_write(TEST + 0x100, position)
        if not call(0x0219db5c, attributes, TEST + 0x100) & (1 << 15):
            continue
        # Evaluate the same tile as empty so a relocated plant can go back.
        # This is an emulated copy; the original checkpoint remains intact.
        cpu.mem_write(address, bytes(5))
        cpu.mem_write(actor + 0x6e4, position)
        for dx, dz in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            cpu.mem_write(actor + 0x2c, center(x + dx, z + dz))
            if call(0x02040d90, actor) != 0:
                break
        else:
            soil[index // 8] |= 1 << (index % 8)
        cpu.mem_write(address, token)
    return {"soil": soil.hex(), "structures": structures}


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        rom, checkpoint, folder = map(Path, sys.argv[2:])
        captured = probe_checkpoint(rom, checkpoint, folder)
        result = classify(*captured)
        (folder / "result.json").write_text(json.dumps(result), encoding="utf-8")
        return
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("rom", type=Path)
    cli.add_argument("checkpoints", nargs="+", type=Path)
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--scratch", type=Path, help="Temporary directory on the same volume as the ROM")
    args = cli.parse_args()
    rom = args.rom.resolve(strict=True)
    with rom.open("rb") as fp:
        if hashlib.file_digest(fp, "sha256").hexdigest() != RETAIL_SHA256:
            cli.error("The ROM must match the Japanese revision 1 input.")
    if len(args.checkpoints) < 2:
        cli.error("Supply checkpoints from at least two independent saved towns.")
    mask = bytearray(b"\xff" * 960)
    structures = set()
    configurations = set()
    for path in args.checkpoints:
        checkpoint = path.resolve(strict=True)
        with tempfile.TemporaryDirectory(dir=args.scratch or rom.parent) as td:
            folder = Path(td).resolve()
            cmd = [sys.executable, "-B", str(Path(__file__).resolve()), "--worker",
                   str(rom), str(checkpoint), str(folder)]
            child = subprocess.Popen(cmd)
            try:
                if child.wait():
                    raise RuntimeError(f"Could not characterize {checkpoint.name}")
                result = json.loads((folder/"result.json").read_text(encoding="utf-8"))
            finally:
                # Windows DeSmuME can place its battery next to the interpreter.
                battery = Path(sys.executable).parent/f"outdoor-geometry-{child.pid}.dsv"
                battery.unlink(missing_ok=True)
            for i, value in enumerate(bytes.fromhex(result["soil"])):
                mask[i] &= value
            structures.update(result["structures"])
            configurations.add(tuple(result["structures"]))
    if len(configurations) < 2:
        cli.error("Supply outdoor checkpoints with at least two different building configurations.")
    geometry = {"soilRows": [mask[i:i+10].hex() for i in range(0, 960, 10)],
                "structures": sorted(structures)}
    args.output.write_text(json.dumps(geometry, indent=2) + "\n", encoding="utf-8")
    print(f"{sum(b.bit_count() for b in mask)} confirmed cells. Mask SHA-256 {hashlib.sha256(mask).hexdigest()}")


if __name__ == "__main__":
    main()
