#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Model mods made for the PC version of PROTOTYPE, for the PS4 game the port runs (the alpha
mod's models: Alex as the game's earliest footage has him, his claws and ground spikes).

The PC game and the PS4 game read the same Pure3D packages: the same chunks for meshes,
skeletons, materials and animations, byte for byte where neither side changed anything (four of
Alex's six ground spike meshes in a PC mod's alex.p3d are the PS4 file's own bytes). Two things
differ, and they are all this module changes:

  - a texture. The PC keeps a DDS file (chunk 0x19006: DXT1, DXT3 or DXT5), the PS4 a GNF
    (0x19001: BC1, BC2 or BC3, each mip level in whole 32 x 32 tiles, 8 x 8 blocks a tile in
    Morton order). The blocks are the same blocks, so a texture is moved, not compressed again;
    a DDS without its mip levels is given them (Pillow), as every model texture of the game has.
  - a mesh a mod's author made. The exporters behind these mods write a skinned vertex as
    position, normal, weights, bones (40 bytes) and leave half of the layout's fields zero; the
    PS4 game's own meshes are position, normal, tangent, weights, bones (56 bytes) with every
    field set, and its one mesh of 40 bytes (char_spike, the spines) has them set too. Such a
    mesh is written again in the game's layout, its tangents worked out from its triangles and
    texture coordinates the way the game's own come out (checked on the game's meshes: the same
    direction, the same handedness).

