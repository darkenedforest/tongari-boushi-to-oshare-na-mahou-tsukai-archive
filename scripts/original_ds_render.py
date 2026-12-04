"""Decode original Nitro cell, screen and animation resources for the DS archive."""
import io
import math
import struct
import numpy as np
from PIL import Image
from src.translator import _sprite_decode as sp


def encode(image, **options):
    stream = io.BytesIO()
    image.save(stream, format='PNG', **options)
    return stream.getvalue()


def pixels(graphic):
    data = np.frombuffer(graphic.tile_data, dtype=np.uint8)
    if graphic.bpp == 4:
        data = np.stack((data & 15, data >> 4), axis=1).reshape(-1)
    return data


def colour(indices, palette, opaque):
    colours = np.array(palette, dtype=np.uint8)
    if indices.max(initial=0) >= len(colours):
        raise ValueError('Referenced color is absent from the bound palette')
    rgba = np.zeros((*indices.shape, 4), dtype=np.uint8)
    rgba[:, :, :3] = colours[indices]
    rgba[:, :, 3] = opaque * 255
    rgba[~opaque] = 0
    return Image.fromarray(rgba)


def plane(graphic, palette, width, height, bank=0):
    px = pixels(graphic)
    if width <= 0 or height <= 0 or width*height != len(px):
        raise ValueError('Tile bank dimensions do not match its native pixels')
    if graphic.tiled:
        px = px.reshape(height//8, width//8, 8, 8).transpose(0, 2, 1, 3)
    idx = px.reshape(height, width)
    return colour(idx, palette.bank_colors(bank) if graphic.bpp == 4 else palette.colors, idx != 0)


def screen(raw, graphic, palette):
    width, height = struct.unpack_from('<HH', raw, 0x18)
    mode, layout = struct.unpack_from('<HH', raw, 0x1c)
    size, = struct.unpack_from('<I', raw, 0x20)
    if width==0 or height==0 or width%8 or height%8 or layout != 0 or size != width*height//32:
        raise ValueError('Tile map is not the native 16-bit text BG format')
    tiles = pixels(graphic).reshape(-1,8,8)
    entries = np.frombuffer(raw, dtype='<u2', count=size//2, offset=0x24)
    tile = entries & 1023
    if tile.max(initial=0) >= len(tiles):
        raise ValueError('Map references tiles outside this bank')
    plane = tiles[tile].copy()
    h, v = (entries & 1024)!=0, (entries & 2048)!=0
    plane[h] = plane[h, :, ::-1]
    plane[v] = plane[v, ::-1, :]
    opaque = plane != 0
    if graphic.bpp == 4:
        banks = entries >> 12
        rgb = []
        for i in range(int(banks.max())+1):
            colours = palette.bank_colors(i)
            if len(colours) < 16:
                colours = colours + [(0,0,0)] * (16-len(colours))
            rgb.extend(colours[:16])
        plane = plane.astype('u2') + (banks.astype('u2')*16)[:,None,None]
    else:
        rgb = palette.colors
    def assemble(data):
        return data.reshape(height//8,width//8,8,8).transpose(0,2,1,3).reshape(height,width)
    return colour(assemble(plane), rgb, assemble(opaque))


def palette_image(palette):
    rgb = np.array(palette.colors, dtype=np.uint8)
    colour_count = len(rgb)
    if not colour_count:
        raise ValueError('Palette is empty')
    columns = min(16,colour_count)
    atlas = np.zeros((math.ceil(colour_count/columns)*columns,4),dtype=np.uint8)
    atlas[:colour_count,:3] = rgb
    atlas[:colour_count,3] = 255
    im = Image.fromarray(atlas.reshape(-1,columns,4))
    return im.resize((im.width*8,im.height*8),resample=Image.Resampling.NEAREST)


def sequences(raw):
    if raw[16:20] != b'KNBA':
        raise ValueError('Missing NANR animation bank')
    base = 24
    count, total, seq, frames, data = struct.unpack_from('<HHIII',raw,base)
    end = 16+struct.unpack_from('<I',raw,20)[0]
    if max(base+seq+16*count,base+frames+8*total,base+data) > end or end>len(raw):
        raise ValueError('NANR section bounds')
    result = []
    for i in range(count):
        n,start,fmt,kind,mode,offset = struct.unpack_from('<HHHHII',raw,base+seq+16*i)
        if fmt>2 or kind!=1 or base+frames+offset+8*n>end:
            raise ValueError('Unsupported animation sequence')
        row = []
        for j in range(n):
            ptr,ticks = struct.unpack_from('<IH',raw,base+frames+offset+j*8)
            p = base+data+ptr
            if p+([2,16,8][fmt])>end:
                raise ValueError('NANR frame bounds')
            cell, = struct.unpack_from('<H',raw,p)
            angle,sx,sy,x,y = 0,4096,4096,0,0
            if fmt==1:
                angle,sx,sy,x,y = struct.unpack_from('<Hii hh',raw,p+2)
            elif fmt==2:
                x,y=struct.unpack_from('<hh',raw,p+4)
            row.append((cell,ticks,x,y,angle,sx,sy))
        result.append((start,mode,row))
    return result


def animation_preview(seq, cells, renders):
    start,mode,frames = seq
    # The frame table is exposed separately. Preview one authored cycle, with
    # each cell transformed about the native origin, including its OAM offsets.
    placed=[]
    visible = frames[start:] if 0 <= start < len(frames) else frames
    if mode in (3,4) and len(visible)>1: visible=visible+visible[-2::-1]
    for cell,ticks,x,y,rot,sx,sy in visible:
        if cell >= len(cells):raise ValueError('Sequence references a missing cell')
        if not ticks:continue
        im=renders[cell]
        c=cells[cell]
        if im is None or sx==0 or sy==0:
            placed.append((Image.new('RGBA',(1,1)),x,y,ticks));continue
        ox=min((o.x for o in c.oams),default=0);oy=min((o.y for o in c.oams),default=0)
        if rot or sx!=4096 or sy!=4096:
            angle=math.tau*rot/65536
            co,si=math.cos(angle),math.sin(angle)
            a,b,cx,d=sx/4096*co,-sy/4096*si,sx/4096*si,sy/4096*co
            pts=[(a*px+b*py,cx*px+d*py) for px in (ox,ox+im.width) for py in (oy,oy+im.height)]
            left=math.floor(min(p[0]for p in pts));top=math.floor(min(p[1]for p in pts))
            width=math.ceil(max(p[0]for p in pts))-left;height=math.ceil(max(p[1]for p in pts))-top
            if max(width,height)>1024 or min(width,height)<=0:raise ValueError('Affine preview exceeds practical dimensions')
            det=a*d-b*cx;aa,bb,cc,dd=d/det,-b/det,-cx/det,a/det
            im=im.transform((width,height),Image.Transform.AFFINE,(aa,bb,aa*left+bb*top-ox,cc,dd,cc*left+dd*top-oy),resample=Image.Resampling.NEAREST)
            ox,oy=left,top
        placed.append((im,x+ox,y+oy,ticks))
    if not placed:
        raise ValueError('Sequence contains no displayable frames')
    x0=min(x for _,x,_,_ in placed); y0=min(y for _,_,y,_ in placed)
    w=max(x+im.width for im,x,_,_ in placed)-x0
    h=max(y+im.height for im,_,y,_ in placed)-y0
    if w*h*len(placed)>60_000_000 or max(w,h)>2048:
        raise ValueError('Sequence exceeds practical preview canvas')
    pictures=[]
    for image,x,y,_ in placed:
        canvas=Image.new('RGBA',(w,h));canvas.alpha_composite(image,(x-x0,y-y0));pictures.append(canvas)
    if len(pictures)==1:return encode(pictures[0]),(w,h)
    durations=[max(1,round(f[3]*1000/59.826)) for f in placed]
    return encode(pictures[0],save_all=True,append_images=pictures[1:],duration=durations,loop=0 if mode in (2,4) else 1,disposal=0,blend=0),(w,h)
