#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""PROTOTYPE, the 2008 beta mod: what the April 2008 build shown on GameSpot's "On the Spot"
did differently, rebuilt from the player's own game files (nothing of the game ships).

The HUD (protohud.gfx, through scripts/proto_menu.py's pipeline, so loose files and archive
dumps alike):

  * the minimap's ring takes the alert's colour, as in 2008: grey while nobody watches, yellow
    when Alex is being watched, red when his cover is blown. The game tells its awareness meter
    the state (SetAwarenessWatched: 0 IDLE, 1 WATCHED, 2 BLOWN); the patched function also
    tints the minimap's overlay (minimapHUD.minimapOverlay, the ring's picture).

and its pictures (fe_ingame.p3d.rz, patch_pictures): the ring drawn again thick and thorny, the
N without its badge, no scan lines behind the map and no awareness arc, the map's ground grey,
the alert icon a red disc with a hooded head, the health bar's emblem a black and white target.

The camera, the cinematic camera on consumes and the picture are the port's own (game/p1/beta.cpp,
the post-process shader); the launcher's Extras > Mods switches each part.
"""
import struct

import proto_menu as pm
from proto_menu import Asm, Reg

HUD = 'protohud.gfx'
MARKERS = (b'SetAwarenessWatched', b'minimapHUD', b'mWatchedStateLabels')
# The minimap overlay's colour per alert state (IDLE, WATCHED, BLOWN): Flash colour transforms,
# multipliers in percent and offsets in 0..255. Idle is the overlay's own colour, a little greyer.
RING = (
    {'ra': 80, 'ga': 80, 'ba': 80, 'rb': 30, 'gb': 30, 'bb': 30},
    {'ra': 100, 'ga': 85, 'ba': 15, 'rb': 70, 'gb': 55, 'bb': 0},
    {'ra': 100, 'ga': 15, 'ba': 15, 'rb': 90, 'gb': 0, 'bb': 0},
)


def is_hud(movie):
    return all(m in movie for m in MARKERS)


def edit_deep(data, locate, what):
    """The movie with one change to the code of one DoAction tag, at the top level or inside a
    sprite (DefineSprite); locate(acts) gives (lo, hi, new bytes) in the movie's offsets, or None."""

    def walk(pos, end):
        """(new bytes of data[pos:end], changed) for a run of tags."""
        out, changed = bytearray(), False
        for code, head, body, tag_end in pm.tags(data, pos, end):
            if changed:
                out += data[head:tag_end]
                continue
            if code == 12:
                acts = pm.actions(data, body, tag_end, [])
                found = locate(acts)
                if found:
                    lo, hi, new = found
                    rel = [(p - body, op, b - body, length, v) for p, op, b, length, v in acts]
                    out += pm.tag(12, pm.splice(data[body:tag_end], rel, lo - body, hi - body, new))
                    changed = True
                    continue
            elif code == 39:
                inner, inner_changed = walk(body + 4, tag_end)
                if inner_changed:
                    out += pm.tag(39, data[body:body + 4] + inner)
                    changed = True
                    continue
            out += data[head:tag_end]
        return bytes(out), changed

    start = pm.movie_start(data)
    rest, changed = walk(start, len(data))
    if not changed:
        raise ValueError(f'{what} not found')
    return pm.with_length(data[:start] + rest)


def ring_colour(state):
    """Code that tints the minimap's overlay for the alert state in register `state` (0..2): the
    HUD's root is the awareness clip's parent (_parent.minimapHUD), or, loaded into the main
    movie, _level0.mcAnchor; both are tried (a missing clip takes the call as a no-op)."""
    return b''.join(_ring_colour(state, path) for path in (('_parent',), ('_level0', 'mcAnchor')))


def _ring_colour(state, path):
    asm = Asm()
    # The transform object: {ra: [..][state], ...}, each value picked from a three-entry array.
    keys = list(RING[0])
    for key in keys:
        asm.push(key)
        asm.push(RING[2][key], RING[1][key], RING[0][key], 3)
        asm.op('InitArray')
        asm.push(state)
        asm.op('GetMember')
    asm.push(len(keys))
    asm.op('InitObject')
    asm.push(1)  # setTransform's one argument (the object, below it)
    # new Color(_level0.mcAnchor.minimapHUD.minimapOverlay)
    asm.push(path[0])
    asm.op('GetVariable')
    for member in (*path[1:], 'minimapHUD', 'minimapOverlay'):
        asm.push(member)
        asm.op('GetMember')
    asm.push(1, 'Color')
    asm.op('NewObject')
    asm.push('setTransform')
    asm.op('CallMethod', 'Pop')
    return asm.bytes()


