from pathlib import Path
from collections import defaultdict
from dataclasses import dataclass
import hashlib
import mmap
import struct
import sys
from contextlib import contextmanager
from ndspy import fnt

RETAIL_SHA = 'f23309b01a333c97fd6da0af64ddc1190f9c61e0d6b4ac2ec5460d59103c9386'
TRANSLATION = Path(__file__).resolve().parents[2] / 'Tongari DS3 next release'
sys.path.insert(0, str(TRANSLATION))
from src.archive import reso, lzs
from src.translator._resc_v311_writer import _parse_entry_header

@contextmanager
def open_retail(path):
    with Path(path).open('rb') as source, mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as data:
        if hashlib.sha256(data).hexdigest() != RETAIL_SHA:
            raise ValueError('Expected the original Japanese Rev 1 cartridge.')
        names, names_length, fat, fat_length = struct.unpack_from('<4I', data, 0x40)
        directory = fnt.load(data[names:names+names_length])
        files = {}
        for fid, (start, end) in enumerate(struct.iter_unpack('<II', data[fat:fat+fat_length])):
            filename = directory.filenameOf(fid)
            if filename:
                if not 0 <= start <= end <= len(data):
                    raise ValueError(f'Invalid FAT extent for {filename}')
                files[filename] = (start, end)
        yield data, files

@dataclass
class Resource:
    path: tuple
    tag: str
    data: bytes

def members(data):
    if data[:4] == b'RESO':
        return [(e.index, e.type_tag, e.data_offset, e.length) for e in reso.parse(data) if e.length]
    if data[:4] == b'RESC' and data[8:12] == b'3.11':
        count, = struct.unpack_from('<I', data, 4)
        result = []
        for i in range(count):
            entry = _parse_entry_header(data, i)
            if entry['length']:
                tag = entry['subtype_tag'].strip(b'\0').decode('ascii', 'replace')
                result.append((i, tag, entry['offset'], entry['length']))
        return result
    return None

def leaves(data, path=(), tag=''):
    if data[:4] in (b'1.00', b'1.10') and data[16:17] == b'\x11':
        data = lzs.decompress_lz11(data[16:])
    children = members(data)
    if children is None:
        yield Resource(path, tag, data)
        return
    for index, child_tag, offset, length in children:
        if not 0 <= offset <= offset+length <= len(data):
            raise ValueError(f'Invalid member {path + (index,)} of {len(data)} bytes')
        yield from leaves(data[offset:offset+length], path + (index,), child_tag)
