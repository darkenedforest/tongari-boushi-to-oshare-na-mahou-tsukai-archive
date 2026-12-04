"""Extract wizard-license badge tiers and stationery from the original DS Rev 1 artwork."""
import argparse
from pathlib import Path

from original_ds_resources import open_retail, lzs, reso
from src.translator._sprite_decode import compose_ncer_cell, parse_ncgr, parse_ncer, parse_nclr


def extract(rom_path):
    with open_retail(rom_path) as (rom, files):
        start, end = files['makeprofile.lzs']
        bank = lzs.decompress(rom[start:end])
    rows = reso.parse(bank)
    def row(index):
        entry = rows[index]
        return bank[entry.data_offset:entry.data_offset + entry.length]

    cells = parse_ncer(row(12))
    graphics, palette = parse_ncgr(row(13)), parse_nclr(row(14))
    assert len(cells.cells) == 5
    output = Path(__file__).resolve().parents[1] / 'public/images/save-editor'
    # An unobstructed 16px diamond repeat to the left of the retail portrait.
    paper_cells = parse_ncer(row(0))
    sheet = compose_ncer_cell(paper_cells.cells[0], parse_ncgr(row(1)), parse_nclr(row(2)),
                             paper_cells.mapping_type)
    paper = sheet.crop((5, 98, 21, 114))
    assert paper.size == (16, 16) and paper.getchannel('A').getextrema() == (255, 255)
    paper.save(output / 'license-paper.png', optimize=True)
    for tier, cell in enumerate(cells.cells, 1):
        image = compose_ncer_cell(cell, graphics, palette, cells.mapping_type)
        image.save(output / f'license-badge-{tier}.png', optimize=True)


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('rom', type=Path)
    extract(args.parse_args().rom)