A mod's package is not used whole. The game's own package stays the base, and from the mod come
only what its author changed: the textures whose pictures differ from the game's (one the mod
did not touch stays the PS4's, which is the sharper), the materials, the meshes that are not the
game's bytes, and an animation whose length differs from the game's of the same name (the PC's
own animations differ from the PS4's by a rounding step in some of their keys; those stay the
game's), and that one as the game's own copy when the mod only put another animation under
its name.
Everything else of the package, and every other package, is the game's.

Nothing of a mod is part of the port: its files are read where the player keeps them
(find_sources: a folder of unpacked mods) and the result is written beside the port's other
overrides (THEORDER_FILE_OVERRIDES, scripts/proto_files.py), for loose dumps and for dumps in
archives alike. The game folder and the mods' folders are only read.

    python scripts/proto_models.py <game dir> <out dir> <mods dir> [<mods dir> ...]
"""
import hashlib
import io
import json
import math
from pathlib import Path
import re
import struct
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import proto_files  # noqa: E402  (the game's files, loose or in archives, and the overrides)
from proto_prompts import chunks, pstring  # noqa: E402  (Pure3D chunks)

VERSION = 2  # of this script's output (part of the cache key)

TEXTURE, SHADER, MESH, ANIMATION = 0x19000, 0x11015, 0x10001, 0x121000
SHADER_TEXTURE = 0x11016         # a material's texture parameter: its name, the texture's
PS4_IMAGE, PC_IMAGE, IMAGE_DATA, IMAGE_SOURCE = 0x19001, 0x19006, 0x19002, 0x19003
GROUP, VERTICES, INDICES, LAYOUT = 0x10020, 0x10012, 0x10013, 0x10014
BC1, BC2, BC3 = 35, 36, 37      # a GNF's block formats (sce::Gnm::kSurfaceFormatBc1 ...)
THIN_TILES = 13                 # ... and its tiling: 8 x 8 blocks a tile (kTileModeThin_1dThin)

# A vertex layout's elements by the hash of their names.
POSITION, NORMAL, TANGENT, WEIGHTS, BONES = 0x2c929929, 0xc206bce7, 0xa4176245, 0x49570cfb, 0x73d5cba7
TEXCOORD = 0x00364509
# The PS4 game's two layouts of a skinned vertex (stream 2), each element (hash, data type,
# offset, count, flag) as the game's own packages have them: with tangents (every mesh of Alex
# and his powers) and without (alex_spines' spikes, drawn by char_spike).
SKINNED = ((POSITION, 0, 0, 3, 0), (NORMAL, 0, 12, 3, 1), (TANGENT, 0, 24, 4, 1), (WEIGHTS, 0, 40, 3, 1), (BONES, 7, 52, 4, 0))
SKINNED_PLAIN = ((POSITION, 0, 0, 3, 0), (NORMAL, 0, 12, 3, 1), (WEIGHTS, 0, 24, 3, 1), (BONES, 7, 36, 4, 0))
PLAIN_PROGRAMS = ('char_spike',)    # the shader programs that read no tangent

# Two pictures are the same when their small copies differ by less than this a channel (of 255):
# the game's own textures, PC against PS4, come to 0 - 1.8; what a mod repainted to 3.8 and up.
SAME_PICTURE = 2.5

# A PC package's file name: (the game's file it changes, under p1/; the textures taken, None for
# all it changed). The effects' package is the PS4's own for all but Alex's own two pictures:
# its particles' sheet is laid out differently on the PS4, and its decals are the PS4's redrawn.
PACKAGES = {
    'alex.p3d': ('art/alex/alex.p3d.rz', None),
    'alex_claws.p3d': ('art/packages/powers/alex_claws/alex_claws.p3d.rz', None),
    'alex_blades.p3d': ('art/packages/powers/alex_blades/alex_blades.p3d.rz', None),
    'alex_hammerfist.p3d': ('art/packages/powers/alex_hammerfist/alex_hammerfist.p3d.rz', None),
    'alex_whipfist.p3d': ('art/packages/powers/alex_whipfist/alex_whipfist.p3d.rz', None),
    'alex_musclemass.p3d': ('art/packages/powers/alex_musclemass/alex_musclemass.p3d.rz', None),
    'alex_armour.p3d': ('art/packages/powers/alex_armour/alex_armour.p3d.rz', None),
    'alex_shield.p3d': ('art/packages/powers/alex_shield/alex_shield.p3d.rz', None),
    'alex_parasite.p3d': ('art/packages/powers/alex_parasite/alex_parasite.p3d.rz', None),
    'startup_effects.p3d': ('art/startup_effects.p3d.rz', ('tendril_color.dds', 'whip_spike_c.dds')),
    'permanentcharacterspackage.p3d': (HUNTERS := 'art/packages/missions/PermanentCharactersPackage/PermanentCharactersPackage.p3d.rz', None),
}
# The packages many things share (the hunter's is the helicopter pad's and the drone's too, and
# the PC's copies of those are half the PS4's size): from a mod of one of them only what its
# changed meshes draw is taken, the materials they name and the textures those name.
DRAWN = (HUNTERS,)
# What a player may choose between the variants a mod comes in (find_sources), and the packages
# that are used only with a choice ({the game's file: (the option, its value)}).
OPTIONS = {'sweater': 'unzipped', 'pose': 'alpha', 'jeans': 'blue', 'hunters': 'alpha'}
CHOSEN = {HUNTERS: ('hunters', 'alpha')}
LARGEST = 64 << 20              # a package larger than this is not a model mod's


# ---- chunks

def _chunk(cid, head, children=b''):
    return struct.pack('<III', cid, 12 + len(head), 12 + len(head) + len(children)) + head + children


def _raw_pstring(data, pos):
    """The bytes of a Pure3D string (its length byte and all) at `pos`."""
    return data[pos:pos + 1 + data[pos]]


def _name(data, cid, pos):
    """A top-level chunk's name (an animation's comes after its version)."""
    try:
        return pstring(data, pos + (16 if cid == ANIMATION else 12))[0]
    except IndexError:
        return ''


def _top(data):
    """[(id, name, the chunk's bytes)] of a package's top-level chunks, in order."""
    if data[:4] != b'P3D\xff' or len(data) < 12:
        raise ValueError('not a Pure3D package')
    out = [(cid, _name(data, cid, pos), data[pos:pos + total]) for cid, pos, header, total in chunks(data, 12, len(data))]
    if sum(len(c) for _, _, c in out) != len(data) - 12:
        raise ValueError('the package\'s chunks do not add up to its size')
    return out


def _package(parts):
    body = b''.join(parts)
    return b'P3D\xff' + struct.pack('<II', 12, 12 + len(body)) + body


# ---- textures

_MORTON = [((i & 1) | ((i >> 2) & 1) << 1 | ((i >> 4) & 1) << 2,
            ((i >> 1) & 1) | ((i >> 3) & 1) << 1 | ((i >> 5) & 1) << 2) for i in range(64)]


def _power_of_two(n):
    return n > 0 and not n & (n - 1)


def dds_levels(dds):
    """(format, width, height, [each stored level's blocks]) of a DDS file of DXT1, DXT3 or DXT5."""
    if dds[:4] != b'DDS ' or len(dds) < 128:
        raise ValueError('not a DDS file')
    height, width = struct.unpack_from('<II', dds, 12)
    count = struct.unpack_from('<I', dds, 28)[0]
    fmt = {b'DXT1': BC1, b'DXT2': BC2, b'DXT3': BC2, b'DXT4': BC3, b'DXT5': BC3}.get(dds[84:88])
    if fmt is None:
        raise ValueError(f'a DDS of {dds[84:88]!r}, not DXT1, DXT3 or DXT5')
    if not (_power_of_two(width) and _power_of_two(height) and 4 <= width <= 4096 and 4 <= height <= 4096):
        raise ValueError(f'a DDS of {width} x {height}')
    size = 8 if fmt == BC1 else 16
    levels, at, w, h = [], 128, width, height
    for _ in range(max(1, min(count, 13))):
        n = max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * size
        if at + n > len(dds):
            break
        levels.append(dds[at:at + n])
        at += n
        if w == 1 and h == 1:
            break
        w, h = max(1, w // 2), max(1, h // 2)
    if not levels:
        raise ValueError('a DDS without its picture')
    return fmt, width, height, levels


def _level_count(width, height):
    return max(width, height).bit_length()


def _dds_file(fmt, width, height, blocks):
    """One level's blocks as a DDS file (for Pillow)."""
    four = {BC1: b'DXT1', BC2: b'DXT3', BC3: b'DXT5'}[fmt]
    return struct.pack('<4sIIIIIII44xII4s20xI16x', b'DDS ', 124, 0x1007, height, width, len(blocks), 0, 1,
                       32, 4, four, 0x1000) + blocks


def _blocks(image, fmt):
    """Linear blocks of an RGBA picture whose sides are whole blocks (Pillow's DDS writer)."""
    buffer = io.BytesIO()
    image.save(buffer, format='DDS', pixel_format={BC1: 'DXT1', BC2: 'DXT3', BC3: 'DXT5'}[fmt])
    raw = buffer.getvalue()
    expected = (image.width // 4) * (image.height // 4) * (8 if fmt == BC1 else 16)
    if len(raw) < expected:
        raise ValueError('Pillow wrote no blocks')
    return raw[len(raw) - expected:]


def full_levels(fmt, width, height, levels):
    """`levels` with the mip levels a DDS left out, down to 1 x 1: each made from the top level
    (levels the file has are kept as they are)."""
    wanted = _level_count(width, height)
    if len(levels) >= wanted:
        return levels[:wanted]
    from PIL import Image
    with Image.open(io.BytesIO(_dds_file(fmt, width, height, levels[0]))) as opened:
        top = opened.convert('RGBA')
    out = list(levels)
    for i in range(len(levels), wanted):
        w, h = max(1, width >> i), max(1, height >> i)
        # a level under a block's size is the corner of one block
        small = top.resize((w, h), Image.BOX)
        out.append(_blocks(small.resize((max(4, w), max(4, h)), Image.NEAREST), fmt))
    return out


def tile_level(blocks, width, height, size):
    """A level's linear blocks as the PS4 stores them: whole 32 x 32 tiles (a smaller level in
    the corner of one), 8 x 8 blocks a tile in Morton order."""
    bw, bh = max(1, (width + 3) // 4), max(1, (height + 3) // 4)
    tiles_x, tiles_y = (width + 31) // 32, (height + 31) // 32
    out = bytearray(tiles_x * tiles_y * 64 * size)
    for ty in range(tiles_y):
        for tx in range(tiles_x):
            base = (ty * tiles_x + tx) * 64 * size
            for i, (x, y) in enumerate(_MORTON):
                bx, by = tx * 8 + x, ty * 8 + y
                if bx < bw and by < bh:
                    src = (by * bw + bx) * size
                    out[base + i * size:base + (i + 1) * size] = blocks[src:src + size]
    return bytes(out)


def untile_level(raw, width, height, size):
    """tile_level's opposite: the stored level's linear blocks."""
    bw, bh = max(1, (width + 3) // 4), max(1, (height + 3) // 4)
    tiles_x, tiles_y = (width + 31) // 32, (height + 31) // 32
    out = bytearray(bw * bh * size)
    for ty in range(tiles_y):
        for tx in range(tiles_x):
            base = (ty * tiles_x + tx) * 64 * size
            for i, (x, y) in enumerate(_MORTON):
                bx, by = tx * 8 + x, ty * 8 + y
                if bx < bw and by < bh:
                    dst = (by * bw + bx) * size
                    out[dst:dst + size] = raw[base + i * size:base + (i + 1) * size]
    return bytes(out)


def gnf_info(gnf):
    """(format, width, height, levels, tiling, header size) of a GNF texture."""
    if gnf[:4] != b'GNF ' or len(gnf) < 48:
        raise ValueError('not a GNF')
    words = struct.unpack_from('<8I', gnf, 16)
    return ((words[1] >> 20) & 0x3f, (words[2] & 0x3fff) + 1, ((words[2] >> 14) & 0x3fff) + 1,
            ((words[3] >> 16) & 0xf) + 1, (words[3] >> 20) & 0x1f, struct.unpack_from('<I', gnf, 4)[0] + 8)


def make_gnf(template, fmt, width, height, levels):
    """A GNF texture of `levels` (linear blocks, the whole chain) under `template`: the header of
    one of the game's own mipmapped block textures, whose format, size, level count, pitch and
    lengths are set and whose every other bit stays the game's."""
    size = 8 if fmt == BC1 else 16
    payload = b''.join(tile_level(level, max(1, width >> i), max(1, height >> i), size) for i, level in enumerate(levels))
    head = bytearray(template)
    words = list(struct.unpack_from('<8I', head, 16))
    words[1] = (words[1] & ~(0x3f << 20)) | fmt << 20
    words[2] = (words[2] & ~0x0fffffff) | (width - 1) | (height - 1) << 14
    words[3] = (words[3] & ~(0xf << 16)) | (len(levels) - 1) << 16
    words[4] = (words[4] & ~(0x3fff << 13)) | (max(width, 32) - 1) << 13
    words[7] = len(payload)
    struct.pack_into('<8I', head, 16, *words)
    struct.pack_into('<I', head, 12, len(head) + len(payload))
    return bytes(head) + payload


def _image(texture):
    """(the image chunk's id, the payload: a GNF or a DDS file, the source's chunk or b'') of a
    texture chunk."""
    header, total = struct.unpack_from('<II', texture, 4)
    for cid, pos, h, t in chunks(texture, header, total):
        if cid in (PS4_IMAGE, PC_IMAGE):
            payload, source = None, b''
            for c2, p2, h2, t2 in chunks(texture, pos + h, pos + t):
                if c2 == IMAGE_DATA:
                    payload = texture[p2 + 16:p2 + t2]
                elif c2 == IMAGE_SOURCE:
                    source = texture[p2:p2 + t2]
            if payload is not None:
                return cid, payload, source
    raise ValueError('a texture without its picture')


def gnf_template(package):
    """The header of a mipmapped block texture of `package` (the game's), for make_gnf."""
    for cid, name, chunk in package:
        if cid != TEXTURE:
            continue
        try:
            kind, payload, _ = _image(chunk)
            if kind != PS4_IMAGE:
                continue
            fmt, _, _, levels, tiling, header = gnf_info(payload)
        except (ValueError, struct.error):
            continue
        if fmt in (BC1, BC2, BC3) and levels > 1 and tiling == THIN_TILES and 48 <= header <= len(payload):
            return payload[:header]
    raise ValueError('the game\'s package has no mipmapped texture to take a header from')


def texture_chunk(name_bytes, dds, source, template, largest=None):
    """A PS4 texture chunk named `name_bytes` (a Pure3D string's bytes) from a DDS file; with
    `largest`, without the levels wider or higher than it (its own smaller levels then)."""
    fmt, width, height, levels = dds_levels(dds)
    levels = full_levels(fmt, width, height, levels)
    while largest and max(width, height) > largest and len(levels) > 1:
        levels, width, height = levels[1:], max(1, width // 2), max(1, height // 2)
    gnf = make_gnf(template, fmt, width, height, levels)
    depth = 1 if fmt == BC1 else 8
    image = _chunk(PS4_IMAGE, name_bytes + struct.pack('<7I', 1, width, height, 8, depth, len(levels), 0x1e),
                   _chunk(IMAGE_DATA, struct.pack('<I', len(gnf)) + gnf) + source)
    return _chunk(TEXTURE, name_bytes + struct.pack('<9I', 14000, width, height, 8, depth, 1, 1, 0, 0), image)


def _picture(texture):
    """A texture chunk's top level as a small RGBA picture (rows as stored)."""
    from PIL import Image
    kind, payload, _ = _image(texture)
    if kind == PS4_IMAGE:
        fmt, width, height, _, tiling, header = gnf_info(payload)
        if fmt not in (BC1, BC2, BC3) or tiling != THIN_TILES:
            raise ValueError('a GNF of another kind')
        size = 8 if fmt == BC1 else 16
        stored = ((width + 31) // 32) * ((height + 31) // 32) * 64 * size
        blocks = untile_level(payload[header:header + stored], width, height, size)
        blocks = blocks[:max(1, (width + 3) // 4) * max(1, (height + 3) // 4) * size]
        file = _dds_file(fmt, max(4, width), max(4, height), blocks)
    else:
        fmt, width, height, levels = dds_levels(payload)
        file = _dds_file(fmt, width, height, levels[0])
    with Image.open(io.BytesIO(file)) as opened:
        return opened.convert('RGBA').resize((64, 64), Image.BOX)


def same_picture(a, b):
    """Whether two texture chunks show the same picture (whatever their sizes and formats)."""
    from PIL import ImageChops, ImageStat
    try:
        difference = ImageStat.Stat(ImageChops.difference(_picture(a), _picture(b))).mean
    except (ValueError, struct.error, OSError, SyntaxError, IndexError):
        return False
    return sum(difference[:3]) / 3 < SAME_PICTURE and difference[3] < SAME_PICTURE


# ---- materials

def shader_program(shader):
    """The shader program a material (chunk 0x11015) draws with."""
    _, at = pstring(shader, 12)
    return pstring(shader, at + 4)[0]


# ---- meshes

def _layout(chunk):
    """(stream, [(hash, data type, offset, stride, count, flag)]) of a vertex layout chunk."""
    header = struct.unpack_from('<I', chunk, 4)[0]
    stream = struct.unpack_from('<I', chunk, 16)[0]
    return stream, [struct.unpack_from('<IIIHHB', chunk, at) for at in range(28, header - 16, 17)]


def _layout_chunk(stream, count, stride, elements):
    body = b''.join(struct.pack('<IIIHHB', h, kind, offset, stride, n, flag) for h, kind, offset, n, flag in elements)
    return _chunk(LAYOUT, struct.pack('<IIII', 0x00020001, stream, count * stride, len(body)) + body)


def tangents(positions, normals, uvs, indices):
    """A tangent (x, y, z, handedness) for each vertex of a triangle list, as the game's own
    meshes have them: along the texture's u, at right angles to the normal, the handedness the
    game's sign (the opposite of the bitangent's side, its textures being stored upside down)."""
    count = len(positions)
    tan = [[0.0, 0.0, 0.0] for _ in range(count)]
    bit = [[0.0, 0.0, 0.0] for _ in range(count)]
    for i in range(0, len(indices) - 2, 3):
        a, b, c = indices[i], indices[i + 1], indices[i + 2]
        if a >= count or b >= count or c >= count:
            continue
        p0, p1, p2 = positions[a], positions[b], positions[c]
        (u0, v0), (u1, v1), (u2, v2) = uvs[a], uvs[b], uvs[c]
        du1, dv1, du2, dv2 = u1 - u0, v1 - v0, u2 - u0, v2 - v0
        det = du1 * dv2 - du2 * dv1
        if abs(det) < 1e-20:
            continue
        r = 1.0 / det
        e1 = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
        e2 = (p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2])
        t = [(e1[k] * dv2 - e2[k] * dv1) * r for k in range(3)]
        s = [(e2[k] * du1 - e1[k] * du2) * r for k in range(3)]
        for v in (a, b, c):
            for k in range(3):
                tan[v][k] += t[k]
                bit[v][k] += s[k]
    out = []
    for v in range(count):
        n, t = normals[v], tan[v]
        d = n[0] * t[0] + n[1] * t[1] + n[2] * t[2]
        t = [t[k] - n[k] * d for k in range(3)]
        length = math.sqrt(t[0] * t[0] + t[1] * t[1] + t[2] * t[2])
        if not (length > 1e-12 and math.isfinite(length)):
            # no triangle gave it a direction: any at right angles to the normal
            axis = min(range(3), key=lambda k: abs(n[k]))
            e = [1.0 if k == axis else 0.0 for k in range(3)]
            t = [n[1] * e[2] - n[2] * e[1], n[2] * e[0] - n[0] * e[2], n[0] * e[1] - n[1] * e[0]]
            length = math.sqrt(t[0] * t[0] + t[1] * t[1] + t[2] * t[2]) or 1.0
            out.append((t[0] / length, t[1] / length, t[2] / length, -1.0))    # (the game's own sign there)
            continue
        t = [x / length for x in t]
        cross = (n[1] * t[2] - n[2] * t[1], n[2] * t[0] - n[0] * t[2], n[0] * t[1] - n[1] * t[0])
        side = cross[0] * bit[v][0] + cross[1] * bit[v][1] + cross[2] * bit[v][2]
        out.append((t[0], t[1], t[2], 1.0 if side < 0 else -1.0))
    return out


def _fix_group(group, programs):
    """A primitive group with its skinned stream in one of the game's two layouts; returns
    (the group's bytes, whether it was written again)."""
    header, total = struct.unpack_from('<II', group, 4)
    shader, _ = pstring(group, 16)
    kids = [(cid, group[pos:pos + t]) for cid, pos, h, t in chunks(group, header, total)]
    if sum(len(k) for _, k in kids) != total - header:
        raise ValueError('a mesh\'s chunks do not add up')
    layouts = {}
    for cid, kid in kids:
        if cid == LAYOUT:
            stream, elements = _layout(kid)
            layouts[stream] = elements
    skin = layouts.get(2)
    if not skin:
        return group, False
    by_hash = {e[0]: e for e in skin}
    stride = skin[0][3]
    plain = shader_program_of(programs, shader) in PLAIN_PROGRAMS
    target = SKINNED_PLAIN if plain else SKINNED
    target_stride = 40 if plain else 56
    if [(e[0], e[1], e[2], e[4], e[5]) for e in skin] == list(target) and stride == target_stride:
        return group, False             # the game's own layout already
    if set(by_hash) - {POSITION, NORMAL, TANGENT, WEIGHTS, BONES} or not {POSITION, NORMAL, WEIGHTS, BONES} <= set(by_hash):
        return group, False             # not a skinned vertex as this module knows it
    vertices = next(k for c, k in kids if c == VERTICES and struct.unpack_from('<I', k, 16)[0] == 2)
    data = vertices[24:struct.unpack_from('<I', vertices, 4)[0]]
    count = len(data) // stride
    if count * stride != len(data) or not count:
        raise ValueError('a mesh\'s vertices do not fit its layout')

    def floats(element, n):
        offset = by_hash[element][2]
        return [struct.unpack_from(f'<{n}f', data, v * stride + offset) for v in range(count)]
    positions, normals, weights = floats(POSITION, 3), floats(NORMAL, 3), floats(WEIGHTS, 3)
    bones = [data[v * stride + by_hash[BONES][2]:v * stride + by_hash[BONES][2] + 4] for v in range(count)]
    if plain:
        made = b''.join(struct.pack('<3f3f3f', *positions[v], *normals[v], *weights[v]) + bones[v] for v in range(count))
    else:
        if TANGENT in by_hash:
            tangent = floats(TANGENT, 4)
        else:
            tangent = [(1.0, 0.0, 0.0, 1.0)] * count
            uv_layout = layouts.get(1)
            uv = next((e for e in uv_layout or () if e[0] == TEXCOORD), None)
            triangles = next((k for c, k in kids if c == INDICES), None)
            other = next((k for c, k in kids if c == VERTICES and struct.unpack_from('<I', k, 16)[0] == 1), None)
            if uv and triangles and other and struct.unpack_from('<I', group, 12)[0] == 0:
                raw = other[24:struct.unpack_from('<I', other, 4)[0]]
                index_bytes = triangles[24:struct.unpack_from('<I', triangles, 4)[0]]
                if len(raw) >= count * uv[3]:
                    uvs = [struct.unpack_from('<2f', raw, v * uv[3] + uv[2]) for v in range(count)]
                    indices = struct.unpack(f'<{len(index_bytes) // 2}H', index_bytes[:len(index_bytes) // 2 * 2])
                    tangent = tangents(positions, normals, uvs, indices)
        made = b''.join(struct.pack('<3f3f4f3f', *positions[v], *normals[v], *tangent[v], *weights[v]) + bones[v]
                        for v in range(count))
    out = []
    for cid, kid in kids:
        if cid == LAYOUT and _layout(kid)[0] == 2:
            kid = _layout_chunk(2, count, target_stride, target)
        elif cid == VERTICES and struct.unpack_from('<I', kid, 16)[0] == 2:
            kid = _chunk(VERTICES, kid[12:20] + struct.pack('<I', len(made)) + made)
        out.append(kid)
    return _chunk(GROUP, group[12:header], b''.join(out)), True


def shader_program_of(programs, shader):
    return programs.get(shader.lower(), '')


def fix_mesh(mesh, programs):
    """A skinned mesh with every primitive group in the game's vertex layout; returns (the mesh's
    bytes, how many groups were written again). `programs`: {material name in lower case: its
    shader program}."""
    header, total = struct.unpack_from('<II', mesh, 4)
    out, fixed, covered = [], 0, 0
    for cid, pos, h, t in chunks(mesh, header, total):
        kid = mesh[pos:pos + t]
        covered += t
        if cid == GROUP:
            kid, changed = _fix_group(kid, programs)
            fixed += changed
        out.append(kid)
    if covered != total - header:
        raise ValueError('a mesh\'s chunks do not add up')
    return (_chunk(MESH, mesh[12:header], b''.join(out)), fixed) if fixed else (mesh, 0)


# ---- animations

def animation_length(animation):
    """(type, frames, rate, cyclic) of an animation chunk: what tells a new animation from the
    same one stored by the other platform's tools."""
    _, at = pstring(animation, 16)
    return animation[at:at + 4], *struct.unpack_from('<ffI', animation, at + 4)


def _animation_body(animation):
    """An animation chunk past its name."""
    _, at = pstring(animation, 16)
    return animation[at:]


def renamed(animation, name_bytes):
    """An animation chunk under another name (a Pure3D string's bytes)."""
    header, total = struct.unpack_from('<II', animation, 4)
    _, at = pstring(animation, 16)
    return _chunk(ANIMATION, animation[12:16] + name_bytes + animation[at:header], animation[header:total])


# ---- a package

def mesh_materials(mesh):
    """The names (lower case) of the materials a mesh's primitive groups are drawn with."""
    header, total = struct.unpack_from('<II', mesh, 4)
    return {pstring(mesh, pos + 16)[0].lower() for cid, pos, h, t in chunks(mesh, header, total) if cid == GROUP}


def material_textures(shader):
    """The names (lower case) of the textures a material's parameters name."""
    header, total = struct.unpack_from('<II', shader, 4)
    names = set()
    for cid, pos, h, t in chunks(shader, header, total):
        if cid == SHADER_TEXTURE:
            _, at = pstring(shader, pos + 12)
            if at < pos + t and shader[at]:
                names.add(pstring(shader, at)[0].lower())
    return names


def graft(base, mod, only=None, drawn=False):
    """The game's package `base` (bytes, unpacked) with what the PC mod's package `mod` changed;
    `only`: the names of the only textures taken (nothing else of the mod then); `drawn`: of the
    mod's materials and textures only those its changed meshes are drawn with. Returns (the
    new package's bytes, {'textures', 'materials', 'meshes', 'fixed', 'animations'})."""
    game, theirs = _top(base), _top(mod)
    template = gnf_template(game)
    grafted = (TEXTURE,) if only is not None else (TEXTURE, SHADER, MESH, ANIMATION)
    have = {}
    for cid, name, chunk in game:
        if cid in grafted:
            have.setdefault((cid, name.lower()), chunk)
    wanted = [n.lower() for n in only] if only is not None else None
    report = {'textures': [], 'materials': 0, 'meshes': 0, 'fixed': 0, 'animations': []}
    programs = {}
    for source in (game, theirs):       # the mod's materials over the game's
        for cid, name, chunk in source:
            if cid == SHADER and (source is game or only is None):
                try:
                    programs[name.lower()] = shader_program(chunk)
                except (IndexError, struct.error):
                    pass
    used = largest = None
    if drawn and only is None:
        # ... and no texture larger than the package's own largest: it is in memory all the game
        # long (a mod's 2048 x 2048 picture for a pair of bones comes down to the hunter's 1024).
        sizes = []
        for cid, name, chunk in game:
            if cid == TEXTURE:
                try:
                    kind, payload, _ = _image(chunk)
                    sizes += gnf_info(payload)[1:3] if kind == PS4_IMAGE else []
                except (ValueError, struct.error, IndexError):
                    pass
        largest = max(sizes, default=None)
        materials, textures = set(), set()
        for cid, name, chunk in theirs:
            if cid == MESH and have.get((cid, name.lower())) != chunk:
                materials |= mesh_materials(chunk)
        for source in (game, theirs):   # (a material the mod left alone is the game's)
            for cid, name, chunk in source:
                if cid == SHADER and name.lower() in materials:
                    textures |= material_textures(chunk)
        used = {SHADER: materials, TEXTURE: textures}
    replaced, added = {}, []
    for cid, name, chunk in theirs:
        if cid not in grafted:
            continue
        key = (cid, name.lower())
        if key in replaced or any(key == (c, n.lower()) for c, n, _ in added):
            continue                    # a name twice in the mod: its first
        if used is not None and cid in used and key[1] not in used[cid]:
            continue                    # another thing's of a shared package: the game's own
        mine = have.get(key)
        if cid == TEXTURE:
            if wanted is not None and key[1] not in wanted:
                continue
            kind, payload, source = _image(chunk)
            if kind != PC_IMAGE:
                continue                # not a PC texture: nothing this module can move
            if mine is not None and same_picture(mine, chunk):
                continue                # the mod did not repaint it: the PS4's own, the sharper
            new = texture_chunk(_raw_pstring(chunk, 12), payload, source, template, largest)
            report['textures'].append(name)
        elif cid == SHADER:
            if mine == chunk:
                continue
            new = chunk
            report['materials'] += 1
        elif cid == MESH:
            if mine == chunk:
                continue                # the game's own mesh
            new, fixed = fix_mesh(chunk, programs)
            report['meshes'] += 1
            report['fixed'] += fixed
        else:
            if mine is None or animation_length(mine) == animation_length(chunk):
                continue                # the same animation as the other platform's tools left it
            # A mod's new animation is often another of the package under its name (the alpha's
            # idle pose with the claws out is the standing one, put where the fighting stance
            # was): then it is the game's own copy of that other one, renamed.
            body = _animation_body(chunk)
            twin = next((n for c, n, other in theirs if c == ANIMATION and n.lower() != key[1]
                         and (ANIMATION, n.lower()) in have and _animation_body(other) == body), None)
            new = renamed(have[(ANIMATION, twin.lower())], _raw_pstring(mine, 16)) if twin else chunk
            report['animations'].append(f'{name} (the game\'s {twin})' if twin else name)
        if mine is None:
            added.append((cid, name, new))
        else:
            replaced[key] = new
    out = [(cid, name, replaced.get((cid, name.lower()), chunk) if cid in grafted else chunk) for cid, name, chunk in game]
    # What the mod adds goes after the game's last chunk of its kind (textures before the
    # materials that name them, materials before the meshes they draw: the game's own order).
    order = (TEXTURE, SHADER, ANIMATION, MESH)
    for kind in order:
        new = [(cid, name, chunk) for cid, name, chunk in added if cid == kind]
        if not new:
            continue
        last = max((i for i, (cid, _, _) in enumerate(out) if cid == kind), default=None)
        if last is None:
            earlier = order[:order.index(kind)]
            last = max((i for i, (cid, _, _) in enumerate(out) if cid in earlier), default=-1)
            if kind == MESH:
                last = len(out) - 1
        out[last + 1:last + 1] = new
    return _package(chunk for _, _, chunk in out), report


# ---- the mods on the player's computer

def _score(path, options):
    """How well a variant's path fits what the player chose (the mods name their variants by
    folder: "zipped sweater", "original alpha idle claw pose", "ALPHA black jeans")."""
    text = str(path).lower().replace('\\', '/')    # the mod's own folders: from its root down
    sweater = 'unzipped' if 'unzipped' in text else 'zipped' if re.search(r'(?<!un)zipped', text) else None
    pose = 'alpha' if 'alpha idle' in text else 'vanilla' if 'vanilla idle' in text else None
    jeans = 'blue' if 'blue jeans' in text else 'black' if 'black jeans' in text else None
    # The mod with the claws and the ground spikes first: its alex.p3d is the other mod's Alex
    # with the spikes added, its alex_claws.p3d the alpha's claws.
    # A mod's older version kept beside the newer one ("2.0 old version") last.
    return (8 * bool(re.search(r'alpha[ _-]*claws', text)) + 4 * (sweater == options['sweater'])
            + 2 * (pose == options['pose']) + (jeans == options['jeans']) - 16 * bool(re.search(r'\bold\b', text)))


def find_sources(roots, options=None):
    """{the game's file under p1/: (the mod's package chosen for it, the only textures taken)}
    from the folders `roots` (unpacked mods, searched in depth), and the names of the packages
    found that this module has no use for."""
    options = {**OPTIONS, **(options or {})}
    found, unused = {}, set()
    for root in roots:
        root = Path(root)
        if not root.is_dir():
            continue
        for path in sorted([*root.rglob('*.p3d'), *root.rglob('*.p3d.rz')]):     # as it is, or packed as the game keeps it
            try:
                if path.is_symlink() or not path.is_file() or path.stat().st_size > LARGEST:
                    continue
            except OSError:
                continue
            entry = PACKAGES.get(path.name.lower().removesuffix('.rz'))
            if entry is None:
                unused.add(path.name)
                continue
            if entry[0] in CHOSEN and options.get(CHOSEN[entry[0]][0]) != CHOSEN[entry[0]][1]:
                continue                # the player keeps the game's own
            found.setdefault(entry, []).append((path, Path(root.name) / path.relative_to(root)))
    chosen = {}
    for (target, only), paths in found.items():
        best = max(paths, key=lambda p: (_score(p[1], options), -len(str(p[1])), str(p[0])))
        chosen[target] = (best[0], only)
    return chosen, sorted(unused)


def unpacked(data):
    """A mod's package as it is read: unpacked when it is packed (RZ), and not past LARGEST."""
    if not data.startswith(b'RZ\0\0'):
        return data
    stream = zlib.decompressobj()
    out = stream.decompress(data[16:], LARGEST + 1)
    if len(out) > LARGEST or stream.unconsumed_tail:
        raise ValueError('too large for a model mod')
    return out


def _many(count, word):
    return f'{count} {word}' + ('' if count == 1 else 'es' if word.endswith('sh') else 's')


def _fingerprint(path):
    try:
        s = Path(path).stat()
        return [str(path), s.st_size, s.st_mtime_ns]
    except OSError:
        return None


def _base_print(game, path):
    """What the game's file `path` is read from, for the cache key."""
    loose = game.loose(path)
    return [_fingerprint(loose) if loose else None,
            [[_fingerprint(a), _fingerprint(game.base_patch(a)) if game.base_patch(a) else None] for a in game.archives]]


def generate(game_dir, out, roots, base_roots=(), log=print, options=None):
    """Writes the game's packages with the PC mods' models into `out` (cached) and returns it, or
    None when there is nothing to write. `out` must come first in THEORDER_FILE_OVERRIDES: a
    package another override changed is the one read here (base_roots), and an archive's patch
    here includes theirs."""
    out = Path(out)
    stamp = out / 'models.json'
    options = {**OPTIONS, **(options or {})}
    sources, unused = find_sources(roots, options)
    game = proto_files.Game(game_dir, base_roots)
    overrides = proto_files.Overrides(game, out)
    if not sources:
        overrides.finish()
        stamp.unlink(missing_ok=True)
        log('Alpha: no model mods found (' + ', '.join(str(r) for r in roots) + '): the game\'s own models')
        return None
    key = hashlib.sha256(json.dumps({
        'v': VERSION, 'options': options,
        'files': {target: [_fingerprint(path), list(only) if only is not None else None, _base_print(game, target)]
                  for target, (path, only) in sorted(sources.items())}}, sort_keys=True).encode()).hexdigest()
    try:
        made = json.loads(stamp.read_text(encoding='utf-8'))
        if made.get('key') == key and all((out / f).is_file() for f in made.get('files', [])) and made.get('files'):
            for line in made.get('log', []):
                log(line)
            return str(out)
    except (OSError, ValueError, AttributeError):
        pass
    stamp.unlink(missing_ok=True)
    lines, done = [], 0
    for target, (path, only) in sorted(sources.items()):
        try:
            packed = game.read(target)
            if packed is None:
                lines.append(f'Alpha: {path.name} is not used (the game has no {target})')
                continue
            data, report = graft(proto_files.unrz(packed), unpacked(path.read_bytes()), only, drawn=target in DRAWN)
        except (ValueError, OSError, struct.error, IndexError, KeyError, zlib.error, StopIteration, SyntaxError) as error:
            lines.append(f'Alpha: {path.name} is not used ({error}): the game\'s own {Path(target).name}')
            continue
        parts = [_many(len(report['textures']), 'texture')] if report['textures'] else []
        if report['materials']:
            parts.append(_many(report['materials'], 'material'))
        if report['meshes']:
            parts.append(_many(report['meshes'], 'mesh') +
                         (f' ({_many(report["fixed"], "part")} put in the game\'s vertex layout)' if report['fixed'] else ''))
        if report['animations']:
            parts.append(('animation ' if len(report['animations']) == 1 else 'animations ') + ', '.join(report['animations']))
        if not parts:
            lines.append(f'Alpha: {path.name} changes nothing of the game\'s {Path(target).name} (from {path.parent})')
            continue
        if not overrides.put(target, proto_files.rz(data)):
            lines.append(f'Alpha: {path.name} is not used (the game has no {target})')
            continue
        done += 1
        lines.append(f'Alpha: {Path(target).name} with the PC mod\'s {", ".join(parts)} (from {path.parent})')
    if unused:
        lines.append('Alpha: not used, the game keeps its own: ' + ', '.join(unused))
    written = overrides.finish()
    for line in lines:
        log(line)
    if not done or not written:
        return None
    files = [line for line in (out / 'files.txt').read_text(encoding='utf-8').splitlines() if line]
    stamp.write_text(json.dumps({'key': key, 'files': files, 'log': lines}), encoding='utf-8')
    return str(out)


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        return 2
    return 0 if generate(sys.argv[1], sys.argv[2], sys.argv[3:]) else 1


if __name__ == '__main__':
    sys.exit(main())
