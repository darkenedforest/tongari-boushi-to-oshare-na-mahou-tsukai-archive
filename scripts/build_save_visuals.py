"""Build the save editor's icon atlases and their native item/resident bindings.

Usage: python scripts/build_save_visuals.py "path/to/clean Rev 1.nds"
Requires Pillow, ndspy and the archive's existing translation-source checkout.
"""
import argparse
import hashlib
import json
import mmap
from pathlib import Path
import struct
import sys

from ndspy import fnt
from PIL import Image

SITE = Path(__file__).resolve().parents[1]
SOURCE = SITE.parent / 'Tongari boushi translation app claude'
sys.path.insert(0, str(SOURCE))
from src.archive import lzs, reso
from src.translator._sprite_decode import compose_ncer_cell, compose_nscr_screen, parse_ncer, parse_ncgr, parse_nclr, parse_nscr

RETAIL = 'f23309b01a333c97fd6da0af64ddc1190f9c61e0d6b4ac2ec5460d59103c9386'
CELL = 32
COLUMNS = 16


def members(data):
    return [data[e.data_offset:e.data_offset + e.length] for e in reso.parse(data)]


class Retail:
    def __init__(self, game):
        if hashlib.sha256(game).hexdigest() != RETAIL:
            raise ValueError('Expected the original Japanese DS revision 1 cartridge')
        self.game = game
        start, size, allocation, length = struct.unpack_from('<4I', game, 0x40)
        self.names = fnt.load(game[start:start + size])
        self.files = list(struct.iter_unpack('<II', game[allocation:allocation + length]))
        self.checked = set()

    def get(self, name):
        a, b = self.files[self.names.idOf(name)]
        return self.game[a:b]

    def verify_model_input(self, source_path):
        if source_path in self.checked:
            return
        if not source_path.startswith('extracted/nds/data/'):
            raise ValueError(f'Unexpected model source {source_path}')
        actual = self.get(source_path[len('extracted/nds/data/'):])
        if actual != (SOURCE / source_path).read_bytes():
            raise ValueError(f'3D export source differs from original ROM: {source_path}')
        self.checked.add(source_path)