def patch_hud(data):
    """protohud.gfx with the 2008 minimap ring."""
    def locate(acts):
        found = pm.function_body(acts, data, 'SetAwarenessWatched')
        if not found:
            return None
        at, params = found
        state = next(iter(params.values()), Reg(2))
        return at, at, ring_colour(state)
    data = edit_deep(data, locate, 'SetAwarenessWatched')
    return patch_health(data)


# ---- the 2008 HUD's pictures (p1/art/hud/fe_ingame.p3d.rz)
#
# The HUD's pictures are textures the movie fills its shapes with: each one here is drawn again in
# the 2008 build's style (from the April 2008 demo's frames), the size of the game's own, and
# written over it. Names are the HUD movie's (protohud__I<n>.dds).

HUD_PACKAGE = 'fe_ingame.p3d.rz'


def _ring(size, box):
    """The minimap's ring: a thick light ring with black thorns, as the 2008 one (its colour is
    the alert's, set by the movie: grey, yellow, red)."""
    from PIL import Image, ImageDraw, ImageFilter
    import math
    import random
    w, h = size
    im = Image.new('RGBA', size, (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    outer = (box[2] - box[0]) / 2
    inner = outer * 0.80
    dr.ellipse((cx - outer, cy - outer, cx + outer, cy + outer), fill=(232, 232, 232, 255))
    dr.ellipse((cx - inner, cy - inner, cx + inner, cy + inner), fill=(0, 0, 0, 0))
    # A thin dark edge inside and out.
    dr.ellipse((cx - outer, cy - outer, cx + outer, cy + outer), outline=(20, 20, 20, 255), width=max(2, int(outer * 0.025)))
    dr.ellipse((cx - inner, cy - inner, cx + inner, cy + inner), outline=(20, 20, 20, 255), width=max(2, int(outer * 0.02)))
    # Thorns: short black strokes along the ring, denser on one side (the 2008 ring's splatter).
    rnd = random.Random(2008)
    for _ in range(140):
        a = rnd.uniform(0, 2 * math.pi)
        if rnd.random() < 0.45 and not (math.pi * 0.9 < a < math.pi * 1.9):
            continue
        r0 = rnd.uniform(inner, outer)
        length = rnd.uniform(0.05, 0.16) * outer
        turn = a + rnd.uniform(-1.2, 1.2) + math.pi / 2
        x0, y0 = cx + r0 * math.cos(a), cy + r0 * math.sin(a)
        x1, y1 = x0 + length * math.cos(turn), y0 + length * math.sin(turn)
        dr.line((x0, y0, x1, y1), fill=(10, 10, 10, 255), width=max(1, int(outer * rnd.uniform(0.012, 0.03))))
    # Keep the strokes inside the ring.
    mask = Image.new('L', size, 0)
    md = ImageDraw.Draw(mask)
    md.ellipse((cx - outer - 2, cy - outer - 2, cx + outer + 2, cy + outer + 2), fill=255)
    md.ellipse((cx - inner + 2, cy - inner + 2, cx + inner - 2, cy + inner - 2), fill=0)
    im.putalpha(Image.composite(im.getchannel('A'), Image.new('L', size, 0), mask))
    return im.filter(ImageFilter.SMOOTH)


def _clear(size, box):
    from PIL import Image
    return Image.new('RGBA', size, (0, 0, 0, 0))


def _north(size, box):
    """The ring's N: a plain white letter with a black edge, no badge."""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new('RGBA', size, (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    h = int((box[3] - box[1]) * 0.95)
    try:
        import proto_prompts
        font = ImageFont.truetype(str(proto_prompts.find_font()), h)
    except (OSError, ImportError, TypeError):
        font = ImageFont.load_default()
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    dr.text((cx, cy), 'N', font=font, fill=(255, 255, 255, 255), anchor='mm', stroke_width=max(2, h // 10),
            stroke_fill=(0, 0, 0, 255))
    return im


def _alert(size, box):
    """The alert's icon beside the map: a red disc with a dark hooded head, as in 2008."""
    from PIL import Image, ImageDraw
    im = Image.new('RGBA', size, (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    x0, y0, x1, y1 = box
    dr.ellipse((x0, y0, x1, y1), fill=(205, 20, 24, 255), outline=(120, 0, 4, 255), width=2)
    w, h = x1 - x0, y1 - y0
    cx = (x0 + x1) / 2
    # A hood and shoulders.
    dr.ellipse((cx - w * 0.17, y0 + h * 0.2, cx + w * 0.17, y0 + h * 0.58), fill=(70, 0, 4, 255))
    dr.pieslice((cx - w * 0.32, y0 + h * 0.52, cx + w * 0.32, y0 + h * 1.08), 180, 360, fill=(70, 0, 4, 255))
    return im


def _bullseye(size, box):
    """The health bar's emblem: the 2008 build's black and white target."""
    from PIL import Image, ImageDraw
    im = Image.new('RGBA', size, (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    s = min(box[2] - box[0], box[3] - box[1])
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    for r, c in ((0.5, (10, 10, 10, 255)), (0.42, (240, 240, 240, 255)), (0.33, (10, 10, 10, 255)), (0.17, (240, 240, 240, 255)),
                 (0.11, (10, 10, 10, 255))):
        dr.ellipse((cx - s * r, cy - s * r, cx + s * r, cy + s * r), fill=c)
    return im


def _grey_map(original):
    """The city map: the 2008 one's grey ground under white streets (the game's is near black)."""
    def f(image):
        px = image.load()
        w, h = image.size
        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                if a and r + g + b < 3 * 60:  # the dark ground and blocks
                    px[x, y] = (r + 78, g + 80, b + 80, a)
        return image
    return f


def _red_icon(original):
    """A disguise's icon (soldier, Alex, tank, helicopter) in the 2008 style: the black figure turns
    a light red, its pale outline a dark red, for the red disc behind it (_disguise_disc)."""
    def f(image):
        px = image.load()
        w, h = image.size
        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                if not a:
                    continue
                light = (r + g + b) / (3 * 255)  # 0: the figure, 1: its outline
                px[x, y] = (int(250 - 150 * light), int(150 - 150 * light), int(150 - 150 * light), a)
        return image
    return f


def _disguise_disc(size, box):
    """The disguise's disc (the ring behind the icons by the minimap): a red disc with a rough dark
    rim, as the 2008 one."""
    from PIL import Image, ImageDraw, ImageFilter
    import math
    import random
    w, h = size
    k = 2
    im = Image.new('RGBA', (w * k, h * k), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    cx, cy = (box[0] + box[2]) / 2 * k, (box[1] + box[3]) / 2 * k
    outer = (box[2] - box[0]) / 2 * k * 0.97
    dr.ellipse((cx - outer, cy - outer, cx + outer, cy + outer), fill=(120, 6, 8, 255))
    inner = outer * 0.86
    dr.ellipse((cx - inner, cy - inner, cx + inner, cy + inner), fill=(205, 28, 30, 255))
    rnd = random.Random(2008)
    for _ in range(46):  # scratches along the rim
        a = rnd.uniform(0, 2 * math.pi)
        r0 = rnd.uniform(inner * 0.92, outer)
        length = rnd.uniform(0.06, 0.18) * outer
        turn = a + math.pi / 2 + rnd.uniform(-0.6, 0.6)
        x0, y0 = cx + r0 * math.cos(a), cy + r0 * math.sin(a)
        dr.line((x0, y0, x0 + length * math.cos(turn), y0 + length * math.sin(turn)),
                fill=(70, 0, 2, 255), width=max(1, int(outer * rnd.uniform(0.02, 0.04))))
    mask = Image.new('L', im.size, 0)
    ImageDraw.Draw(mask).ellipse((cx - outer, cy - outer, cx + outer, cy + outer), fill=255)
    im.putalpha(Image.composite(im.getchannel('A'), Image.new('L', im.size, 0), mask))
    return im.filter(ImageFilter.SMOOTH).resize(size, Image.LANCZOS)


# name: (how it is drawn, from the size and the original's picture box), or a filter of the original
BETA_PICTURES = {
    'protohud__I1D0.dds': _ring,       # the minimap's ring
    'protohud__I1C3.dds': _clear,      # the scan lines behind the map
    'protohud__I1D3.dds': _north,      # the N
    'protohud__I1D7.dds': _clear,      # the awareness meter's arc (none in 2008)
    'protohud__I1DC.dds': _clear,
    'protohud__I1E3.dds': _clear,
    'protohud__I1E6.dds': _alert,      # the awareness lens: the 2008 alert icon
    'protohud__IF0.dds': _bullseye,    # the health bar's emblem
}
BETA_FILTERS = {'protohud__I1C7.dds': _grey_map,
                # the disguises' icons by the minimap (I208, shared with other pictures, stays)
                'protohud__I204.dds': _red_icon, 'protohud__I206.dds': _red_icon,
                'protohud__I20A.dds': _red_icon, 'protohud__I20C.dds': _red_icon}
BETA_PICTURES['protohud__I200.dds'] = _disguise_disc


def _barbs(size, box):
    """The health bar's wire (see patch_health): black barbed wire on clear, a strand along the
    bar knotted into rough Xs, four to the picture (repeated along the bar; the picture's height
    is the wire's), each a little different, as in the 2008 bar."""
    from PIL import Image, ImageDraw
    import math
    import random
    w, h = size
    k = 2
    W, H = w * k, h * k
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    ink = (8, 3, 3, 255)
    rnd = random.Random(2008)
    # The strand: a wave that meets the picture's edges at the middle, so the repeats join.
    pts = [(x, H * (0.5 + 0.10 * math.sin(4 * 2 * math.pi * x / W))) for x in range(0, W + 1, 2)]
    dr.line(pts, fill=ink, width=int(W / 44))
    knots = 4
    for i in range(knots):
        cx = W * (i + 0.5 + rnd.uniform(-0.12, 0.12)) / knots
        u = W / knots  # one knot's width
        a = rnd.uniform(0.16, 0.24)
        b = rnd.uniform(0.14, 0.22)
        dr.line((cx - u * a, H * rnd.uniform(0.04, 0.14), cx + u * b, H * rnd.uniform(0.86, 0.96)),
                fill=ink, width=int(W / rnd.uniform(36, 48)))
        dr.line((cx + u * b, H * rnd.uniform(0.06, 0.16), cx - u * a, H * rnd.uniform(0.84, 0.94)),
                fill=ink, width=int(W / rnd.uniform(50, 64)))
        # barbs: short spikes off the strand
        for _ in range(2):
            x = cx + u * rnd.uniform(-0.45, 0.45)
            y = H * (0.5 + 0.10 * math.sin(4 * 2 * math.pi * x / W))
            dx, dy = u * rnd.uniform(0.06, 0.12) * rnd.choice((-1, 1)), H * rnd.uniform(0.2, 0.32) * rnd.choice((-1, 1))
            dr.line((x - dx, y - dy, x + dx, y + dy), fill=ink, width=int(W / 80))
    return im.resize(size, Image.LANCZOS)


# The bracket by the bar goes (patch_health hides it); its picture, 128 x 128 and the bracket's
# own, becomes the wire.
BETA_PICTURES['protohud__I10B.dds'] = _barbs


def patch_pictures(data):
    """fe_ingame (bytes) with the 2008 HUD's pictures; returns (data, replaced)."""
    import launcher_art
    import proto_prompts
    from PIL import Image
    wanted = set(BETA_PICTURES) | set(BETA_FILTERS)
    found = []

    def walk(start, end, name):
        for cid, pos, header, total in proto_prompts.chunks(data, start, end):
            if cid == 0x19000:
                name = proto_prompts.pstring(data, pos + 12)[0]
            if cid == 0x19002 and name in wanted:
                found.append((name, pos, total))
            elif header < total and cid in (0x19000, 0x19001):
                walk(pos + header, pos + total, name)

    walk(12, len(data), None)
    out = bytearray(data)
    replaced = 0
    for name, pos, total in found:
        gnf = data[pos + 16:pos + total]
        if gnf[:4] != b'GNF ':
            continue
        fmt, width, height, tiling, gheader = proto_prompts.gnf_info(gnf)
        if fmt != 37 or tiling != 13 or width % 32 or height % 16:
            continue
        # A picture under 32 pixels tall is stored in whole 32 x 32 tiles: drawn into the first
        # rows of the stored (upside down) picture, the rest left clear.
        padded = (height + 31) // 32 * 32
        if name in BETA_FILTERS:
            original = launcher_art.decode(gnf, alpha=True)  # upright
            image = BETA_FILTERS[name](original)(original.copy())
        else:
            box = (0, 0, width, height)
            if height == padded:
                original = launcher_art.decode(gnf, alpha=True)
                box = original.getchannel('A').point(lambda a: 255 if a > 40 else 0).getbbox() or box
            image = BETA_PICTURES[name]((width, height), box)
        stored = Image.new('RGBA', (width, padded), (0, 0, 0, 0))
        stored.paste(image.transpose(Image.FLIP_TOP_BOTTOM), (0, 0))
        blocks = proto_prompts.tile_bc(proto_prompts.encode_bc3(stored), width // 4, padded // 4, 16)
        at = pos + 16 + gheader
        if at + len(blocks) > pos + total:
            continue
        out[at:at + len(blocks)] = blocks
        replaced += 1
    return bytes(out), replaced


# ---- the 2008 health bar: a red bar wound with black barbed wire
#
# In protohud.gfx the health bar (sprite normHealth) is flat colours: the fill and its backing
# are a white picture tinted by their colour transforms. The strip under the bar (shape 266,
# picture protohud__I109, which the power meter shares) is turned into the wire: it takes the
# bracket's picture (protohud__I10B, the bracket's own, redrawn by _barbs) repeated along the
# bar, a little taller than it, under the fill where the bar is empty and, a copy, in the fill's
# own sprite over it. The bracket and the red lines behind the bar are hidden, and the bar's
# empty part, a faint cream, turns a see-through grey. Found by picture and
# placement, not by number where that can be helped.

class _BitWriter:
    def __init__(self):
        self.bits = []

    def u(self, value, n):
        self.bits += [(value >> (n - 1 - i)) & 1 for i in range(n)]

    def s(self, value, n):
        self.u(value & ((1 << n) - 1), n)

    def bytes(self):
        bits = self.bits + [0] * (-len(self.bits) % 8)
        return bytes(int(''.join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8))


def _nbits(*values):
    if not values:
        return 0
    return max(max((abs(v) if v >= 0 else abs(v + 1)).bit_length() + 1 for v in values), 1)


def _matrix(sx, sy, tx, ty):
    """A SWF MATRIX: scale (16.16) and translate (twips), no rotation."""
    w = _BitWriter()
    fx, fy = int(round(sx * 65536)), int(round(sy * 65536))
    w.u(1, 1)
    n = _nbits(fx, fy)
    w.u(n, 5)
    w.s(fx, n)
    w.s(fy, n)
    w.u(0, 1)
    n = _nbits(tx, ty)
    w.u(n, 5)
    w.s(tx, n)
    w.s(ty, n)
    return w.bytes()


def _skip_matrix(d, p):
    bits = p * 8

    def u(n):
        nonlocal bits
        v = 0
        for _ in range(n):
            v = (v << 1) | ((d[bits >> 3] >> (7 - (bits & 7))) & 1)
            bits += 1
        return v
    if u(1):
        n = u(5)
        u(2 * n)
    if u(1):
        n = u(5)
        u(2 * n)
    n = u(5)
    u(2 * n)
    return (bits + 7) // 8


def _rect_end(d, p):
    n = d[p] >> 3
    return p + (5 + 4 * n + 7) // 8


def image_ids(data):
    """{picture name: the movie's image id} of the GFx external images (tag 1001)."""
    out = {}
    for code, _, body, _ in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 1001:
            length = data[body + 9]
            out[data[body + 10:body + 10 + length].decode('latin-1')] = struct.unpack_from('<H', data, body)[0]
    return out


def refill(data, old_bitmap, new_bitmap, kind=None, matrix=None, shape_filter=None):
    """The movie with the top-level shapes filled with bitmap `old_bitmap` filled with
    `new_bitmap` instead (and, given, the fill kind 0x40..0x43 and a new matrix)."""
    start = pm.movie_start(data)
    out = bytearray(data[:start])
    changed = 0
    for code, head, body, end in pm.tags(data, start, len(data)):
        if code in (2, 22, 32, 83) and (shape_filter is None or shape_filter(data, body)):
            p = _rect_end(data, body + 2)
            if code == 83:
                p = _rect_end(data, p) + 1
            count = data[p]
            q = p + 1
            if count == 0xff:
                count = struct.unpack_from('<H', data, q)[0]
                q += 2
            fills = bytearray(data[p:q])
            hit = False
            ok = True
            for _ in range(count):
                kind_at = q
                t = data[q]
                q += 1
                if t == 0:
                    n = 4 if code in (32, 83) else 3
                    fills += data[kind_at:q + n]
                    q += n
                elif t in (0x40, 0x41, 0x42, 0x43):
                    bid = struct.unpack_from('<H', data, q)[0]
                    m_end = _skip_matrix(data, q + 2)
                    if bid == old_bitmap:
                        fills += bytes([kind if kind is not None else t]) + struct.pack('<H', new_bitmap)
                        fills += matrix if matrix is not None else data[q + 2:m_end]
                        hit = True
                    else:
                        fills += data[kind_at:m_end]
                    q = m_end
                else:
                    ok = False  # a gradient: this shape stays
                    break
            if ok and hit:
                new_body = data[body:p] + bytes(fills) + data[q:end]
                out += pm.tag(code, new_body)
                changed += 1
                continue
        out += data[head:end]
    return pm.with_length(bytes(out)), changed


def edit_places(data, sprite_id, edit, removes=None):
    """The movie with the PlaceObject2/3 tags of one sprite changed: edit(fields) changes a dict
    from _parse_place in place, or returns False to keep the tag as it is; `removes` moves the
    RemoveObject2 tags of a depth to another ({old: new})."""

    def walk(pos, end):
        out, changed = bytearray(), False
        for code, head, body, tag_end in pm.tags(data, pos, end):
            if code == 39:
                sid = struct.unpack_from('<H', data, body)[0]
                inner, inner_changed = walk(body + 4, tag_end)
                if sid == sprite_id:
                    inner, here = bytearray(), False
                    for c2, h2, b2, e2 in pm.tags(data, body + 4, tag_end):
                        if c2 in (26, 70):
                            fields = _parse_place(data, b2, c2, e2)
                            if edit(fields) is not False:
                                inner += pm.tag(c2, _build_place(fields))
                                here = True
                                continue
                        elif c2 == 28 and removes and struct.unpack_from('<H', data, b2)[0] in removes:
                            inner += pm.tag(28, struct.pack('<H', removes[struct.unpack_from('<H', data, b2)[0]]))
                            here = True
                            continue
                        inner += data[h2:e2]
                    inner, inner_changed = bytes(inner), here
                if inner_changed:
                    out += pm.tag(39, data[body:body + 4] + inner)
                    changed = True
                    continue
            out += data[head:tag_end]
        return bytes(out), changed

    start = pm.movie_start(data)
    rest, changed = walk(start, len(data))
    return pm.with_length(data[:start] + rest) if changed else data


class _BitReader:
    def __init__(self, d, p):
        self.d, self.p = d, p * 8

    def u(self, n):
        v = 0
        for _ in range(n):
            v = (v << 1) | ((self.d[self.p >> 3] >> (7 - (self.p & 7))) & 1)
            self.p += 1
        return v

    def s(self, n):
        v = self.u(n)
        return v - (1 << n) if n and v >> (n - 1) else v

    def end(self):
        return (self.p + 7) // 8


def _parse_place(d, p, code=26, end=None):
    """A PlaceObject2 or 3's fields: depth, move, char, matrix (sx, sy, r0, r1, tx, ty in 16.16 and
    twips), cx ((mul), (add)), ratio, name (bytes), clip; a PlaceObject3's second flags, class
    name and what follows the clip depth (filters, blend, caching) are kept as they are."""
    flags = d[p]
    f = {'move': flags & 1}
    if code == 70:
        f['flags3'] = d[p + 1]
        p += 1
        if end is None:
            raise ValueError('PlaceObject3 needs its end')
    f['depth'] = struct.unpack_from('<H', d, p + 1)[0]
    p += 3
    if code == 70 and f['flags3'] & 8:
        e = d.index(b'\0', p)
        f['class'] = bytes(d[p:e + 1])
        p = e + 1
    if flags & 2:
        f['char'] = struct.unpack_from('<H', d, p)[0]
        p += 2
    if flags & 4:
        r = _BitReader(d, p)
        sx = sy = 65536
        r0 = r1 = 0
        if r.u(1):
            n = r.u(5)
            sx, sy = r.s(n), r.s(n)
        if r.u(1):
            n = r.u(5)
            r0, r1 = r.s(n), r.s(n)
        n = r.u(5)
        f['matrix'] = (sx, sy, r0, r1, r.s(n), r.s(n))
        p = r.end()
    if flags & 8:
        r = _BitReader(d, p)
        has_add, has_mul, n = r.u(1), r.u(1), r.u(4)
        mul = tuple(r.s(n) for _ in range(4)) if has_mul else None
        add = tuple(r.s(n) for _ in range(4)) if has_add else None
        f['cx'] = (mul, add)
        p = r.end()
    if flags & 0x10:
        f['ratio'] = struct.unpack_from('<H', d, p)[0]
        p += 2
    if flags & 0x20:
        e = d.index(b'\0', p)
        f['name'] = bytes(d[p:e])
        p = e + 1
    if flags & 0x40:
        f['clip'] = struct.unpack_from('<H', d, p)[0]
        p += 2
    if code == 70:
        f['rest'] = bytes(d[p:end])  # filters, blend, caching, clip actions
        f['actions'] = flags & 0x80
    elif flags & 0x80:
        raise ValueError('clip actions')
    return f


def _build_place(f):
    flags = (f['move'] and 1) | ('char' in f and 2) | ('matrix' in f and 4) | ('cx' in f and 8) \
        | ('ratio' in f and 0x10) | ('name' in f and 0x20) | ('clip' in f and 0x40)
    out = bytearray([flags | f.get('actions', 0)])
    if 'flags3' in f:
        out.append(f['flags3'])
    out += struct.pack('<H', f['depth'])
    out += f.get('class', b'')
    if 'char' in f:
        out += struct.pack('<H', f['char'])
    if 'matrix' in f:
        sx, sy, r0, r1, tx, ty = f['matrix']
        w = _BitWriter()
        if (sx, sy) != (65536, 65536):
            w.u(1, 1)
            n = _nbits(sx, sy)
            w.u(n, 5)
            w.s(sx, n)
            w.s(sy, n)
        else:
            w.u(0, 1)
        if (r0, r1) != (0, 0):
            w.u(1, 1)
            n = _nbits(r0, r1)
            w.u(n, 5)
            w.s(r0, n)
            w.s(r1, n)
        else:
            w.u(0, 1)
        n = _nbits(tx, ty) if (tx, ty) != (0, 0) else 0
        w.u(n, 5)
        if n:
            w.s(tx, n)
            w.s(ty, n)
        out += w.bytes()
    if 'cx' in f:
        mul, add = f['cx']
        w = _BitWriter()
        w.u(add is not None, 1)
        w.u(mul is not None, 1)
        n = _nbits(*((mul or ()) + (add or ())))
        w.u(n, 4)
        for v in (mul or ()) + (add or ()):
            w.s(v, n)
        out += w.bytes()
    if 'ratio' in f:
        out += struct.pack('<H', f['ratio'])
    if 'name' in f:
        out += f['name'] + b'\0'
    if 'clip' in f:
        out += struct.pack('<H', f['clip'])
    out += f.get('rest', b'')
    return bytes(out)


WIRE_DEPTH = 5     # in the fill's sprite, over its two layers


def patch_health(data):
    """protohud.gfx with the 2008 health bar (see above); unchanged if its parts are not there."""
    ids = image_ids(data)
    strip_picture, wire = ids.get('protohud__I109.dds'), ids.get('protohud__I10B.dds')
    if None in (strip_picture, wire):
        return data
    sprite = _sprite_placing(data, b'normHealth')
    if sprite is None:
        return data
    strip = {f['char'] for f in _places(data, sprite) if f['depth'] == 8 and 'char' in f}
    if len(strip) != 1:
        return data
    shape = strip.pop()
    brackets = {f['char'] for f in _places(data, sprite) if f['depth'] == 12 and 'char' in f
                and f.get('cx') == ((256, 256, 256, 230), None)}
    bracket = brackets.pop() if len(brackets) == 1 else None
    # The wire's shape (600 x 8 units at y 7..15) repeats its 128 x 128 picture (four knots)
    # every 96 x 8 units (15 and 1.25 twips a pixel), starting at its top.
    data, n = refill(data, strip_picture, wire, kind=0x40, matrix=_matrix(15.0, 1.25, 0, 140),
                     shape_filter=lambda d, body: struct.unpack_from('<H', d, body)[0] == shape)
    if n != 1:
        return data
    data = _define_before(data, wire, shape)

    places = _places(data, sprite)
    # The fill: the sprite under the normal health's mask (normHPMask), cut to the health.
    masks = [f for f in places if f.get('name') == b'normHPMask' and 'clip' in f]
    fills = {f['char'] for f in places if masks and masks[0]['depth'] < f['depth'] <= masks[0]['clip']
             and 'char' in f and not f['move'] and f.get('cx') == ((256, 256, 256, 230), None)}
    fill = fills.pop() if len(fills) == 1 else None
    lines = _sprite_placing(data, b'mcScanlines')

    def edit(f):
        if f.get('char') == shape and f['depth'] == 8 and not f['move']:
            # Behind the fill, where the bar is empty; in the bar's own mask (BGMask), which cuts
            # it to the health the player can have. 14.4 units tall about the bar's middle (the
            # bar is y -10..0).
            sx, _, r0, r1, tx, _ = f['matrix']
            f['matrix'] = (sx, 117965, r0, r1, tx, -496)
            f['cx'] = ((256, 256, 256, 245), None)
            return True
        if f['depth'] == 12 and f.get('char') == bracket:
            f['cx'] = ((256, 256, 256, 0), None)  # the bracket: hidden
            return True
        if f['depth'] == 6 and f.get('cx') and f['cx'][1] and f['cx'][1][:3] == (255, 234, 207):
            f['cx'] = ((0, 0, 0, 80), (60, 58, 58, 0))  # the empty part: faint see-through grey
            return True
        return False
    data = edit_places(data, sprite, edit)
    # Over the fill: the same wire in the fill's sprite (placed at 305, -10 in normHealth), so
    # the fill's mask cuts it with the fill.
    if fill is not None:
        data = add_place(data, fill, {'move': 0, 'depth': WIRE_DEPTH, 'char': shape,
                                      'matrix': (65536, 117965, 0, 0, 0, -296),
                                      'cx': ((256, 256, 256, 245), None)})
    # The thin red lines behind the bar's left end (mcScanlines) are not in the 2008 bar.
    if lines is not None:
        def hide(f):
            if f['move'] or 'char' not in f:
                return False
            mul, add = f.get('cx') or ((256, 256, 256, 256), None)
            f['cx'] = ((mul[0], mul[1], mul[2], 0), add)
            return True
        data = edit_places(data, lines, hide)
    return data


def add_place(data, sprite_id, fields):
    """The movie with a PlaceObject2 (fields as _parse_place gives) added to the first frame of
    one sprite."""

    def walk(pos, end):
        out, changed = bytearray(), False
        for code, head, body, tag_end in pm.tags(data, pos, end):
            if code == 39 and not changed:
                sid = struct.unpack_from('<H', data, body)[0]
                if sid == sprite_id:
                    inner = bytearray()
                    added = False
                    for c2, h2, b2, e2 in pm.tags(data, body + 4, tag_end):
                        if c2 == 1 and not added:
                            inner += pm.tag(26, _build_place(fields))
                            added = True
                        inner += data[h2:e2]
                    if added:
                        out += pm.tag(39, data[body:body + 4] + bytes(inner))
                        changed = True
                        continue
                else:
                    inner, inner_changed = walk(body + 4, tag_end)
                    if inner_changed:
                        out += pm.tag(39, data[body:body + 4] + inner)
                        changed = True
                        continue
            out += data[head:tag_end]
        return bytes(out), changed

    start = pm.movie_start(data)
    rest, changed = walk(start, len(data))
    return pm.with_length(data[:start] + rest) if changed else data


def _define_before(data, image_id, shape_id):
    """The movie with the external image `image_id` (tag 1001) defined before shape `shape_id`,
    which now fills with it (a character is defined before it is used)."""
    start = pm.movie_start(data)
    tags = list(pm.tags(data, start, len(data)))
    ids = [struct.unpack_from('<H', data, body)[0] if code in (1001, 2, 22, 32, 83) else None
           for code, _, body, _ in tags]
    at_image = next(i for i, (t, c) in enumerate(zip(tags, ids)) if t[0] == 1001 and c == image_id)
    at_shape = next(i for i, (t, c) in enumerate(zip(tags, ids)) if t[0] != 1001 and c == shape_id)
    if at_image < at_shape:
        return data
    order = list(range(len(tags)))
    order.remove(at_image)
    order.insert(at_shape, at_image)
    out = bytearray(data[:start])
    for i in order:
        out += data[tags[i][1]:tags[i][3]]
    return pm.with_length(bytes(out))


def _places(data, sprite_id):
    """The fields of the PlaceObject2/3 tags of one sprite (see _parse_place)."""
    out = []

    def walk(pos, end):
        for code, _, body, tag_end in pm.tags(data, pos, end):
            if code == 39:
                if struct.unpack_from('<H', data, body)[0] == sprite_id:
                    for c2, _, b2, e2 in pm.tags(data, body + 4, tag_end):
                        if c2 in (26, 70):
                            out.append(_parse_place(data, b2, c2, e2))
                else:
                    walk(body + 4, tag_end)
    walk(pm.movie_start(data), len(data))
    return out


def _sprite_placing(data, name):
    """The id of the sprite placed under `name` (the first such placement)."""
    found = []

    def walk(pos, end):
        for code, _, body, tag_end in pm.tags(data, pos, end):
            if found:
                return
            if code == 39:
                walk(body + 4, tag_end)
            elif code in (26, 70) and data[body] & 0x22 == 0x22:
                f = _parse_place(data, body, code, tag_end)
                if f.get('name') == name:
                    found.append(f['char'])
    walk(pm.movie_start(data), len(data))
    return found[0] if found else None
