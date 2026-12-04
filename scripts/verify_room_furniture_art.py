"""Verify tight bounds, source footprint spans and packed views for the room editor."""
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

SITE = Path(__file__).resolve().parents[1]


def verify():
    data = json.loads((SITE/'public/data/save_room_art.json').read_text(encoding='utf8'))
    rules = json.loads((SITE/'src/data/room_placement_rules.json').read_text(encoding='utf8'))
    first = data['firstId']
    assert first == 3030
    flags = next(record['rules'] for record in rules['categories'] if record['first'] == first)
    assert len(data['sprites']) == len(data['pages']) == len(flags) == 908
    bed_views = []
    for index, views in enumerate(data['sprites']):
        assert len(views) == 4
        stored = first + index
        page = data['pages'][index]
        assert page['file'] == f'images/room-art/furniture-{stored}.webp'
        file = SITE/'public'/page['file']
        assert hashlib.sha256(file.read_bytes()).hexdigest()[:16] == page['revision']
        with Image.open(file) as source:
            image = source.convert('RGBA')
        assert image.size == (page['width'], page['height'])
        rectangles = []
        shape = int(flags[index],16) >> 2
        for direction, (p,x,y,w,h) in enumerate(views):
            assert p == index and x >= 2 and y >= 2
            assert x+w <= image.width-2 and y+h <= image.height-2
            cols = 2 if shape == 3 or (shape == 2 and direction % 2 == 0) else 1
            rows = 2 if shape == 3 or (shape == 2 and direction % 2 == 1) else 1
            assert 0 < w <= cols*64 and 0 < h <= rows*64
            for left,top,right,bottom in rectangles:
                assert x+w <= left or x >= right or y+h <= top or y >= bottom
            rectangles.append((x,y,x+w,y+h))
            sprite = image.crop(rectangles[-1])
            assert sprite.getchannel('A').getbbox() == (0,0,w,h)
            if stored == 3904:
                assert w >= 60*cols and h >= 60*rows
                # Undo the saved quarter turn. Each pillow should align with
                # the as-authored direction-zero pillow in the resulting view.
                normalized = np.rot90(np.asarray(sprite), -direction)
                preview = Image.fromarray(normalized).resize((64,32), Image.Resampling.BILINEAR)
                bed_views.append(np.array(preview, dtype=float))
    assert len(bed_views) == 4
    for view in bed_views[1:]:
        def color_error(reference):
            diff = (view-reference)[6:27,4:60,:3]
            return np.linalg.norm(diff,axis=2).mean()
        assert color_error(bed_views[0]) + 8 < color_error(bed_views[0][:,::-1])
    print('908 original furniture models; 3,632 tightly bounded directional views; four 60s Bed pillow orientations verified.')


if __name__ == '__main__':
    verify()
