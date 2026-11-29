#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The alpha mod's HUD: the game's HUD as the earliest footage of the game shows it.

That footage (filmed off a screen, a year and more before the game) has one thing on the screen:
a small map in the bottom left corner. Traced on its sharpest frames set straight (b85: the
twenty-four sharpest of its corner, the outline drawn over frame 069 enlarged five times and laid
over three others; b81's line was a guess at the same four thorns that stood off the plate, and
its plate an egg):

  - a plate, taller than wide (about 110 by 147 of the HUD's 1280 x 720): a hexagon of sorts
    with rounded corners, its rim a band of pale grey, the map in it dark and a little
    see-through;
  - the map is the city's grid: white streets a third as wide as their pitch, the avenues
    heavier, on dark blocks; five or six streets down the plate when Alex stands, more as he
    runs;
  - the plate sits in a skin stretched out to four thorns: up and a little to the left, to the
    right and down, down, and to the left. The skin is a veil with a pale edge about three units
    wide.

The skin's own shape is not the footage's any more but that of a minimap drawn after it, which
its player sent a picture of (b86): the footage is too soft to show the edge between the thorns,
and what was traced from it (b85) he found the wrong shape. The whole star is on the screen (in
the footage two of its thorns run off it).

The footage has no health bar. The mod keeps the game's, in the same hand (asked for: "keep the
health bar, but in the alpha's style"): a small star of the same skin with the game's own
hooded head on its plate, and out of its right thorn the bar, a dark plate between two pale
lines with a white fill, cut slanting at its end.

protohud.gfx (patch_hud): the minimap smaller and in the corner; the map cut to the plate's own
outline (the game's round mask redrawn as that outline); a dark plate under the map (where the
island ends the game's map is clear); the overlay's picture larger for the thorns; the
disguise's and the awareness's discs off the screen; the overlay tinted by the alert as the
2008 mod's ring is; the health bar (patch_health). Its pictures in fe_ingame (ALPHA_PICTURES,
ALPHA_FILTERS): the overlay is the skin, its line and the plate's rim; the picture behind the
map is the plate; the N is clear; the map is white streets on dark; the health bar's emblem is
the small star. In fe_permanent (PERMANENT_PICTURES) the zones' colours over the map are clear.

The map's zoom is the engine's (game/p1/minimap.cpp: 220, 160 and 75 hundredths by Alex's speed
become ALPHA_ZOOM); the red opening is the picture's (post_process.frag, the health sent by
game/p1/console.cpp, THEORDER_BETA with h). The game folder is only read; scripts/proto_menu.py
writes the overrides, for a loose dump and for one in archives alike."""
import math
import struct

import proto_beta as pb
import proto_menu as pm

# The minimap in the footage, in the HUD's 1280 x 720.
MINIMAP_CENTRE = (120.0, 588.0)    # the plate's middle: the whole star on the screen (the game's ring: 178, 589)
MINIMAP_SCALE = 0.76               # the minimap's size: the marks the game keeps at its ring's edge sit on the plate's sides
MINIMAP_ORIGIN = (6.0, -4.0)       # what the map and its marks turn about, from the minimap's own origin
OVERLAY_SCALE = 1.3                # the overlay's picture drawn this much larger: room for the thorns
OVERLAY_HALF = 128                 # half the overlay's shape, in the HUD's units (its picture is 512 across)
OFF = (-4000, -4000)               # where the parts the footage does not have are put
GONE = (b'perceptionHUD', b'awarenessHUD')
# The plate's outline about its middle, in the HUD's units on the screen (clockwise from its top
# left corner; its corners are rounded off: outline()).
PLATE = ((-43, -62), (6, -68), (38, -50), (53, 0), (44, 50), (4, 79), (-38, 60), (-57, -4))
PLATE_HALF = 55.0                  # the plate's half width
CORNER = 6.0                       # how far from its point a corner is cut and rounded
RIM = 5.0                          # the rim's width
CLIP = 0.945                       # the map's mask: the outline this much smaller (its edge under the rim)
# The skin's edge: its four thorns' tips about the plate's middle, and from each tip to the next
# (clockwise) the points the edge passes. Traced from a picture its player sent of a minimap
# drawn after the same footage ("the star is done better here"; b85's, traced from the footage
# itself, he found the wrong shape): from the top thorn the edge comes down onto the plate's top,
# runs along it to a shoulder past the plate's top right corner, and down to the right thorn; the
# other three sides are hollow curves that come in to the plate between the thorns. The bottom
# thorn is a long thin stem.
TIPS = {'top': (-50, -109), 'right': (105, 47), 'bottom': (-2, 124), 'left': (-112, -7)}
SKIN = (('top', ((-43, -85), (-30, -70), (-5, -67), (35, -66), (55, -63), (63, -52), (66, -25), (72, 25), (85, 37))),
        ('right', ((85, 41), (67, 43), (50, 53), (35, 67), (20, 80), (10, 90), (5, 106))),
        ('bottom', ((-8, 106), (-9, 90), (-15, 75), (-30, 60), (-45, 47), (-60, 35), (-75, 23), (-93, 10))),
        ('left', ((-95, -17), (-80, -25), (-67, -40), (-58, -60), (-53, -85))))
LINE = (226, 220, 204)             # the skin's edge: a pale bone
LINE_WIDTH = 3.0                   # ... its width
VEIL = ((190, 186, 174), 138)      # the skin: its colour and alpha
RIM_GREY = (184, 180, 168)         # the plate's rim
MAP_STREET, MAP_BLOCK = (246, 246, 241), (50, 48, 46)
MAP_ALPHA = (168, 120)             # the blocks' alpha and the water's (the plate under them is see-through too)
PLATE_DARK = ((18, 17, 16), 128)   # the plate under the map: its colour and alpha
BEHIND = 'protohud__I1C3.dds'      # the picture behind the game's map (its red lines): the plate
OVERLAY = 'protohud__I1D0.dds'     # the game's ring
EMBLEM = 'protohud__IF0.dds'       # the health bar's emblem (the hooded head)
# The map's zoom in hundredths, standing, running and at speed (the game's: 220, 160, 75): the
# streets' pitch on the plate about 25, 19 and 12 units (the footage's standing frames have 24
# to 25, its running ones 17).
ALPHA_ZOOM = (132, 100, 62)


def outline(scale=1.0):
    """The plate's outline about the plate's middle, clockwise: [(x, y)] in the HUD's units on
    the screen, times `scale`. Its sides stay straight; each corner is cut off CORNER from its
    point and the cut rounded."""
    corners = [(float(x), float(y)) for x, y in PLATE]
    points = []
    for i, (x, y) in enumerate(corners):
        for ox, oy in (corners[i - 1], corners[(i + 1) % len(corners)]):
            length = math.hypot(ox - x, oy - y)
            t = min(CORNER, 0.42 * length) / length
            points.append((x + (ox - x) * t, y + (oy - y) * t))
    for _ in range(2):
        cut = []
        for i, (x0, y0) in enumerate(points):
            x1, y1 = points[(i + 1) % len(points)]
            cut.append((0.75 * x0 + 0.25 * x1, 0.75 * y0 + 0.25 * y1))
            cut.append((0.25 * x0 + 0.75 * x1, 0.25 * y0 + 0.75 * y1))
        points = cut
    return [(x * scale, y * scale) for x, y in points]


def _through(points, steps=10):
    """A smooth open curve through `points` (Catmull-Rom; its ends are points it stops at)."""
    out = []
    last = len(points) - 1
    for i in range(last):
        p0, p1, p2, p3 = points[max(i - 1, 0)], points[i], points[i + 1], points[min(i + 2, last)]
        for step in range(steps):
            t = step / steps
            out.append(tuple(0.5 * (2 * p1[k] + (p2[k] - p0[k]) * t + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t * t
                                    + (3 * p1[k] - p0[k] - 3 * p2[k] + p3[k]) * t ** 3) for k in (0, 1)))
    return out


def skin(scale=1.0, turn=0.0):
    """The skin's edge with its four thorns: [(x, y)] about the plate's middle, in the HUD's
    units on the screen, clockwise from the top thorn's tip; `turn`: turned by so many degrees."""
    names = [name for name, _ in SKIN]
    points = []
    for i, (name, way) in enumerate(SKIN):
        points += _through([TIPS[name], *way, TIPS[names[(i + 1) % len(names)]]])
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    return [((x * c - y * s) * scale, (x * s + y * c) * scale) for x, y in points]


