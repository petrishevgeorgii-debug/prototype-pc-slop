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
    return edit_deep(data, locate, 'SetAwarenessWatched')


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
    'protohud__I10B.dds': _clear,      # the health bar's bracket
}
BETA_FILTERS = {'protohud__I1C7.dds': _grey_map}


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
        if fmt != 37 or tiling != 13 or width % 32 or height % 32:
            continue
        original = launcher_art.decode(gnf, alpha=True)  # upright
        box = original.getchannel('A').point(lambda a: 255 if a > 40 else 0).getbbox() or (0, 0, width, height)
        if name in BETA_FILTERS:
            image = BETA_FILTERS[name](original)(original.copy())
        else:
            image = BETA_PICTURES[name]((width, height), box)
        blocks = proto_prompts.tile_bc(proto_prompts.encode_bc3(image.transpose(Image.FLIP_TOP_BOTTOM)),
                                       width // 4, height // 4, 16)
        at = pos + 16 + gheader
        if at + len(blocks) > pos + total:
            continue
        out[at:at + len(blocks)] = blocks
        replaced += 1
    return bytes(out), replaced
