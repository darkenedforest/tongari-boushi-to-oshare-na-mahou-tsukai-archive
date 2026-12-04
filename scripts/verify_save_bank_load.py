"""Cold-boot the v2.81 game with a disposable edited save and verify native bank reads.

First export the fixture with the optional input and output arguments of
test_savefile_roundtrip.mjs. The test marker town is Aster; the wallet is 54,321.
Requires the Python DeSmuME binding. Run separately for each source save.
"""
import argparse
import hashlib
import os
from multiprocessing import get_context
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

from desmume.controls import Keys, keymask
from desmume.emulator import DeSmuME, DeSmuME_Date, StartFrom


def _cold_boot(rom: Path, source: Path, expected_banks: str, stem: str) -> None:
    with rom.open("rb") as fp:
        digest = hashlib.file_digest(fp, "sha256").hexdigest()
    if digest != "151b77c13a7753733d6552e2ace1ae106f15f51230d0653ebe2d96a5264e5292":
        raise ValueError("Use the English Nintendo DS v2.81 image for these native addresses.")
    data = source.read_bytes()
    if len(data) == 0x80000 + 122 and data.endswith(b"|-DESMUME SAVE-|"):
        data = data[:0x80000]
    if len(data) != 0x80000:
        raise ValueError("Expected a 512 KiB save or its DeSmuME wrapper.")
    if len(expected_banks) != 3 or any(c not in "AB" for c in expected_banks):
        raise ValueError("Pass the expected physical header, world and last-player banks as three A/B letters.")

    # DeSmuME on Windows can use the interpreter's directory for Battery.
    # Unique basenames isolate simultaneous cold-boot tests.
    with TemporaryDirectory(dir=rom.parent) as scratch:
        tmp = Path(scratch)
        cart = tmp / (stem + ".nds")
        os.link(rom, cart)
        save = tmp / (stem + ".sav")
        save.write_bytes(data)
        previous = Path.cwd()
        os.chdir(tmp)
        emulator = DeSmuME()
        try:
            emulator.open(str(cart))
            emulator.volume_set(0)
            if not emulator.backup.import_file(str(save)):
                raise RuntimeError("Could not import the test battery save")
            emulator.reset()
            emulator.movie.record(str(tmp / "input.dsm"), "DS save bank verification",
                                  start_from=StartFrom.START_SRAM,
                                  rtc_date=DeSmuME_Date(2026, 11, 27, 10, 5, 19, 0))
            mem = emulator.memory
            u, regs = mem.unsigned, mem.register_arm9
            reads, selectors = {}, []

            def read_bank(_address, _size):
                size, offset = regs.r2 & 0xffffffff, regs.r0 & 0xffffffff
                if size in (0x14, 0x1cddc, 0x22f8):
                    reads[size] = offset

            def read_selector(_address, _size):
                ptr = regs.r0 & 0xffffffff
                selectors.append(bytes(u[ptr+0x10:ptr+0x12]))

            mem.register_exec(0x0209bb68, read_bank, 2)
            mem.register_exec(0x0209ba06, read_selector, 2)
            for frame in range(6000):
                emulator.input.keypad_update(keymask(Keys.KEY_A) if frame >= 300 and frame % 80 < 5 else 0)
                emulator.cycle(False)
                if frame % 10 or len(reads) < 3:
                    continue
                world = u.read_long(0x020a3d1c)
                player = u.read_long(0x020a3d10)
                if not all(0x02000000 <= ptr < 0x023e0000 for ptr in (world, player)):
                    continue
                if u.read_long(player+0x1e0) != 54321:
                    continue
                if bytes(u[world+0x46a:world+0x474]) != "Aster".encode("utf-16le"):
                    continue
                assert selectors and selectors[0] == data[16:18]
                index = data[16] >> 6
                for label, size, local in zip(expected_banks, (0x14, 0x1cddc, 0x22f8),
                                              (0, 0x14, 0x1cdf0 + index * 0x22f8)):
                    assert reads[size] == (0x100 if label == "A" else 0x40000) + local, reads
                print(f"Native load matched {expected_banks}, town and wallet at refresh {frame}.")
                return
            raise RuntimeError("Expected town and wallet were not observed in the game's live save structures")
        finally:
            if emulator.movie.is_recording():
                emulator.movie.stop()
            emulator.destroy()
            os.chdir(previous)


def verify(rom: Path, source: Path, expected_banks: str) -> None:
    stem = "ds-bank-test-" + uuid4().hex
    # The native Windows DLL can keep the battery file open until process exit.
    # The supervisor cleans its own unique battery after that handle is closed.
    child = get_context("spawn").Process(target=_cold_boot, args=(rom, source, expected_banks, stem))
    child.start()
    try:
        child.join()
        if child.exitcode != 0:
            raise RuntimeError("Native verification failed")
    finally:
        if child.is_alive():
            child.terminate()
            child.join()
        (Path(sys.executable).resolve().parent / (stem + ".dsv")).unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("edited_save", type=Path)
    parser.add_argument("banks", help="Physical header, world and current-player banks in order, e.g. AAB.")
    args = parser.parse_args()
    verify(args.rom.resolve(), args.edited_save.resolve(), args.banks)