def bag_images(graphics, colors):
    # The retail item OBJ uses a single 32x32 8bpp object, with 8x8 tiles
    # arranged left to right, then top to bottom. Palette index zero is clear.
    palette = [0, 0, 0] + [v for color in colors[1:] for v in color]
    for data in graphics:
        chars = parse_ncgr(data)
        if chars.bpp != 8 or len(chars.tile_data) != 1024 or not chars.tiled:
            raise ValueError('Unexpected bag icon format')
        image = Image.new('P', (CELL, CELL))
        for i in range(16):
            tile = Image.frombytes('P', (8, 8), bytes(chars.get_tile_pixels(i)))
            image.paste(tile, (i % 4 * 8, i // 4 * 8))
        image.putpalette(palette)
        image.info['transparency'] = 0
        yield image.convert('RGBA')


def resident_images(rows):
    # Overlay 59 loads cell bank 0 and palette 1. It computes the member as
    # 2 + (speaker ID - 1000); ordinal 140 draws the native vacant-slot mark.
    cell, palette = parse_ncer(rows[0]), parse_nclr(rows[1])
    if len(cell.cells) != 1 or len(palette.colors) != 16 or len(rows) != 143:
        raise ValueError('Unexpected ranking-emblem bank')
    for data in rows[2:]:
        yield compose_ncer_cell(cell.cells[0], parse_ncgr(data), palette, cell.mapping_type)


def write_atlas(name, images):
    images = list(images)
    page = Image.new('RGBA', (CELL * COLUMNS, CELL * ((len(images) + COLUMNS - 1) // COLUMNS)))
    for i, image in enumerate(images):
        if image.size != (CELL, CELL):
            raise ValueError(f'Unexpected dimensions for {name} tile {i}')
        page.paste(image, (i % COLUMNS * CELL, i // COLUMNS * CELL))
    path = SITE / 'public/images/save-editor' / (name + '.png')
    path.parent.mkdir(parents=True, exist_ok=True)
    # Both banks use one DS palette. Preserve that palette's exact RGBA
    # values and pack each pixel as one index for the browser.
    counts = page.getcolors(maxcolors=256)
    if counts is None:
        raise ValueError(f'Unexpected number of palette colors in {name}')
    colors = sorted(color for _, color in counts)
    indexes = {color: i for i, color in enumerate(colors)}
    packed = Image.frombytes('P', page.size, bytes(indexes[c] for c in getattr(page, 'get_flattened_data', page.getdata)()))
    packed.putpalette([channel for c in colors for channel in c[:3]])
    packed.save(path, transparency=bytes(c[3] for c in colors), optimize=True)
    with Image.open(path) as saved:
        assert saved.convert('RGBA').tobytes() == page.tobytes()
    return {'file': path.relative_to(SITE / 'public').as_posix(),
            'revision': hashlib.sha256(path.read_bytes()).hexdigest()[:12],
            'width': page.width, 'height': page.height, 'count': len(images)}


def item_bindings(db):
    # ARM9 0200BCDC finds a twelve-byte global.lzs member-7 record by the
    # stored item ID, then 02052C54 reads its icon. Positional item-name IDs
    # in the archive include the 22 internal dummy records, which have no icon.
    encoding = json.loads((SITE / 'public/data/inventory_encoding.json').read_text(encoding='utf8'))
    ids = {stored: int(iid) for iid, stored in encoding['mapping_iid_to_stored'].items()}
    icons = [-1] * (max(ids.values()) + 1)
    crafted = []
    offsets = struct.unpack_from('<39I', db, 4)
    counts = struct.unpack_from('<39I', db, 160)
    seen = set()
    assert struct.unpack_from('<I', db)[0] == 39
    for offset, count in zip(offsets, counts):
        for n in range(count):
            start = offset + 12*n
            stored, flags = struct.unpack_from('<HH', db, start)
            if stored in seen or stored not in ids:
                raise ValueError(f'Unmapped or repeated stored item {stored}')
            seen.add(stored)
            iid = ids[stored]
            icons[iid] = flags & 0x7ff
            if icons[iid] >= 656:
                raise ValueError(f'Invalid icon in item {stored}')
            if db[start+5] == 0x23 and db[start+9] & 15 == 1:
                crafted.append(iid)
    assert len(seen) == 3324 and set(ids) - seen == set(range(10000, 10022))
    return ids, icons, crafted


def thumbnails(rom, ids):
    # The existing v2 gallery exporter records the native qpath for the model
    # and each alias, and the actual texture bank used by each material.
    exports = json.loads((SOURCE / 'notes/3d_models_v2/_INDEX_v2.json').read_text(encoding='utf8'))
    by_path = {entry['qpath']: model for model in exports['models']
               for entry in [model, *model.get('aliases', [])]}
    native_root = 'extracted/nds/data/'
    corrections_path = SITE / 'public/data/3d-binding-corrections.json'
    corrections = (json.loads(corrections_path.read_text(encoding='utf8'))['models']
                   if corrections_path.is_file() else {})
    texture_banks = {}

    def member(bank, row):
        if bank not in texture_banks:
            texture_banks[bank] = members(rom.get(bank))
        return texture_banks[bank][row]

    def image(key, paired_banks, row):
        corrected = corrections.get(key)
        if corrected and corrected.get('verified'):
            # The corrected exporter may split aliases that looked alike with
            # its older material binding. Follow its exact native source key.
            rom.verify_model_input(native_root + key.split('#')[0])
            for binding in corrected['materials']:
                bank = binding['container'].removeprefix(native_root)
                n = binding['member'][0]
                if bank not in paired_banks or n != row:
                    if not any(member(bank,n) == member(expected,row) for expected in paired_banks):
                        return None
            actual = Path(corrected['thumbnail'])
            if actual.parts[:2] != ('images', '3d') or '..' in actual.parts or actual.suffix != '.png':
                raise ValueError(f'Invalid corrected preview path for {key}')
            with Image.open(SITE/'public'/actual) as image:
                if image.size != (192,192):
                    raise ValueError(f'Unexpected corrected preview dimensions for {key}')
                if image.convert('RGBA').getbbox() is None:
                    return None
            return actual.relative_to('images/3d').with_suffix('').as_posix()

        model = by_path.get(native_root + key)
        if not model or model['unresolved'] or model['texture_count'] == 0:
            return None
        rom.verify_model_input(native_root + key.split('#')[0])
        rom.verify_model_input(model['qpath'].split('#')[0])
        for source in model['sources'].values():
            rom.verify_model_input(source[0])
            actual_bank = source[0][len(native_root):]
            if not (actual_bank in paired_banks and source[1] == row):
                value = member(actual_bank, source[1])
                if not any(value == member(expected, row) for expected in paired_banks):
                    # A legacy gallery fallback can select the same named
                    # material on a different item or resident. Its thumbnail
                    # cannot identify this particular save-file entry.
                    return None
        ref = f"{model['category']}/{model['id']}"
        path = SITE / 'public/images/3d' / (ref + '.png')
        if path.read_bytes() != (SOURCE / model['thumb_path']).read_bytes():
            raise ValueError(f'Unverified thumbnail {ref}')
        with Image.open(path) as png:
            if png.size != (192, 192):
                raise ValueError(f'Unexpected thumbnail dimensions for {ref}')
            if png.convert('RGBA').getbbox() is None:
                return None
        return ref

    # The retail shop asks for model/item/shop.ofs and its texture companion
    # using the u16 at the front of the actual item token (overlay 141 at
    # 021AA0FEâ€“021AA118 and 021AA16Aâ€“021AA180). The first embedded model is
    # the default, unmodified item; generated character outfits aren't used.
    merchandise = {}
    for stored, iid in ids.items():
        if 10000 <= stored <= 10021:
            continue
        ref = image(f'model/item/shop.ofs#{stored}#0', ['model/item/Tshop.ofs'], stored)
        if ref:
            merchandise[iid] = ref

    furniture = {}
    for stored in range(3030, 3030 + 908):
        ref = image(f'model/item/room.ofs#{stored}#0', ['model/item/Troom.ofs'], stored)
        if ref:
            furniture[ids[stored]] = ref
    assert len(furniture) == 908
    characters = {}
    groups = [(1000, 140, 'npc', 'npc', 'tnpc', 'tfnpc'),
              (2000, 33, 'npc', 'npccmn', 'tnpccmn', 'tfnpccmn'),
              (3000, 13, 'npc', 'npcguest', 'tnpcguest', 'tfnpcguest'),
              (4000, 66, 'uma', 'uma', 'tuma', 'tfuma')]
    for first, count, role, bank, body, face in groups:
        paired = [f'model/{role}/tex/def/{body}.ofs', f'model/{role}/tex/face/{face}.ofs']
        for i in range(count):
            ref = image(f'model/{role}/model/{bank}.ofs#{i}', paired, i)
            if ref:
                characters[first+i] = ref
    # Each town resident has a named export, even where two meshes share
    # geometry. Don't silently swap that person for a different model.
    assert all(1000+i in characters for i in range(140))
    return furniture, characters, merchandise


def surface_swatches(rom, ids):
    # 0206E47Aâ€“E484 subtracts the base ID for category 27 from the installed
    # item ID. 0206E4DAâ€“E4E2 passes that member index to the Thome loader.
    rows = members(rom.get('model/item/Thome.ofs'))
    textures = json.loads((SITE/'public/data/3d-textures.json').read_text(encoding='utf8'))
    result = {}
    from src.translator.btx0_decode import parse_btx0, decode_texture
    for group, first, count in [('r_wall00', 4410, 87), ('r_floor00', 4590, 88)]:
        pool = next(row for row in textures['pools'] if row['key'] == f'model__item__Thome.ofs|{group}')
        by_member = {row['e']: row for row in pool['items']}
        for stored in range(first, first+count):
            member = stored - 4410
            row = by_member[member]
            data = rows[member]
            if lzs.is_lzs(data):
                data = lzs.decompress(data)
            if data[:4] == b'RESO':
                data = members(data)[0]
            texture = parse_btx0(data)
            entry, = texture.textures
            assert entry.name == group and (entry.width, entry.height) == (row['w'],row['h'])
            native = decode_texture(texture, entry).convert('RGBA')
            with Image.open(SITE/'public/3d-tex'/row['f']) as existing:
                if native.tobytes() != existing.convert('RGBA').tobytes():
                    raise ValueError(f'Original surface pixels differ for item {stored}')
            result[ids[stored]] = {'file': row['f'], 'width': entry.width, 'height': entry.height}
    return result


def write_mail_art(rom):
    output = SITE/'public/images/save-editor'
    for bank, filename in [('letter.lzs', 'letter-paper.png'), ('bbs.lzs', 'bulletin-board.png')]:
        tiles, colors, screen, *_ = members(lzs.decompress(rom.get(bank)))
        image = compose_nscr_screen(parse_nscr(screen), parse_ncgr(tiles), parse_nclr(colors))
        if image.size != (256, 192):
            raise ValueError(f'Unexpected native stationery bounds for {bank}')
        image.save(output/filename, optimize=True)
    rows = members(lzs.decompress(rom.get('2d/status/letter.lzs')))
    cells = parse_ncer(rows[1])
    image = compose_ncer_cell(cells.cells[0], parse_ncgr(rows[2]), parse_nclr(rows[3]), cells.mapping_type)
    image.crop(image.getchannel('A').getbbox()).save(output/'mail-scroll.png', optimize=True)


def build(path):
    with path.open('rb') as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as game:
        rom = Retail(game)
        global_rows = members(lzs.decompress(rom.get('global.lzs')))
        ids, icons, crafted = item_bindings(global_rows[7])
        item_atlas = write_atlas('items', bag_images(members(rom.get('item/itemicon.ofs')),
                                                     parse_nclr(global_rows[5]).colors))
        resident_atlas = write_atlas('residents', resident_images(members(rom.get('trendranking/npcicon.ofs'))))
        write_mail_art(rom)
        # The profile license draws cell zero of this star row for one star.
        profile = members(lzs.decompress(rom.get('makeprofile.lzs')))
        cells = parse_ncer(profile[15])
        star = compose_ncer_cell(cells.cells[0], parse_ncgr(profile[16]), parse_nclr(profile[14]), cells.mapping_type)
        assert star.size == (16, 16) and sum(star.getchannel('A').histogram()[1:]) == 58
        star_path = SITE / 'public/images/save-editor/star.png'
        star.save(star_path, optimize=True)
        star_revision = hashlib.sha256(star_path.read_bytes()).hexdigest()[:12]
        furniture, characters, merchandise = thumbnails(rom, ids)
        data = {'itemAtlas': item_atlas, 'residentAtlas': resident_atlas,
                'itemIcons': icons, 'variantItems': sorted(crafted), 'starRevision': star_revision,
                'furniture': furniture, 'characters': characters, 'merchandise': merchandise, 'surfaces': surface_swatches(rom, ids)}
    path = SITE / 'public/data/save_visuals.json'
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf8')
    print(f'{sum(icon >= 0 for icon in icons)} bag bindings, {len(furniture)} furniture previews, '
          f'{len(characters)} character previews, {resident_atlas["count"]-1} resident emblems, '
          f'{len(merchandise)} shop models, {len(data["surfaces"])} surface swatches')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rom', type=Path)
    build(parser.parse_args().rom)