SOLID = bytes((1, 0, 255, 255, 255, 0, 0x10))    # one solid fill, no lines; 1 fill bit, 0 line bits


def polygon_shape(shape_id, points):
    """A DefineShape tag's body: `points` (twips) as one filled outline of straight edges."""
    points = [(int(round(x)), int(round(y))) for x, y in points]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    w = pb._BitWriter()
    n = pb._nbits(min(xs), max(xs), min(ys), max(ys))
    w.u(n, 5)
    for v in (min(xs), max(xs), min(ys), max(ys)):
        w.s(v, n)
    out = bytearray(struct.pack('<H', shape_id) + w.bytes() + SOLID)
    w = pb._BitWriter()
    x, y = points[0]
    w.u(0, 1)               # a style change: no new styles, no line, no fill 1; fill 0, a move
    w.u(0b00011, 5)
    n = pb._nbits(x, y)
    w.u(n, 5)
    w.s(x, n)
    w.s(y, n)
    w.u(1, 1)               # fill 0: the first style
    for nx, ny in points[1:] + points[:1]:
        dx, dy = nx - x, ny - y
        x, y = nx, ny
        if (dx, dy) == (0, 0):
            continue
        n = max(pb._nbits(dx, dy), 2)
        w.u(0b11, 2)        # an edge, straight
        w.u(n - 2, 4)
        w.u(1, 1)           # a general line: both deltas
        w.s(dx, n)
        w.s(dy, n)
    w.u(0, 6)               # the end
    return bytes(out + w.bytes())


def shape_polygon(body):
    """[(x, y)] in twips of a shape made by polygon_shape, or None for any other shape."""
    bits = ''.join(f'{b:08b}' for b in body[2:])
    pos = 0

    def u(n):
        nonlocal pos
        v = int(bits[pos:pos + n] or '0', 2)
        pos += n
        return v

    def s(n):
        v = u(n)
        return v - (1 << n) if n and v >> (n - 1) else v
    n = u(5)
    pos += 4 * n
    pos = (pos + 7) // 8 * 8
    if body[2 + pos // 8:2 + pos // 8 + len(SOLID)] != SOLID:
        return None
    pos += 8 * len(SOLID)
    if u(1) != 0 or u(5) != 0b00011:
        return None
    n = u(5)
    x, y = s(n), s(n)
    u(1)
    points = [(x, y)]
    while pos + 6 <= len(bits):
        if u(1) == 0:
            return points[:-1] if u(5) == 0 and len(points) > 3 and points[-1] == points[0] else None
        if u(1) != 1:
            return None
        n = u(4) + 2
        if u(1) != 1:
            return None
        x, y = x + s(n), y + s(n)
        points.append((x, y))
    return None


def shape_tag(data, shape_id):
    """(code, body start, end) of the shape's tag on the main timeline, or None."""
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code in (2, 22, 32, 83) and struct.unpack_from('<H', data, body)[0] == shape_id:
            return code, body, end
    return None


def shape_bounds(data, shape_id):
    """(x0, x1, y0, y1) of a shape's bounds in the HUD's units, or None."""
    found = shape_tag(data, shape_id)
    if not found:
        return None
    bits = ''.join(f'{b:08b}' for b in data[found[1] + 2:found[1] + 20])
    n = int(bits[:5], 2)
    values = []
    for i in range(4):
        v = int(bits[5 + i * n:5 + (i + 1) * n], 2)
        values.append((v - (1 << n) if v >> (n - 1) else v) / 20)
    return tuple(values)


def replace_shape(data, shape_id, body):
    """The movie with the shape `shape_id` (a tag of the main timeline) redrawn."""
    start = pm.movie_start(data)
    out, changed = bytearray(data[:start]), False
    for code, head, tag_body, end in pm.tags(data, start, len(data)):
        if code in (2, 22, 32, 83) and struct.unpack_from('<H', data, tag_body)[0] == shape_id:
            out += pm.tag(2, body)
            changed = True
        else:
            out += data[head:end]
    return pm.with_length(bytes(out)) if changed else data


def has_plate(data):
    """Whether a HUD movie is the alpha's: its minimap's mask is the plate's outline."""
    root = {}

    def look(f):
        if f.get('name') == b'minimapHUD' and 'char' in f:
            root['minimap'] = f['char']
        return False
    pb.edit_root_places(data, look)
    for f in pb._places(data, root.get('minimap')) or [] if 'minimap' in root else []:
        if 'clip' in f and 'char' in f:
            tag = shape_tag(data, f['char'])
            return bool(tag and shape_polygon(data[tag[1]:tag[2]]))
    return False


def has_bar(data):
    """Whether a HUD movie has the alpha's health bar: its plate lies in the bar's sprite."""
    sprite = pb._sprite_placing(data, b'normHealth')
    places = pb._places(data, sprite) if sprite is not None else []
    lines = [f for f in places or [] if f['depth'] in (5, 7, 9) and 'char' in f and not f['move']]
    return len(lines) == 3 and len({f['char'] for f in lines}) == 1


def alpha_hud(data):
    """protohud.gfx as the alpha's, or None when the HUD is not laid out as the game's: all of
    it or none (the map's zoom, the picture's red edges and the pictures are made for it)."""
    made = patch_hud(data)
    return made if has_plate(made) else None


def patch_hud(data):
    """protohud.gfx as the alpha's (see the module's text); unchanged in what is not found."""
    def locate(acts):
        found = pm.function_body(acts, data, 'SetAwarenessWatched')
        if not found:
            return None
        at, params = found
        state = next(iter(params.values()), pm.Reg(2))
        return at, at, pb.ring_colour(state)
    try:
        data = pb.edit_deep(data, locate, 'SetAwarenessWatched')
    except ValueError:
        pass
    k = MINIMAP_SCALE
    ox, oy = MINIMAP_ORIGIN
    root = {}

    def place(f):
        if f['move'] or 'matrix' not in f:
            return False
        sx, sy, r0, r1, tx, ty = f['matrix']
        if f.get('name') == b'minimapHUD':
            root['minimap'] = f.get('char')
            x, y = MINIMAP_CENTRE[0] - k * ox, MINIMAP_CENTRE[1] - k * oy
            f['matrix'] = (round(sx * k), round(sy * k), r0, r1, round(x * 20), round(y * 20))
            return True
        if f.get('name') in GONE:
            f['matrix'] = (sx, sy, r0, r1, OFF[0] * 20, OFF[1] * 20)
            return True
        return False
    data = pb.edit_root_places(data, place)
    minimap = root.get('minimap')
    inside = pb._places(data, minimap) if minimap is not None else None
    if not inside:
        return data
    ids = pb.image_ids(data)
    masks = [f for f in inside if 'clip' in f and 'char' in f and not f['move']]
    overlay = next((f for f in inside if f.get('name') == b'minimapOverlay' and 'char' in f), None)
    behind = set(pb._shapes_with(data, ids[BEHIND])) if BEHIND in ids else set()
    ring = set(pb._shapes_with(data, ids[OVERLAY])) if OVERLAY in ids else set()
    if len(masks) != 1 or overlay is None or not ring:
        return data
    # The map's mask: the plate's outline (in the minimap's own units) about the map's middle.
    mask = masks[0]['char']
    data = replace_shape(data, mask, polygon_shape(mask, [(x / k * 20, y / k * 20) for x, y in outline(CLIP)]))
    lines = {f['char'] for f in inside
             if 'char' in f and behind & {g.get('char') for g in (pb._places(data, f['char']) or [])}}

    def within(f):
        if f['move']:
            return False
        if 'clip' in f and f.get('char') == mask:
            f['matrix'] = (65536, 65536, 0, 0, round(ox * 20), round(oy * 20))
            return True
        if f.get('name') == b'map':                 # (the game's is 192 of 256; the picture has its own alpha now)
            f['cx'] = ((256, 256, 256, 256), None)
            return True
        if f.get('name') == b'player':              # Alex's mark red: white would be lost on the white streets
            c = pb.MINIMAP_RED
            f['cx'] = ((c >> 16) + 1, ((c >> 8) & 255) + 1, (c & 255) + 1, 256), None
            return True
        if f.get('char') in lines:                  # the game's red lines behind its map: not shown
            mul, add = f.get('cx') or ((256, 256, 256, 256), None)
            f['cx'] = ((mul[0], mul[1], mul[2], 0), (add[0], add[1], add[2], 0) if add else None)
            return True
        return False
    data = pb.edit_places(data, minimap, within)
    # The plate under the map: the picture behind the map once more, plainly (the game's own
    # place of it adds its light in red), its middle on the map's.
    bounds = shape_bounds(data, next(iter(behind))) if len(behind) == 1 else None
    depth = max((f['depth'] for f in inside if f['depth'] < masks[0]['depth']), default=0) + 1
    if bounds and bounds[1] > bounds[0] and bounds[3] > bounds[2] and depth < masks[0]['depth']:
        x0, x1, y0, y1 = bounds
        data = pb.add_place(data, minimap, {'move': 0, 'depth': depth, 'char': next(iter(behind)), 'matrix': (
            65536, 65536, 0, 0, round((ox - (x0 + x1) / 2) * 20), round((oy - (y0 + y1) / 2) * 20))})
    # The overlay's picture larger, its middle on the map's: the thorns reach past where the
    # game's ring ends.
    at = overlay.get('matrix') or (65536, 65536, 0, 0, 0, 0)

    def larger(f):
        if f['move'] or f.get('char') not in ring or 'matrix' not in f:
            return False
        sx, sy, r0, r1, tx, ty = f['matrix']
        f['matrix'] = (round(sx * OVERLAY_SCALE), round(sy * OVERLAY_SCALE), r0, r1,
                       round(ox * 20) - at[4], round(oy * 20) - at[5])
        return True
    return patch_health(pb.edit_places(data, overlay['char'], larger))


# ---- the health bar, in the alpha's hand
#
# The game's bar (sprite normHealth in healthHUD) is flat layers 600 units long and 10 high, each
# cut by a mask the game slides along it: the backing by BGMask (the health Alex can have), the
# red fill by normHPMask (the health he has), and others for what was lost, gained and the
# critical mass. Under it lie a thin strip and a bracket, behind it red scan lines; left of it the
# emblem, the hooded head.
BAR_PLATE = 16.0        # the bar's plate: its height (the fill keeps the game's 10)
BAR_LINE = 1.4          # the pale lines along the plate's top and bottom: their width
BAR_SLANT = 7.0         # how far the bar's end leans over the plate's height
BAR_FILL = (244, 242, 234)
BAR_PLATE_ALPHA = 226
EMBLEM_GROW = 1.25      # the emblem's picture drawn this much larger: room for its thorns
EMBLEM_SCALE = 0.31     # the emblem's star: the minimap's this much smaller ...
EMBLEM_TURN = -30.2     # ... and turned, so that its right thorn runs into the bar


def _tint(colour, alpha=256):
    """A colour transform that makes a white shape `colour`."""
    return (tuple(round(c * 256 / 255) for c in colour) + (alpha,), None)


def patch_health(data):
    """protohud.gfx with the health bar in the alpha's hand: a dark plate between two pale
    lines, a white fill, every mask's end slanting, the strip, the bracket and the scan lines
    not shown, the emblem's picture larger; unchanged if the bar is not laid out as the game's."""
    sprite = pb._sprite_placing(data, b'normHealth')
    if sprite is None:
        return data
    places = pb._places(data, sprite)
    first = [f for f in places if not f['move'] and 'char' in f]
    cream = (255, 234, 207)
    backing = next((f for f in first if f['depth'] == 6 and f.get('cx') and f['cx'][1] and f['cx'][1][:3] == cream
                    and 'matrix' in f), None)
    mask = next((f for f in first if f.get('name') == b'BGMask' and 'clip' in f and 'matrix' in f), None)
    fill_mask = next((f for f in first if f.get('name') == b'normHPMask' and 'clip' in f), None)
    if not backing or not mask or not fill_mask or not mask['depth'] < 5 < 9 < mask['clip'] \
            or any(f['depth'] in (5, 7, 9) for f in places):
        return data
    fills = {f['char'] for f in first if fill_mask['depth'] < f['depth'] <= fill_mask['clip']
             and f.get('cx') == ((256, 256, 256, 230), None)}
    inner = [f for f in pb._places(data, mask['char']) or [] if 'char' in f and 'matrix' in f]
    if len(fills) != 1 or len(inner) != 1:
        return data
    mask_shape = inner[0]['char']
    bounds = shape_bounds(data, mask_shape)
    if not bounds or bounds[0] != 0 or bounds[2] != 0 or bounds[1] <= 0 or bounds[3] <= 0:
        return data
    fill = fills.pop()
    strip_chars = {f['char'] for f in first if f['depth'] == 8}
    bar_x, bar_y = backing['matrix'][4:]
    grow = BAR_PLATE / 10
    top = bar_y / 20 - (BAR_PLATE - 10) / 2          # the plate's top, in normHealth

    def bar(f):
        if 'char' not in f or f['move']:
            return False
        if f.get('char') == backing['char'] and f['depth'] == 6:   # the game's pale backing: the plate is there now
            mul, add = f.get('cx') or ((256, 256, 256, 256), None)
            f['cx'] = ((mul[0], mul[1], mul[2], 0), add)
            return True
        if f.get('name') == b'mcScanlines':             # the red lines behind the bar
            f['cx'] = ((256, 256, 256, 0), None)
            return True
        return False
    data = pb.edit_places(data, sprite, bar)
    # The bar's other states (hurt, the critical mass) put a backing that flashes in their colour
    # in its place: over the plate now, and as tall as it.
    for owner in {f['char'] for f in places if f['depth'] == 6 and 'char' in f and f['char'] != backing['char']}:
        inside = pb._places(data, owner) or []
        strips = {f['depth'] for f in inside if 'char' in f and f['char'] in strip_chars}

        def state(f):
            if f['depth'] in strips and 'cx' in f:      # its strip under the bar, at every step of its flash
                mul, add = f['cx']
                mul = mul or (256, 256, 256, 256)
                f['cx'] = ((mul[0], mul[1], mul[2], 0), (add[0], add[1], add[2], 0) if add else None)
                return True
            if f.get('char') != backing['char'] or f['move'] or 'matrix' not in f:
                return False
            sx, _, r0, r1, tx, ty = f['matrix']
            f['matrix'] = (sx, round(grow * 65536), r0, r1, tx, round(ty - (BAR_PLATE - 10) / 2 * 20))
            return True
        data = pb.edit_places(data, owner, state)
    # The thin strip under the bar and the bracket at its start: not shown, wherever they are.
    for depth in (8, 12):
        for char in {f['char'] for f in first if f['depth'] == depth}:
            data = pb.hide_char(data, char)

    def white(f):                                       # the fill and its light: white for the game's reds
        add = (f.get('cx') or (None, None))[1]
        if f['move'] or not add:
            return False
        f['cx'] = (f['cx'][0], (BAR_FILL if add[1] < 40 else (255, 255, 252)) + (add[3],))
        return True
    data = pb.edit_places(data, fill, white)
    # Every mask's end slants (the game slides them: the end keeps its lean wherever it is).
    lean = BAR_SLANT * (bounds[3] * inner[0]['matrix'][1] / 65536) / BAR_PLATE / (mask['matrix'][0] / 65536)
    x1, y1 = bounds[1] * 20, bounds[3] * 20
    data = replace_shape(data, mask_shape, polygon_shape(mask_shape, [(0, 0), (x1, 0), (x1 - lean * 20, y1), (0, y1)]))
    # The plate and the two pale lines along it, in the backing's mask (which cuts them to the
    # health Alex can have): one white bar a unit high, placed three times.
    white_bar = max(pb._char_ids(data)) + 1
    length = 600 * 20
    made = pb._define_at(data, sprite, pm.tag(2, polygon_shape(white_bar, [(0, 0), (length, 0), (length, 20), (0, 20)])))
    if made is data:
        return data
    data = made
    for depth, y, tall, tint in ((5, top, BAR_PLATE, _tint(PLATE_DARK[0], BAR_PLATE_ALPHA)),
                                 (7, top - BAR_LINE / 2, BAR_LINE, _tint(LINE, 240)),
                                 (9, top + BAR_PLATE - BAR_LINE / 2, BAR_LINE, _tint(LINE, 240))):
        data = pb.add_place(data, sprite, {'move': 0, 'depth': depth, 'char': white_bar, 'cx': tint,
                                           'matrix': (65536, round(tall * 65536), 0, 0, bar_x, round(y * 20))})
    # The emblem's picture larger, about its own middle (its shape is).
    ids = pb.image_ids(data)
    heads = set(pb._shapes_with(data, ids[EMBLEM])) if EMBLEM in ids else set()

    def larger(f):
        if f['move'] or f.get('char') not in heads or 'matrix' not in f:
            return False
        sx, sy, r0, r1, tx, ty = f['matrix']
        f['matrix'] = (round(sx * EMBLEM_GROW), round(sy * EMBLEM_GROW), r0, r1, tx, ty)
        return True
    owners = set()

    def find(pos, end, owner):
        for code, _, body, tag_end in pm.tags(data, pos, end):
            if code == 39:
                find(body + 4, tag_end, struct.unpack_from('<H', data, body)[0])
            elif code in (26, 70) and owner is not None and pb._parse_place(data, body, code, tag_end).get('char') in heads:
                owners.add(owner)
    if heads:
        find(pm.movie_start(data), len(data), None)
    for owner in sorted(owners):
        data = pb.edit_places(data, owner, larger)
    return data


BEHIND_BOUNDS = (-141.0, 115.0, -112.0, 116.0)   # the picture behind the map: its shape in the game's HUD


def _mask(size, k, points):
    """The outline `points` filled, about the picture's middle; k: the picture's pixels to a unit."""
    from PIL import Image, ImageDraw
    m = Image.new('L', size, 0)
    ImageDraw.Draw(m).polygon([(size[0] / 2 + x * k[0], size[1] / 2 + y * k[1]) for x, y in points], fill=255)
    return m


def _turned(points, degrees):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return [(x * c - y * s, x * s + y * c) for x, y in points]


def _skin_picture(size, k, scale=1.0, turn=0.0, window=None):
    """The skin with its pale edge and four thorns, and the plate's rim in it, about the
    picture's middle; k: the picture's pixels to one of the HUD's units on the screen. `window`:
    what the plate holds inside its rim (None: nothing, the map is seen through it; a colour and
    alpha: a plate of its own)."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    up = 3
    W, H = size[0] * up, size[1] * up
    k = k * up
    edge = skin(scale, turn)
    plate_points = _turned(outline(scale), turn)
    inside = _turned(outline(scale * (1 - RIM / PLATE_HALF)), turn)
    soft = ImageFilter.GaussianBlur(up * 0.45)
    star = _mask((W, H), (k, k), edge).filter(soft)
    plate = _mask((W, H), (k, k), plate_points).filter(soft)
    hole = _mask((W, H), (k, k), inside).filter(soft)
    # the edge: a line of even width that thins to nothing at each thorn's tip
    tips = [((x * math.cos(math.radians(turn)) - y * math.sin(math.radians(turn))) * scale,
             (x * math.sin(math.radians(turn)) + y * math.cos(math.radians(turn))) * scale) for x, y in TIPS.values()]
    line = Image.new('L', (W, H), 0)
    draw = ImageDraw.Draw(line)
    full = LINE_WIDTH * math.sqrt(scale) * k
    for i, (x, y) in enumerate(edge):
        nx, ny = edge[(i + 1) % len(edge)]
        near = min(math.hypot(x - tx, y - ty) for tx, ty in tips) / (9.0 * scale)
        width = full * min(1.0, 0.3 + 0.7 * near)
        r = width / 2
        draw.line((W / 2 + x * k, H / 2 + y * k, W / 2 + nx * k, H / 2 + ny * k), fill=255, width=max(1, round(width)))
        draw.ellipse((W / 2 + x * k - r, H / 2 + y * k - r, W / 2 + x * k + r, H / 2 + y * k + r), fill=255)
    line = line.filter(soft)
    # ... and the plate's own outer edge, the same pale line
    own = Image.new('L', (W, H), 0)
    draw = ImageDraw.Draw(own)
    for i, (x, y) in enumerate(plate_points):
        nx, ny = plate_points[(i + 1) % len(plate_points)]
        draw.line((W / 2 + x * k, H / 2 + y * k, W / 2 + nx * k, H / 2 + ny * k), fill=255, width=max(1, round(full * 0.85)))
    own = own.filter(soft)
    grain = pb._noise((W, H), 82, up * 1.5).point(lambda v: 128 + (v - 128) // 6)
    bone = Image.merge('RGB', [ImageChops.add(Image.new('L', (W, H), c), grain, 1, -128) for c in LINE]).convert('RGBA')

    def pale(mask):
        layer = bone.copy()
        layer.putalpha(mask.point(lambda v: v * 244 // 255))
        return layer
    out = Image.new('RGBA', (W, H), VEIL[0] + (0,))
    shadow = Image.new('RGBA', (W, H), (12, 11, 10, 0))
    shadow.putalpha(ImageChops.lighter(line, own).filter(ImageFilter.GaussianBlur(up * 1.8)).point(lambda v: v * 70 // 255))
    out.alpha_composite(shadow)                         # a dark breath under the lines: they read on a pale street
    veil = Image.new('RGBA', (W, H), VEIL[0] + (0,))
    veil.putalpha(ImageChops.subtract(star, plate).point(lambda v: v * VEIL[1] // 255))
    out.alpha_composite(veil)
    out.alpha_composite(pale(ImageChops.subtract(line, plate)))     # (under the plate the edge is the plate's own)
    rim = Image.new('RGBA', (W, H), RIM_GREY + (0,))
    rim.putalpha(ImageChops.subtract(plate, hole).point(lambda v: v * 236 // 255))
    out.alpha_composite(rim)
    if window:
        dark = Image.new('RGBA', (W, H), window[0] + (0,))
        dark.putalpha(hole.point(lambda v: v * window[1] // 255))
        out.alpha_composite(dark)
    out.alpha_composite(pale(own))
    if not window:                                      # the map is seen through the plate
        alpha = ImageChops.multiply(out.getchannel('A'), hole.point(lambda v: 255 - v))
        out.putalpha(alpha)
    return out.resize(size, Image.LANCZOS)


def _frame(size, box):
    """The minimap's overlay (the game's ring): the skin with its edge and four thorns, and in it
    the plate's rim round the map. The picture's middle is the map's (`box`, the game's ring in
    the picture, is not used)."""
    # the picture's pixels to one of the HUD's units on the screen
    return _skin_picture(size, size[0] / (2 * OVERLAY_HALF) / (MINIMAP_SCALE * OVERLAY_SCALE))


def _plate(size, box):
    """The picture behind the map: the dark plate itself, a little inside its rim's edge."""
    from PIL import Image, ImageFilter
    x0, x1, y0, y1 = BEHIND_BOUNDS
    up = 4
    k = (size[0] / (x1 - x0) / MINIMAP_SCALE * up, size[1] / (y1 - y0) / MINIMAP_SCALE * up)
    mask = _mask((size[0] * up, size[1] * up), k, outline(0.975))
    mask = mask.filter(ImageFilter.GaussianBlur(up * 0.6)).resize(size, Image.LANCZOS)
    out = Image.new('RGBA', size, PLATE_DARK[0] + (0,))
    out.putalpha(mask.point(lambda v: v * PLATE_DARK[1] // 255))
    return out


def _map(original):
    """The city map as the footage's: white streets as wide as the game draws them (a third of
    their pitch) on dark blocks that are a little see-through, the water more so (the plate is
    under both)."""
    def f(image):
        from PIL import Image, ImageChops, ImageFilter
        w, h = original.size
        land = original.getchannel('A').point(lambda a: 255 if a >= 192 else 0)
        light = original.convert('RGB').convert('L')
        street = ImageChops.multiply(light.point(lambda v: 255 if v >= 100 else 0), land)
        # (the game's streets with their outlines are two fifths of their pitch: a pixel off each side)
        street = street.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.6))
        grain = pb._noise((w, h), 2010, 0.8).point(lambda v: 128 + (v - 128) // 14)
        road = Image.merge('RGB', [ImageChops.add(Image.new('L', (w, h), c), grain, 1, -128) for c in MAP_STREET])
        out = Image.composite(road, Image.new('RGB', (w, h), MAP_BLOCK), street)
        blocks = land.point(lambda v: MAP_ALPHA[0] if v else MAP_ALPHA[1])
        out.putalpha(ImageChops.lighter(blocks, street))
        return out
    return f


def _emblem(original):
    """The health bar's emblem: a small star of the minimap's skin, turned so that its right
    thorn runs into the bar, and on its plate the game's own hooded head in the line's pale
    bone (its red lines dark)."""
    def f(image):
        from PIL import Image, ImageChops
        w, h = original.size
        k = w / (64 * EMBLEM_GROW)                      # the picture is 64 units across, drawn larger
        out = _skin_picture((w, h), k, EMBLEM_SCALE, EMBLEM_TURN, (PLATE_DARK[0], 238))
        box = original.getchannel('A').point(lambda a: 255 if a > 40 else 0).getbbox()
        if not box:
            return out
        head = original.crop(box)
        tall = 2 * 62 * EMBLEM_SCALE * k * 0.74         # the plate is some 124 units tall and turned
        size = (max(1, round(head.width * tall / head.height)), max(1, round(tall)))
        head = head.resize(size, Image.LANCZOS)
        r, g, b, a = head.split()
        red = ImageChops.subtract(r, g).point(lambda v: 0 if v < 60 else min(255, (v - 60) * 4))   # the game's red lines
        ink = Image.new('RGB', size, PLATE_DARK[0])
        drawn = Image.composite(ink, Image.new('RGB', size, LINE), red).convert('RGBA')
        drawn.putalpha(a)
        out.alpha_composite(drawn, ((w - size[0]) // 2, (h - size[1]) // 2))
        return out
    return f


ALPHA_PICTURES = {
    OVERLAY: _frame,                    # the minimap's overlay (the game's ring)
    'protohud__I1D3.dds': pb._clear,    # the N
    BEHIND: _plate,                     # behind the minimap (the game's red lines)
    'protohud__IF3.dds': pb._clear,     # the emblem's red glow
    'protohud__IF8.dds': pb._clear,     # the red scan lines of the emblem and the bar
}
ALPHA_FILTERS = {'protohud__I1C7.dds': _map, EMBLEM: _emblem}
# The zones' colours and the events' discs the minimap lays over its map: the footage's map is its
# streets alone (as the 2008 mod's).
PERMANENT_PICTURES = {f'hud_minimap_{name}_diffuse.dds': pb._clear for name in pb.MINIMAP_AREAS}
