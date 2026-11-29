#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The alpha mod's HUD: the game's HUD as the earliest footage of the game shows it.

That footage (filmed off a screen, a year and more before the game) has one thing on the screen:
a small map in the bottom left corner, in a pale skin stretched out to four thorns, its streets a
white grid on dark. It is too soft to show more than that, and three tries at reading its shapes
off it were each found wrong by the mod's player (b81, b85, b86). What he sent instead is a
picture of a minimap someone drew after the same footage, and said to go by it: so the minimap
here is that picture's (b87), overlaid on it point for point:

  - the map's window is round, as the game's own, and a tenth wider to the left, as the
    picture's, with a thin dark ring;
  - round it a skin with a soft lighter edge: a star of four arms with hollow sides that come
    in to the window between them. The arm up and a little to the left and the one to the right
    and a little down end in points; the arm to the left and the stem straight down are cut off
    square. From the top arm the edge runs down and flattens over the window to a corner past
    its top right (b88: the edge read off the picture enlarged under a grid and drawn back over
    it; b86's and b87's, read by eye, were a kite with spikes);
  - the whole star is on the screen.

From the footage stay the map itself (white streets a third as wide as their pitch on dark
blocks, five or six streets down the window when Alex stands, more as he runs: the engine's
zoom) and the corner it sits in.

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
MINIMAP_SCALE = 0.84               # the minimap's size: the game's round window (72.5 units) is the picture's 61, its marks on the rim
MINIMAP_ORIGIN = (6.0, -4.0)       # what the map and its marks turn about, from the minimap's own origin
OVERLAY_SCALE = 1.2                # the overlay's picture drawn this much larger: room for the thorns
OVERLAY_HALF = 128                 # half the overlay's shape, in the HUD's units (its picture is 512 across)
OFF = (-4000, -4000)               # where the parts the footage does not have are put
GONE = (b'perceptionHUD', b'awarenessHUD')
# The plate: the picture's window, round about the map's middle (the game's own round window,
# its marks on the rim) and a tenth wider to the left and the top left, where the picture's is
# (b85 and b86 had a tall hexagon read off the footage, b87 a circle, which left a wide band of
# skin on that side). WINDOW: its radius every 15 degrees, clockwise on the screen from the right.
PLATE_HALF = 62.0                  # its radius where it is round
WINDOW = (62, 62, 62, 62, 62, 62, 62, 62, 62, 62, 62, 66, 70.5, 72, 71, 69, 66, 63, 61.5, 61, 61.5, 62, 62, 62)
RIM = 3.0                          # the rim's width
CLIP = 0.97                        # the map's mask: the outline this much smaller (its edge under the rim)
# The skin's edge, about the plate's middle: its corners, and from each to the next (clockwise)
# the points the edge passes. Read off the picture its player sent, enlarged six times with its
# contrast raised under a grid of ten units, and drawn back over it until the line lay on the
# picture's own edge all the way round (b86 and b87 were read by eye off a picture enlarged four
# times: their sides were up to 19 units out, the lower left most, where two of the picture's
# marks lie over the edge: a kite with spikes for the picture's star). A star of four arms with
# hollow sides that come in to the plate's ring between them (a unit to four off it): the top arm
# and the right one end in points, the left arm and the stem below are cut off square, as the
# picture's are; from the top arm the edge runs down and flattens over the plate's top to a
# corner past its top right.
CORNERS = {'top': (-54, -110), 'shoulder': (54, -63), 'right': (102, 46.5), 'stem right': (0, 110),
           'stem left': (-15, 110), 'arm low': (-115, 1), 'arm high': (-115, -13)}
SKIN = (('top', ((-49, -103), (-43, -93), (-33, -84), (-23, -77.5), (-8, -72), (7, -65), (19, -62), (36, -61))),
        ('shoulder', ((54, -53), (57, -40), (61, -27), (63, -13), (67, 3), (72, 14.5), (81, 26), (91, 36))),
        ('right', ((91, 44), (77, 41), (61, 43), (46, 49.5), (32, 58), (19, 66), (9, 73), (2, 81), (0, 91))),
        ('stem right', ()),
        ('stem left', ((-14, 96), (-16, 84.5), (-23, 71), (-31, 59.5), (-41, 49.5), (-55, 32), (-71, 13), (-81, 6), (-93, 2))),
        ('arm low', ()),
        ('arm high', ((-104, -14), (-94, -18), (-83, -27), (-73, -37), (-64, -47), (-58, -57), (-53, -68), (-51, -77),
                      (-51, -87), (-53.5, -98))))
TIPS = {name: CORNERS[name] for name in ('top', 'right')}    # the two arms that end in a point
SHOULDER = CORNERS['shoulder']
LINE = (236, 230, 210)             # the skin's edge: a lighter band along it, soft ...
LINE_WIDTH = 3.0                   # ... its width ...
LINE_ALPHA = 170                   # ... and alpha, over the skin's own
VEIL = ((196, 190, 170), 150)      # the skin: its colour and alpha
RING = ((30, 24, 21), 235)         # the plate's ring: thin and dark, as the picture's
MAP_STREET, MAP_BLOCK = (246, 246, 241), (50, 48, 46)
MAP_ALPHA = (168, 120)             # the blocks' alpha and the water's (the plate under them is see-through too)
PLATE_DARK = ((18, 17, 16), 128)   # the plate under the map: its colour and alpha
BEHIND = 'protohud__I1C3.dds'      # the picture behind the game's map (its red lines): the plate
OVERLAY = 'protohud__I1D0.dds'     # the game's ring
EMBLEM = 'protohud__IF0.dds'       # the health bar's emblem (the hooded head)
# The map's zoom in hundredths, standing, running and at speed (the game's: 220, 160, 75): the
# streets' pitch on the plate about 25, 19 and 12 units (the footage's standing frames have 24
# to 25, its running ones 17).
ALPHA_ZOOM = (120, 90, 56)


def outline(scale=1.0):
    """The plate's outline about its middle, clockwise from its top: [(x, y)] in the HUD's units
    on the screen, times `scale`: a smooth curve through WINDOW's radii, four points to each."""
    n = len(WINDOW)
    points = []
    for i in range(n * 4):
        k, part = divmod(i + n * 3, 4)                       # from the top: 270 degrees
        r0, r1, r2, r3 = (WINDOW[(k + j) % n] for j in (-1, 0, 1, 2))
        u = part / 4
        r = 0.5 * (2 * r1 + (r2 - r0) * u + (2 * r0 - 5 * r1 + 4 * r2 - r3) * u * u + (3 * r1 - r0 - 3 * r2 + r3) * u ** 3)
        angle = math.radians((k % n + u) * 360 / n)
        points.append((r * scale * math.cos(angle), r * scale * math.sin(angle)))
    return points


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
    """The skin's edge with its four arms and its corner: [(x, y)] about the plate's middle, in
    the HUD's units on the screen, clockwise from the top arm's tip; `turn`: turned by so many
    degrees. (A side with no points of its own is straight: an arm's square end.)"""
    names = [name for name, _ in SKIN]
    points = []
    for i, (name, way) in enumerate(SKIN):
        points += _through([CORNERS[name], *way, CORNERS[names[(i + 1) % len(names)]]]) if way else [CORNERS[name]]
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
    it or none (the map's zoom and the pictures are made for it)."""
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
    return patch_rest(patch_popup(patch_powers(patch_health(pb.edit_places(data, overlay['char'], larger)))))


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
EMBLEM_TURN = -30.8     # ... and turned, so that its right arm runs into the bar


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


# ---- the power wheel and the quick select
#
# The game's wheel is eleven dark red discs with orange scan lines, the powers' figures black on
# them, the pointed one on an orange disc; the quick select (the four slots on the keys 1 to 4, or
# the pad's cross) is four wedges that flash white and fade through red. The alpha's are plates
# of the HUD's, as the maps' marks: a square with four points to its corners and hollow sides,
# dark with a pale edge, drawn in the movie itself (two filled outlines, the pale one under the
# dark one: sharp at any size), the powers' figures in bone on them (ALPHA_FILTERS); the pointed
# power's plate lies on a larger white one; a thin pale ring runs through the eleven; the power in
# use keeps the game's turning ring, in gold. The four slots are the same plates.
WHEEL_POWER = 0.8           # the plate (as MARK_POWER; a little fuller: a power's figure is large)
WHEEL_BODY = 46.0           # the dark plate's points from its middle, in the wheel's units ...
WHEEL_EDGE = 50.0           # ... the pale edge's under it ...
WHEEL_CHOSEN = 58.0         # ... and the white plate's under the pointed power
WHEEL_RING = (197.0, 1.6)   # the ring through the powers: its radius (theirs) and its line's width
WHEEL_RING_ALPHA = 110
WHEEL_PLATE_ALPHA = 240
WHEEL_WHITE = (250, 248, 242)
WHEEL_UNIT = 100.0          # the plate's outline is drawn this large (a twentieth of a unit is the finest step), and placed smaller
WHEEL_GOLD = (245, 190, 70)  # the power in use: its outline and its turning ring


def _plate_points(tip, power=WHEEL_POWER):
    """The plate's outline in twips: its points `tip` units from its middle, to the corners."""
    points = []
    for i in range(96):
        a = 2 * math.pi * i / 96
        c, s = math.cos(a), math.sin(a)
        x = math.copysign(abs(c) ** (2 / power), c) * tip
        y = math.copysign(abs(s) ** (2 / power), s) * tip
        points.append(((x - y) * math.sqrt(0.5) * 20, (x + y) * math.sqrt(0.5) * 20))
    return points


def _ring_points(radius, width):
    """A ring as one outline in twips: round outside, back round inside."""
    outer = [((radius + width / 2) * math.cos(2 * math.pi * i / 120) * 20, (radius + width / 2) * math.sin(2 * math.pi * i / 120) * 20)
             for i in range(121)]
    inner = [((radius - width / 2) * math.cos(2 * math.pi * i / 120) * 20, (radius - width / 2) * math.sin(2 * math.pi * i / 120) * 20)
             for i in range(120, -1, -1)]
    return outer + inner


def _scaled(k, x=0.0, y=0.0):
    return (round(k * 65536), round(k * 65536), 0, 0, round(x * 20), round(y * 20))


def has_wheel(data):
    """Whether a HUD movie has the alpha's power wheel: its ring lies in the wheel."""
    wheel = pb._sprite_placing(data, b'powerring')
    return wheel is not None and any(f['depth'] == 2 and 'char' in f and not f['move'] for f in pb._places(data, wheel) or [])


def patch_powers(data):
    """protohud.gfx with the power wheel and the quick select in the alpha's hand (see above);
    unchanged in what is not laid out as the game's."""
    ids = pb.image_ids(data)
    shapes = lambda name: set(pb._shapes_with(data, ids[name])) if name in ids else set()
    wheel = pb._sprite_placing(data, b'powerring')
    node = pb._sprite_placing(data, b'Node0')
    slot = pb._sprite_placing(data, b'slot0')
    if wheel is None or node is None or any(f['depth'] == 2 for f in pb._places(data, wheel) or []):
        return data
    discs, glows, wedges = shapes('protohud__I50.dds'), shapes('protohud__I52.dds'), shapes('protohud__I31.dds')
    first = [f for f in pb._places(data, node) if not f['move'] and 'char' in f]
    disc = next((f for f in first if f['char'] in discs), None)
    glow = next((f for f in first if f['char'] in glows), None)
    frames, labels = pb._sprite_frames(data, node)
    if not disc or not glow or not disc['depth'] < glow['depth'] or 'ACTIVATED' not in labels \
            or any(f['depth'] in (disc['depth'], glow['depth']) and f['move'] for f in pb._places(data, node)):
        return data
    lines = next((f['depth'] for f in first if glow['depth'] < f['depth'] and f.get('cx') and f['cx'][1]
                  and f['cx'][1][:3] == (255, 164, 72)), None)
    icon = next((f['depth'] for f in first if f.get('name') == b'icon'), None)
    chosen = next((f['depth'] for f in first if f.get('name') == b'mcSelectedIcon'), None)
    # one plate, WHEEL_UNIT to a point: every plate is it at its own size, in its own colour
    plate = max(pb._char_ids(data)) + 1
    ring = plate + 1
    tags = pm.tag(2, polygon_shape(plate, _plate_points(WHEEL_UNIT))) + pm.tag(2, polygon_shape(ring, _ring_points(*WHEEL_RING)))
    made = _define_first(data, tags)
    if made is data:
        return data
    data = made

    # A power's node has three states along its timeline: at rest (the figure alone), in use
    # (orange scan lines and outline) and pointed at (a dark red disc and a glow come in). The
    # plate is there from the first frame (two places added to it: the pale edge under the dark
    # plate); the disc's and the glow's own places, later, only change them: the pointed power's
    # edge is white. In use the edge is gold.
    def a_node(f):
        if f.get('char') in discs and not f['move']:                # pointed at: the edge white
            f['move'] = 1
            del f['char']
            f.pop('matrix', None)
            f['cx'] = _tint(WHEEL_WHITE)
            return True
        if f.get('char') in glows and not f['move']:                # ... the plate as it is
            f['move'] = 1
            del f['char']
            f.pop('matrix', None)
            f['cx'] = _tint(MARK_DARK, WHEEL_PLATE_ALPHA)
            return True
        if f['depth'] == lines and 'cx' in f:                        # the scan lines: at no step
            mul, add = f['cx']
            mul = mul or (256, 256, 256, 256)
            f['cx'] = ((mul[0], mul[1], mul[2], 0), add)
            return True
        if f['depth'] == icon and f.get('cx') and f['cx'][1]:       # the pointed power's figure: white for cream
            f['cx'] = (f['cx'][0], WHEEL_WHITE + (f['cx'][1][3],))
            return True
        if f['depth'] == chosen and f.get('cx') and f['cx'][1]:     # the power in use: its outline gold for orange
            f['cx'] = (f['cx'][0], WHEEL_GOLD + (f['cx'][1][3],))
            return True
        return False
    data = pb.edit_places(data, node, a_node)
    data = pb.add_frames(data, node, {
        0: [{'move': 0, 'depth': disc['depth'], 'char': plate, 'matrix': _scaled(WHEEL_EDGE / WHEEL_UNIT), 'cx': _tint(LINE, 235)},
            {'move': 0, 'depth': glow['depth'], 'char': plate, 'matrix': _scaled(WHEEL_BODY / WHEEL_UNIT), 'cx': _tint(MARK_DARK, WHEEL_PLATE_ALPHA)}],
        labels['ACTIVATED']: [{'move': 1, 'depth': disc['depth'], 'cx': _tint(WHEEL_GOLD)}]})
    # the pointed power's disc: a larger white plate under its own
    for owner in {f['char'] for f in pb._places(data, wheel) if (f.get('name') or b'').startswith(b'selectWedge') and 'char' in f}:
        def a_wedge(f):
            if f.get('char') in wedges and not f['move']:
                f['char'], f['matrix'] = plate, _scaled(WHEEL_CHOSEN / WHEEL_UNIT)
                return True
            return False
        data = pb.edit_places(data, owner, a_wedge)

    def white(f):
        if (f.get('name') or b'').startswith(b'selectWedge') and f.get('cx') and f['cx'][1]:
            f['cx'] = (f['cx'][0], WHEEL_WHITE + (f['cx'][1][3],))
            return True
        return False
    data = pb.edit_places(data, wheel, white)
    data = pb.add_place(data, wheel, {'move': 0, 'depth': 2, 'char': ring, 'matrix': _scaled(1.0),
                                      'cx': _tint(LINE, WHEEL_RING_ALPHA)})
    return patch_quick(data, slot, plate)


def patch_quick(data, slot, plate):
    """The quick select's four slots as the wheel's plates: the wedge that flashed white and
    faded through red is the pale edge (white as it flashes, bone after), the wedge's outline
    the dark plate over it; both come and go as the game's did."""
    if slot is None:
        return data
    ids = pb.image_ids(data)
    wedge = set(pb._shapes_with(data, ids['protohud__I25.dds'])) if 'protohud__I25.dds' in ids else set()
    outline = set(pb._shapes_with(data, ids['protohud__I27.dds'])) if 'protohud__I27.dds' in ids else set()
    first = [f for f in pb._places(data, slot) if not f['move'] and 'char' in f]
    under = next((f for f in first if f['char'] in wedge), None)
    icon = next((f for f in first if f.get('name') == b'iconWrapper' and 'matrix' in f), None)
    over = None
    for f in first:
        inside = [g for g in pb._places(data, f['char']) or [] if 'char' in g and g['char'] in outline]
        if inside:
            over = f
    if not under or not over or not icon or not under['depth'] < over['depth'] < icon['depth']:
        return data
    x, y = icon['matrix'][4] / 20, icon['matrix'][5] / 20          # the plate about the power's figure

    def a_slot(f):
        if f['depth'] == under['depth']:
            if not f['move']:
                f['char'], f['matrix'] = plate, _scaled(WHEEL_EDGE / WHEEL_UNIT, x, y)
            if 'cx' in f:
                mul, add = f['cx']
                seen = (mul or (256, 256, 256, 256))[3]
                red = 1.0 - (add[1] / 255 if add else 1.0)          # the game's flash: white, then through red
                f['cx'] = ((0, 0, 0, seen), tuple(round(w + (c - w) * red) for w, c in zip(WHEEL_WHITE, LINE)) + (0,))
            return 'cx' in f or not f['move']
        if f['depth'] == over['depth'] and 'cx' in f:
            seen = (f['cx'][0] or (256, 256, 256, 256))[3]
            f['cx'] = ((0, 0, 0, min(seen, WHEEL_PLATE_ALPHA)), MARK_DARK + (0,))
            return True
        return False
    data = pb.edit_places(data, slot, a_slot)

    def a_plate(f):
        if f.get('char') in outline and not f['move']:
            f['char'], f['matrix'] = plate, _scaled(WHEEL_BODY / WHEEL_UNIT, x, y)
            return True
        return False
    return pb.edit_places(data, over['char'], a_plate)


def _define_first(data, tags):
    """The movie with `tags` (whole tags) put before its first sprite's definition."""
    start = pm.movie_start(data)
    for code, head, body, tag_end in pm.tags(data, start, len(data)):
        if code == 39:
            return pm.with_length(bytes(data[:head]) + tags + bytes(data[head:]))
    return data


# ---- the objective's popup
#
# The footage shows its objectives and messages ("Find the Breeders", "You are leaving the game
# area", "Game Over") in a dark see-through box along the bottom of the screen, from beside the
# minimap to near the right edge and down to the screen's bottom, the text small and white at
# the box's top left (measured on three frames set straight: the box 280 to 1105 across and from
# 602 down, the text from 292, 636). The game's popup is a title and a text set from the right
# over red scan lines that slide in; its title leaves after five and a half seconds and the text stays
# alone until the end.
#
# b92 made the footage's box as it is: a bare dark rectangle down to the screen's edge, most of
# it empty, the text left hanging on its second line once the title had gone, and gone itself
# before its text was ("a little strange", it was said). Since b93 it is a plate in the hand of
# the HUD's other plates (the health bar's, the main menu's): dark between two pale lines, as
# wide as the footage's box and where the footage's text is, only as tall as its two texts; the
# title (white) and the text (bone) are set from the left in it, the title stays as long as the
# text does, and the plate comes with the title and goes with the text. The game's scan lines
# and flash are never seen.
POPUP_BOX = (280.0, 628.0, 1105.0, 712.0)   # the plate on the screen: left, top, right, bottom
POPUP_DARK = 196                            # how dark it is, of 256
POPUP_EDGE = (1.4, 240)                     # the pale lines along its top and bottom: their width and alpha
POPUP_PAD = (14.0, 6.0)                     # the title's left and top from the plate's
POPUP_LINE = 26.0                           # the text's top under the title's
POPUP_WIDE = 790.0                          # the fields' width
POPUP_FADE = 8                              # frames the plate takes to come
POPUP_TEXTS = {b'mcTitle': WHEEL_WHITE, b'mcMessage': LINE}
POPUP_DEPTHS = (2, 3, 4)                    # the plate and its two lines, under the texts


def has_popup(data):
    """Whether a HUD movie has the alpha's popup: its plate lies in the popup's sprite."""
    popup = pb._sprite_placing(data, b'popupHUD')
    if popup is None:
        return False
    return any(f['depth'] == POPUP_DEPTHS[0] and 'char' in f and not f['move'] and shape_tag(data, f['char'])
               and shape_polygon(data[shape_tag(data, f['char'])[1]:shape_tag(data, f['char'])[2]]) for f in pb._places(data, popup) or [])


def _timeline(data, sprite):
    """[[the places of each frame]] of a sprite."""
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 39 and struct.unpack_from('<H', data, body)[0] == sprite:
            frames = [[]]
            for c2, _, b2, e2 in pm.tags(data, body + 4, end):
                if c2 in (26, 70):
                    frames[-1].append(pb._parse_place(data, b2, c2, e2))
                elif c2 == 1:
                    frames.append([])
            return frames[:-1]
    return []


def _fading(f):
    """Whether a place is a step of a fade: seen through, with no colour added."""
    cx = f.get('cx')
    return bool(f['move'] and cx and cx[0] and not cx[1] and cx[0][3] < 256)


def patch_popup(data):
    """protohud.gfx with the objective's popup as a plate of the alpha's HUD (see above);
    unchanged when the popup is not laid out as the game's."""
    popup = pb._sprite_placing(data, b'popupHUD')
    if popup is None:
        return data
    at = {}

    def look(f):
        if f.get('name') == b'popupHUD' and 'matrix' in f and not f['move']:
            at['x'], at['y'] = f['matrix'][4] / 20, f['matrix'][5] / 20
        return False
    pb.edit_root_places(data, look)
    places = pb._places(data, popup)
    texts = {f.get('name'): f for f in places if f.get('name') in POPUP_TEXTS and 'char' in f and 'matrix' in f and not f['move']}
    art = sorted({f['depth'] for f in places if 'name' not in f and 'char' in f and not f['move']})
    count, labels = pb._sprite_frames(data, popup)
    if not at or len(texts) != 2 or not art or 'OUTRO' not in labels \
            or any(f['depth'] in POPUP_DEPTHS for f in places) or min(f['depth'] for f in texts.values()) <= max(POPUP_DEPTHS):
        return data
    title, message = texts[b'mcTitle']['depth'], texts[b'mcMessage']['depth']
    # The text's way out: the frames from OUTRO on where it fades, and how much of it is left.
    leaving = {}
    for frame, tags in enumerate(_timeline(data, popup)):
        for f in tags:
            if f['depth'] == message and frame >= labels['OUTRO'] and _fading(f):
                leaving[frame] = f['cx'][0][3]
    if not leaving:
        return data
    fields = {}
    for name, place in texts.items():
        inner = [f for f in pb._places(data, place['char']) or [] if 'char' in f and not f['move'] and pb.text_field(data, f['char'])]
        if len(inner) != 1 or 'matrix' not in inner[0]:
            return data
        fields[name] = inner[0]

    def retimed(f):
        if f['depth'] in art and 'name' not in f:   # the game's scan lines and flash: moved and faded as before, never seen
            f['cx'] = ((256, 256, 256, 0), None)
            return True
        if f['depth'] == title and _fading(f):      # the title's own early way out: it stays
            f['cx'] = ((256, 256, 256, 256), None)
            return True
        return False
    data = pb.edit_places(data, popup, retimed)
    x0, y0, x1, y1 = (POPUP_BOX[0] - at['x'], POPUP_BOX[1] - at['y'], POPUP_BOX[2] - at['x'], POPUP_BOX[3] - at['y'])
    for name, field in fields.items():
        data = pb.edit_text_field(data, field['char'], width=POPUP_WIDE, align=0, colour=POPUP_TEXTS[name])
        left, _, top, _, _ = pb.text_field(data, field['char'])
        sprite_x, sprite_y = texts[name]['matrix'][4] / 20, texts[name]['matrix'][5] / 20
        want = (x0 + POPUP_PAD[0], y0 + POPUP_PAD[1] + (POPUP_LINE if name == b'mcMessage' else 0.0))

        def set_left(f, char=field['char'], x=want[0] - left - sprite_x, y=want[1] - top - sprite_y):
            if f.get('char') != char or 'matrix' not in f:
                return False
            sx, sy, r0, r1, _, _ = f['matrix']
            f['matrix'] = (sx, sy, r0, r1, round(x * 20), round(y * 20))
            return True
        data = pb.edit_places(data, texts[name]['char'], set_left)
    # The plate and its two lines: three shapes of the movie's own, defined before the popup.
    half = POPUP_EDGE[0] / 2
    box = max(pb._char_ids(data)) + 1
    parts = ((POPUP_DEPTHS[0], box, (y0, y1), PLATE_DARK[0], POPUP_DARK),
             (POPUP_DEPTHS[1], box + 1, (y0 - half, y0 + half), LINE, POPUP_EDGE[1]),
             (POPUP_DEPTHS[2], box + 2, (y1 - half, y1 + half), LINE, POPUP_EDGE[1]))
    shapes = b''.join(pm.tag(2, polygon_shape(char, [(x0 * 20, top * 20), (x1 * 20, top * 20), (x1 * 20, low * 20), (x0 * 20, low * 20)]))
                      for _, char, (top, low), _, _ in parts)
    made = pb._define_at(data, popup, shapes)
    if made is data:
        return data
    data = made

    def shown(part):
        return [{'move': 1, 'depth': depth, 'cx': _tint(colour, round(alpha * part))} for depth, _, _, colour, alpha in parts]
    frames = {0: [{'move': 0, 'depth': depth, 'char': char, 'matrix': (65536, 65536, 0, 0, 0, 0), 'cx': _tint(colour, 0)}
                  for depth, char, _, colour, _ in parts]}
    first = labels.get('INTRO', 1)
    frames[first] = shown(0)                        # (a popup shown again starts from nothing)
    for i in range(1, POPUP_FADE + 1):
        frames[first + i] = shown(i / POPUP_FADE)
    for frame, left in leaving.items():             # out with the text, and the title with them
        frames[frame] = shown(left / 256) + [{'move': 1, 'depth': title, 'cx': ((256, 256, 256, left), None)}]
    return pb.add_frames(data, popup, frames)


# ---- the rest of the HUD
#
# What the footage does not show at all (it has a minimap, an objective's box and nothing else)
# stays the game's, in the alpha's colours: the target lock and the aiming marks, the evolution
# points, the timer, the events' meters, the hints, the mission's callout, the upgrade popups,
# the controls' reminders. The game gives these their colour where it places them (a white
# picture or a text, made red, orange or cream by its place's colour transform, or a text
# field's own colour): every such colour is set anew, red to the HUD's bone (the darker the
# dimmer), cream to white, orange to gold; green, blue, grey and white stay. What the mod has
# already made (the minimap, the health bar, whose hurt flash stays red, the power wheel, the
# objective's popup), the two discs that are gone and the poison's veil are left alone, as is every part one of those shares with the rest.
REST_KEPT = (b'minimapHUD', b'healthHUD', b'powersHUD', b'popupHUD', b'awarenessHUD', b'perceptionHUD', b'poisonHUD')
REST_GOLD = (245, 190, 70)


def alpha_colour(colour):
    """A colour of the game's HUD in the alpha's: red is bone (the darker the dimmer), cream
    white, what lies between them (a text that fades from cream to red) between those, orange
    and yellow gold; anything else is itself."""
    r, g, b = colour[:3]
    if r < 24 or not r >= g >= b or r - b < 0.15 * r:            # not warm: green, blue, grey, white, the near black
        return (r, g, b)                                         # (and the alpha's own bone: made once, it stays)
    bone = [c * (r / 255) ** 1.5 for c in LINE]
    if g < 0.3 * r:                                              # red
        return tuple(round(c) for c in bone)
    if b < 0.4 * g:                                              # orange, yellow
        return tuple(round(c * min(1.0, r / REST_GOLD[0])) for c in REST_GOLD)   # (gold itself stays)
    white = [c * r / 255 for c in WHEEL_WHITE]
    t = min(1.0, max(0.0, (0.8 - g / r) / 0.5))                  # cream (0) to red (1)
    return tuple(round(w + (c - w) * t) for w, c in zip(white, bone))


def _reach(data, char, sprites, seen):
    """Every character a character shows, itself too."""
    if char in seen:
        return seen
    seen.add(char)
    for f in sprites.get(char, ()):
        if 'char' in f:
            _reach(data, f['char'], sprites, seen)
    return seen


def patch_rest(data):
    """protohud.gfx with the rest of the HUD in the alpha's colours (see above); how many
    places and texts were changed is the movie's own business: unchanged where nothing is red."""
    sprites = {}
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 39:
            sprite = struct.unpack_from('<H', data, body)[0]
            sprites[sprite] = pb._places(data, sprite) or []
    parts = {}

    def look(f):
        if 'char' in f and not f['move'] and 'name' in f:
            parts[f['name']] = f['char']
        return False
    pb.edit_root_places(data, look)
    kept, mine = set(), set()
    for name, char in parts.items():
        _reach(data, char, sprites, kept if name in REST_KEPT else mine)
    mine -= kept
    if not mine or not kept:
        return data

    return recolour(data, mine)


def _text_colour(data, char, colour):
    """The movie with an edit text in another colour (the field's and its first text's)."""
    start = pm.movie_start(data)
    out = bytearray(data[:start])
    for code, head, body, end in pm.tags(data, start, len(data)):
        if code == 37 and struct.unpack_from('<H', data, body)[0] == char:
            made = pb._edit_colour(data, body, end, (colour[0] << 16) | (colour[1] << 8) | colour[2])
            if made is not None:
                out += pm.tag(37, made)
                continue
        out += data[head:end]
    return pm.with_length(bytes(out))


def _dark_panel(original):
    """The red smear behind the game's popups (the controls' reminders, an upgrade's popup) as a
    dark plate: the smear's light a faint pale streak on the plate's dark."""
    def f(image):
        from PIL import Image, ImageChops
        r, g, b, a = image.convert('RGBA').split()
        most = ImageChops.lighter(r, ImageChops.lighter(g, b))
        out = Image.merge('RGB', [most.point(lambda v, d=d, c=c: d + (c - d) * v * 3 // (10 * 255)) for d, c in zip(MARK_DARK, LINE)]).convert('RGBA')
        out.putalpha(a)
        return out
    return f


def _meter_icon(original):
    """An event meter's icon (cream in a red glow) in the alpha's colours: the glow a dark
    line round it, the icon white."""
    def f(image):
        from PIL import Image, ImageChops
        r, g, b, a = image.convert('RGBA').split()
        red = ImageChops.subtract(r, g).point(lambda v: 255 if v > 110 else 0)
        most = ImageChops.lighter(r, ImageChops.lighter(g, b))
        pale = Image.merge('RGB', [most.point(lambda v, c=c: v * c // 255) for c in WHEEL_WHITE])
        out = Image.composite(Image.new('RGB', image.size, MARK_DARK), pale, red).convert('RGBA')
        out.putalpha(a)
        return out
    return f


# ---- the main menu's layout
#
# The game's main menu is a list down the left edge in a bracket of fine red lines, the logo shown
# once as the menu comes in and gone at rest. The alpha's is in the HUD's hand, as its health
# bar: the logo stays, in the middle of the upper half, and under it the list lies on a dark
# plate between two pale lines, in the middle of the screen (the buttons are the game's own,
# shared with its other menus, so their texts stay set from the left; the bracket and the
# column behind the game's list are not shown). The plate and the lines are drawn in the movie
# itself. Positions in the screen's 1280 x 720.
MAIN_LOGO = (640.0, 204.0, 0.80)        # the logo's middle and scale
MAIN_LIST = (506.0, 330.0, 31.0)        # the list: its texts' left edge, the first row's top, a row
MAIN_ROWS = (('mcBtnNew',), ('mcBtnContinue',), ('mcBtnOptions',), ('mcBtnExtra',), ('mcBtnQuit', 'mcBtnSwitchProfile'), ('mcBtnDev',))
MAIN_SHOWN = 5                          # the rows the plate is made for (the last is the developers')
MAIN_PLATE = (468.0, 812.0)             # the plate's left and right edge
MAIN_PLATE_ALPHA = 150
MAIN_LINE = 1.6
MAIN_LOGO_DEPTH, MAIN_GLOW_DEPTH, MAIN_COLUMN_DEPTHS = 17, 19, (21, 25)   # as scripts/proto_beta.py has them
MAIN_FREE = (26, 36, 37)                # depths of the main timeline nothing is at: the plate (under the buttons), the two lines


def main_plate():
    """(left, top, right, bottom) of the list's plate."""
    left, top, step = MAIN_LIST
    return (MAIN_PLATE[0], top - 4.0, MAIN_PLATE[1], top + (MAIN_SHOWN - 1) * step + 36.0)


def patch_main_menu(data):
    """protomainmenu.gfx in the alpha's layout (see above); raises ValueError when the movie is
    not laid out as the game's."""
    rest, names, used = {}, {}, set()
    start = pm.movie_start(data)
    for code, _, body, end in pm.tags(data, start, len(data)):
        if code in (26, 70):
            f = pb._parse_place(data, body, code, end)
            used.add(f['depth'])
            if 'name' in f:
                names[f['name'].decode('latin-1')] = f['depth']
            if 'matrix' in f:
                rest[f['depth']] = pb._from_swf(f['matrix'])
    if MAIN_LOGO_DEPTH not in rest or 'mcBtnNew' not in names or 'mcMenu' not in names or used & set(MAIN_FREE):
        raise ValueError('a main menu laid out otherwise')
    left, top, step = MAIN_LIST
    targets = {}
    for row, buttons in enumerate(MAIN_ROWS):
        for name in buttons:
            targets[name] = pb._text_at(left, top + row * step, 1.0, 0)
    logo = pb._turned(MAIN_LOGO[2], 0, MAIN_LOGO[:2])
    targets[MAIN_LOGO_DEPTH] = logo
    if MAIN_GLOW_DEPTH in rest:             # the logo's glow follows it
        targets[MAIN_GLOW_DEPTH] = pb._compose(pb._compose(logo, pb._inverse(rest[MAIN_LOGO_DEPTH])), rest[MAIN_GLOW_DEPTH])
    gone = tuple(d for d in (*MAIN_COLUMN_DEPTHS, names['mcMenu']) if d in rest)
    data = pb.relayout_root(data, targets, opaque_last=(MAIN_LOGO_DEPTH,), clear=gone)
    # the plate and its two lines: one white square a unit across, placed three times
    square = max(pb._char_ids(data)) + 1
    x0, y0, x1, y1 = main_plate()
    places = b''
    for depth, y, tall, tint in ((MAIN_FREE[0], y0, y1 - y0, _tint(PLATE_DARK[0], MAIN_PLATE_ALPHA)),
                                 (MAIN_FREE[1], y0 - MAIN_LINE / 2, MAIN_LINE, _tint(LINE, 235)),
                                 (MAIN_FREE[2], y1 - MAIN_LINE / 2, MAIN_LINE, _tint(LINE, 235))):
        places += pm.tag(26, pb._build_place({'move': 0, 'depth': depth, 'char': square, 'cx': tint,
                                              'matrix': (round((x1 - x0) * 65536), round(tall * 65536), 0, 0, round(x0 * 20), round(y * 20))}))
    shape = pm.tag(2, polygon_shape(square, [(0, 0), (20, 0), (20, 20), (0, 20)]))
    start = pm.movie_start(data)
    for code, head, body, end in pm.tags(data, start, len(data)):
        if code == 1:                       # before the main timeline's first frame is shown
            return pm.with_length(bytes(data[:head]) + shape + places + bytes(data[head:]))
    raise ValueError('a main menu without a frame')


def has_main_menu(data):
    """Whether a main menu movie has the alpha's layout: the plate lies on its main timeline."""
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code in (26, 70) and pb._parse_place(data, body, code, end)['depth'] == MAIN_FREE[0]:
            return True
    return False


# ---- the loading screen
#
# The game's loading screen is its logo at the bottom right, a red turning sign with "loading"
# under it at the bottom in the middle, and a hint's text across the middle, on a dark scratched
# ground. The alpha's is laid out as its main menu and in the hand of its HUD: the logo at the
# top in the middle (the main menu's place and size), the hint on a dark plate between two pale
# lines, the turning sign and its word on a small plate of the same kind under it; the cream and
# the red are the HUD's white and bone (the menus' grade does not reach every loading screen).
LOADING = 'protoloading.gfx'
LOAD_LOGO = (640.0, 150.0, 0.80)                    # the logo's middle and its size
LOAD_HINT = (120.0, 268.0, 1160.0, 432.0)           # the hint's plate: left, top, right, bottom
LOAD_SIGN = (500.0, 574.0, 780.0, 680.0)            # the turning sign's
LOAD_PLATE_ALPHA = 150
LOAD_PARTS = (b'mcFrame', b'mcLogo', b'mcLoadIcon', b'mcHint')
LOAD_DEPTHS = (1, 2, 3)                             # a plate and its two lines, under everything else of their part


def _root_places(data):
    """([fields of the main timeline's places], the depths in use)."""
    places = []
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code in (26, 70):
            places.append(pb._parse_place(data, body, code, end))
    return places, {f['depth'] for f in places}


def has_loading(data):
    """Whether a loading screen has the alpha's layout: the hint lies on its plate."""
    hint = next((f['char'] for f in _root_places(data)[0] if f.get('name') == b'mcHint' and 'char' in f), None)
    inside = (pb._places(data, hint) or []) if hint is not None else []
    return len(inside) > len(LOAD_DEPTHS) and all(any(f['depth'] == d and shape_tag(data, f.get('char', -1)) for f in inside) for d in LOAD_DEPTHS)


def _plated(data, sprite, square, rect, alpha):
    """The movie with a dark plate between two pale lines under everything else of a sprite of
    one frame: what the sprite holds is moved up over LOAD_DEPTHS, and the white square
    `square` is placed three times under it. `rect`: left, top, right, bottom, from the
    sprite's own origin. Raises ValueError when the sprite is not a still one."""
    inside = pb._places(data, sprite)
    if not inside or any(f['move'] for f in inside) or pb._sprite_frames(data, sprite)[0] > 1:
        raise ValueError('a part that is not still')
    lift = max(0, max(LOAD_DEPTHS) + 1 - min(f['depth'] for f in inside))
    if lift:
        def up(f):
            f['depth'] += lift
            if 'clip' in f:
                f['clip'] += lift
            return True
        data = pb.edit_places(data, sprite, up)
    x0, y0, x1, y1 = rect
    for depth, y, tall, tint in ((LOAD_DEPTHS[0], y0, y1 - y0, _tint(PLATE_DARK[0], alpha)),
                                 (LOAD_DEPTHS[1], y0 - MAIN_LINE / 2, MAIN_LINE, _tint(LINE, 235)),
                                 (LOAD_DEPTHS[2], y1 - MAIN_LINE / 2, MAIN_LINE, _tint(LINE, 235))):
        data = pb.add_place(data, sprite, {'move': 0, 'depth': depth, 'char': square, 'cx': tint,
                                           'matrix': (round((x1 - x0) * 65536), round(tall * 65536), 0, 0, round(x0 * 20), round(y * 20))})
    return data


def recolour(data, sprites=None):
    """The movie with the colours its places give (a colour transform's added colour) and its
    texts' own colours in the alpha's (alpha_colour); `sprites`: only those sprites' places and
    the texts among them, None: every sprite's, the main timeline's and every text's."""
    def new_colour(f):
        cx = f.get('cx')
        if not cx or not cx[1]:
            return False
        new = alpha_colour(cx[1])
        if new == tuple(cx[1][:3]):
            return False
        f['cx'] = (cx[0], new + (cx[1][3],))
        return True
    found = []
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 39:
            found.append(struct.unpack_from('<H', data, body)[0])
    for sprite in found:
        if sprites is None or sprite in sprites:
            places = pb._places(data, sprite) or []
            if any(f.get('cx') and f['cx'][1] and alpha_colour(f['cx'][1]) != tuple(f['cx'][1][:3]) for f in places):
                data = pb.edit_places(data, sprite, new_colour)
    if sprites is None:
        data = pb.edit_root_places(data, new_colour)
    for code, _, body, end in list(pm.tags(data, pm.movie_start(data), len(data))):
        if code == 37 and (sprites is None or struct.unpack_from('<H', data, body)[0] in sprites):
            at = pb._colour_at(data, body)
            if at is None:
                continue
            new = alpha_colour(tuple(data[at:at + 3]))
            if new != tuple(data[at:at + 3]):
                data = _text_colour(data, struct.unpack_from('<H', data, body)[0], new)
    return data


def patch_loading(data):
    """protoloading.gfx in the alpha's layout (see above); raises ValueError when the movie is
    not laid out as the game's, or has the layout already."""
    places, used = _root_places(data)
    named = {f['name']: f for f in places if 'name' in f and 'char' in f and 'matrix' in f and not f['move']}
    if any(name not in named for name in LOAD_PARTS) or any(f['move'] for f in places) or has_loading(data):
        raise ValueError('a loading screen laid out otherwise')
    hint, sign = named[b'mcHint'], named[b'mcLoadIcon']
    seen = (sign.get('cx') or (None, None))[0]
    seen = seen[3] if seen else 256

    def lay_out(f):
        if f.get('name') == b'mcLogo' and 'matrix' in f:
            x, y, size = LOAD_LOGO
            f['matrix'] = (round(size * 65536), round(size * 65536), 0, 0, round(x * 20), round(y * 20))
            return True
        if f.get('name') == b'mcLoadIcon' and seen < 256:      # the sign's own see-through goes to its parts (below)
            f['cx'] = ((256, 256, 256, 256), (f.get('cx') or (None, None))[1])
            return True
        return False
    data = pb.edit_root_places(data, lay_out)
    data = recolour(data)
    if seen < 256:                                              # the turning sign and its word as faint as they were, the plate whole
        def faint(f):
            mul = (f.get('cx') or (None, None))[0] or (256, 256, 256, 256)
            f['cx'] = ((mul[0], mul[1], mul[2], mul[3] * seen // 256), (f.get('cx') or (None, None))[1])
            return True
        data = pb.edit_places(data, sign['char'], faint)
    # The plates lie in the hint's and in the sign's own sprites: they come and go with them
    # (the game hides the hint between two hints, and the sign when the loading is done).
    square = max(pb._char_ids(data)) + 1
    made = _define_first(data, pm.tag(2, polygon_shape(square, [(0, 0), (20, 0), (20, 20), (0, 20)])))
    if made is data:
        raise ValueError('a loading screen without a part')
    data = made
    for place, rect in ((hint, LOAD_HINT), (sign, LOAD_SIGN)):
        x, y = place['matrix'][4] / 20, place['matrix'][5] / 20
        data = _plated(data, place['char'], square, (rect[0] - x, rect[1] - y, rect[2] - x, rect[3] - y), LOAD_PLATE_ALPHA)
    return data


def _bone_sign(original):
    """A sign of the game's in the HUD's bone: its own shape and shading, its red gone."""
    def f(image):
        from PIL import Image, ImageChops
        r, g, b, a = image.convert('RGBA').split()
        light = ImageChops.lighter(r, ImageChops.lighter(g, b))
        out = Image.merge('RGB', [light.point(lambda v, c=c: round(c * (v / 255) ** 0.8)) for c in LINE])
        out.putalpha(a)
        return out
    return f


LOADING_SIGNS = {name: _bone_sign for name in ('protoloading__I12.dds', 'protoloading__I15.dds')}


# ---- the pause menu's list
#
# The game's pause list is a column on the left: a GENTEK plate, five buttons and four more, each
# a dark box with its name in dark gold, the chosen one lit by a soft blob that swells and
# fades; two pairs of faint dashes close the two groups. The alpha's is in the hand of its main
# menu and its HUD: the boxes are gone and the names stand bare on the dark column, bone (white
# when chosen, dim when not to be had); each group lies between two pale lines; the chosen
# button lies on a pale see-through plate between two fine lines, still, where the blob was.
PAUSE = 'protoingamepause.gfx'
PAUSE_BOXES = ('protoingamepause__I47.dds', 'protoingamepause__I4A.dds')
PAUSE_GLOW = 'protoingamepause__I3A.dds'
PAUSE_DASH = 'protoingamepause__I50.dds'
PAUSE_COLUMN = (-43.0, 107.0)               # the column's left and right, from the list's own origin
PAUSE_GROUPS = (-182.0, 13.0, 25.0, 180.0)  # the lines: over and under the first group, over and under the second
PAUSE_ROW = (75.0, 16.0)                    # the chosen button's plate: half its width and its height (the button clips it to 36)
PAUSE_ROW_ALPHA = 44
PAUSE_LINES_DEPTH = 24                      # the lines' place in the list: over the boxes, under the buttons
PAUSE_NAMES = {'unhighlight': LINE, 'highlight': WHEEL_WHITE, 'highlighted': WHEEL_WHITE, 'disabled': (110, 107, 98)}


def has_pause(data):
    """Whether a pause menu has the alpha's list: its lines lie in the list."""
    overlay = pb.exports(data).get('PauseOverlay')
    return overlay is not None and any(f['depth'] == PAUSE_LINES_DEPTH for f in pb._places(data, overlay) or [])


def patch_pause(data):
    """protoingamepause.gfx with the alpha's list (see above); unchanged when the movie is not
    laid out as the game's."""
    ids = pb.image_ids(data)
    named = pb.exports(data)
    overlay, button = named.get('PauseOverlay'), named.get('PauseButton')
    pulse = pb._sprite_placing(data, b'mcButtonGlow')
    glows = pb._shapes_with(data, ids[PAUSE_GLOW]) if PAUSE_GLOW in ids else []
    if overlay is None or button is None or pulse is None or len(glows) != 1:
        return data
    holders = pb._owners(data, glows[0])
    listed = pb._places(data, overlay) or []
    grown = [f for f in pb._places(data, pulse) or [] if f.get('char') in holders and not f['move']]
    if len(holders) != 1 or len(grown) != 1 or any(f['depth'] == PAUSE_LINES_DEPTH for f in listed) \
            or not any(f.get('name') == b'mcBtn0' for f in listed):
        return data
    holder = holders[0]
    # the boxes, and the faint blob under the buttons that are not chosen
    for name in PAUSE_BOXES:
        for shape in (pb._shapes_with(data, ids[name]) if name in ids else ()):
            data = pb.hide_char(data, shape)

    def unseen(chars):
        def f(place):
            if place.get('char') not in chars:
                return False
            mul = (place.get('cx') or (None, None))[0] or (256, 256, 256, 256)
            place['cx'] = ((mul[0], mul[1], mul[2], 0), (place.get('cx') or (None, None))[1])
            return True
        return f
    for owner in pb._owners(data, holder):
        if owner != pulse:
            data = pb.edit_places(data, owner, unseen({holder}))
    # the game's dashes under the groups
    dashes = {owner for shape in (pb._shapes_with(data, ids[PAUSE_DASH]) if PAUSE_DASH in ids else ()) for owner in pb._owners(data, shape)}
    if dashes:
        data = pb.edit_places(data, overlay, unseen(dashes))
    # a white square, the chosen button's plate and the groups' lines: the movie's own, before the blob's sprite
    square = max(pb._char_ids(data)) + 1
    plate, lines = square + 1, square + 2
    show, end = pm.tag(1, b''), pm.tag(0, b'')

    def laid(depth, x0, y0, x1, y1, tint):
        return pm.tag(26, pb._build_place({'move': 0, 'depth': depth, 'char': square, 'cx': tint,
                                           'matrix': (round((x1 - x0) * 65536), round((y1 - y0) * 65536), 0, 0, round(x0 * 20), round(y0 * 20))}))
    half, tall = PAUSE_ROW
    thin = BAR_LINE / 2
    row = laid(1, -half, -tall, half, tall, _tint(WHEEL_WHITE, PAUSE_ROW_ALPHA)) \
        + laid(2, -half, -tall - thin, half, -tall + thin, _tint(LINE, 235)) + laid(3, -half, tall - thin, half, tall + thin, _tint(LINE, 235))
    left, right = PAUSE_COLUMN
    wide = MAIN_LINE / 2
    group = b''.join(laid(i + 1, left, y - wide, right, y + wide, _tint(LINE, 235)) for i, y in enumerate(PAUSE_GROUPS))
    tags = pm.tag(2, polygon_shape(square, [(0, 0), (20, 0), (20, 20), (0, 20)])) \
        + pm.tag(39, struct.pack('<HH', plate, 1) + row + show + end) + pm.tag(39, struct.pack('<HH', lines, 1) + group + show + end)
    made = pb._define_at(data, pulse, tags)
    if made is data:
        return data
    data = made
    depth = grown[0]['depth']

    def still(f):                                   # the blob's swelling and fading: the plate, whole and still
        if f['depth'] != depth:
            return False
        if 'char' in f and not f['move']:
            f['char'] = plate
        if 'matrix' in f:
            f['matrix'] = (65536, 65536, 0, 0, 0, 0)
        if 'cx' in f:
            f['cx'] = ((256, 256, 256, 256), None)
        return True
    data = pb.edit_places(data, pulse, still)
    data = pb.add_place(data, overlay, {'move': 0, 'depth': PAUSE_LINES_DEPTH, 'char': lines, 'matrix': (65536, 65536, 0, 0, 0, 0)})
    # the names: the button's texts by its state, and what its places add to them
    colours, state = {}, None
    for code, _, body, tag_end in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 39 and struct.unpack_from('<H', data, body)[0] == button:
            for c2, _, b2, e2 in pm.tags(data, body + 4, tag_end):
                if c2 == 43:
                    state = data[b2:data.index(b'\0', b2)].decode('latin-1').lower()
                elif c2 in (26, 70) and state in PAUSE_NAMES:
                    f = pb._parse_place(data, b2, c2, e2)
                    if f.get('name') == b'txtLabel' and 'char' in f:
                        colours[f['char']] = PAUSE_NAMES[state]
    data = recolour(data, {button})
    for char, colour in colours.items():
        data = _text_colour(data, char, colour)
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
    """The skin with its four thorns and its soft pale edge, and the thin dark ring of the
    plate in it, about the picture's middle; k: the picture's pixels to one of the HUD's units on
    the screen. `window`: what the plate holds inside its ring (None: nothing, the map is seen
    through it; a colour and alpha: a plate of its own)."""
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
    # the edge: a line of even width that thins toward each thorn's tip, kept inside the skin
    tips = _turned([(x * scale, y * scale) for x, y in TIPS.values()], turn)
    line = Image.new('L', (W, H), 0)
    draw = ImageDraw.Draw(line)
    full = 2 * LINE_WIDTH * math.sqrt(scale) * k        # (the half of it outside the skin is cut off)
    for i, (x, y) in enumerate(edge):
        nx, ny = edge[(i + 1) % len(edge)]
        near = min(math.hypot(x - tx, y - ty) for tx, ty in tips) / (12.0 * scale)
        width = full * min(1.0, 0.35 + 0.65 * near)
        r = width / 2
        draw.line((W / 2 + x * k, H / 2 + y * k, W / 2 + nx * k, H / 2 + ny * k), fill=255, width=max(1, round(width)))
        draw.ellipse((W / 2 + x * k - r, H / 2 + y * k - r, W / 2 + x * k + r, H / 2 + y * k + r), fill=255)
    line = ImageChops.multiply(line.filter(ImageFilter.GaussianBlur(up * 0.9)), star)
    out = Image.new('RGBA', (W, H), VEIL[0] + (0,))
    veil = Image.new('RGBA', (W, H), VEIL[0] + (0,))
    veil.putalpha(ImageChops.subtract(star, plate).point(lambda v: v * VEIL[1] // 255))
    out.alpha_composite(veil)
    pale = Image.new('RGBA', (W, H), LINE + (0,))
    pale.putalpha(ImageChops.subtract(line, plate).point(lambda v: v * LINE_ALPHA // 255))
    out.alpha_composite(pale)                           # the skin's lighter edge
    ring = Image.new('RGBA', (W, H), RING[0] + (0,))
    ring.putalpha(ImageChops.subtract(plate, hole).point(lambda v: v * RING[1] // 255))
    out.alpha_composite(ring)                           # the plate's thin dark ring
    if window:
        dark = Image.new('RGBA', (W, H), window[0] + (0,))
        dark.putalpha(hole.point(lambda v: v * window[1] // 255))
        out.alpha_composite(dark)
    else:                                               # the map is seen through the plate
        out.putalpha(ImageChops.multiply(out.getchannel('A'), hole.point(lambda v: 255 - v)))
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
        tall = 2 * PLATE_HALF * EMBLEM_SCALE * k * 0.66  # the head well inside the plate's ring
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
def _bone_figure(original):
    """A power's figure for the wheel's dark plate: the game's black figure in the HUD's bone,
    its pale glow gone."""
    def f(image):
        from PIL import Image, ImageChops
        r, g, b, a = image.convert('RGBA').split()
        light = ImageChops.lighter(r, ImageChops.lighter(g, b))
        figure = ImageChops.multiply(a, light.point(lambda v: 255 if v < 60 else max(0, 255 - (v - 60) * 4)))
        out = Image.new('RGBA', image.size, LINE + (0,))
        out.putalpha(figure)
        return out
    return f


def _gold_ring(original):
    """The turning ring round the power in use: the game's red one in gold."""
    def f(image):
        from PIL import Image, ImageChops
        r, g, b, a = image.convert('RGBA').split()
        light = ImageChops.lighter(r, ImageChops.lighter(g, b))
        out = Image.merge('RGB', [light.point(lambda v, c=c: v * c // 255) for c in WHEEL_GOLD]).convert('RGBA')
        out.putalpha(a)
        return out
    return f


ALPHA_FILTERS = {'protohud__I1C7.dds': _map, EMBLEM: _emblem, 'protohud__I54.dds': _gold_ring}
# The events' meters' icons: white in a dark line.
ALPHA_FILTERS.update({f'protohud__{name}.dds': _meter_icon for name in (
    'I145', 'I147', 'I149', 'I14B', 'I14D', 'I14F', 'I151', 'I154', 'I156', 'I158', 'I15A', 'I15C', 'I15E', 'I160', 'I162')})
# The powers' figures (the wheel's and the quick select's): bone on the dark plate.
ALPHA_FILTERS.update({f'protohud__{name}.dds': _bone_figure for name in (
    'I9', 'IB', 'ID', 'IF', 'I11', 'I13', 'I15', 'I17', 'I19', 'I21')})
def _map_icon(original):
    """A mark of the pause map in the HUD's colours: what is red, blue or cyan in the game's
    picture in pale bone, as light as it was (the dark of an icon stays dark, its glow stays a
    glow); gold, white and black stay. The picture's alpha is the game's."""
    def f(image):
        from PIL import Image, ImageChops
        r, g, b, a = image.convert('RGBA').split()
        most = ImageChops.lighter(r, ImageChops.lighter(g, b))
        red = ImageChops.subtract(r, g).point(lambda v: 255 if v > 110 else 0)       # (gold: 60 apart)
        cool = ImageChops.subtract(b, r).point(lambda v: 255 if v > 20 else 0)
        which = ImageChops.lighter(red, cool)
        bone = Image.merge('RGB', [most.point(lambda v, c=c: min(255, v * 23 // 20) * c // 255) for c in LINE])   # (a dark red is no dim grey)
        out = Image.composite(bone, image.convert('RGB'), which).convert('RGBA')
        out.putalpha(a)
        return out
    return f


# ---- the maps' marks, drawn anew
#
# The game's marks are a sign in a frame: a shield for an event, a hexagon for an objective, a ring
# for a place. The alpha's are the game's own signs, pixel for pixel, on a plate of the HUD's: the
# minimap's star made regular, four points to the picture's corners with hollow sides between
# them (MARK_POWER), a dark plate with a pale edge for an event or a place, a pale plate with the
# sign dark on it for an objective. The minimap's are white pictures the game draws in a colour
# by their kind (game/p1/marks.cpp): their edge and sign stay white; the pause map's own are in
# the colour of the game's frame (bone after _map_icon, the mission's gold).
MARK_POWER = 0.75           # the plate: |x|^p + |y|^p = r^p, turned an eighth (1: a square; less: a star)
MARK_DARK = (20, 19, 18)    # the plate's dark, and a sign's on a pale plate
MARK_LINE = 0.09            # the pale edge's width, of the plate's reach to its sides
MARK_RIM = 0.07             # the dark line round the plate (it is seen on the map's white streets)
MARK_LEAST = 0.62           # the points' least distance from the middle, of the picture's size
MARK_SIDE = 2 ** (0.5 - 1 / MARK_POWER)    # how far the plate's sides are from its middle, of its points


def _mark_tip(reach, size, least=None):
    """How far the plate's points are from the picture's middle (pixels) for a sign that reaches
    `reach` pixels: the sign lies inside the plate's pale edge with half a pixel to spare, the
    plate is no smaller than MARK_LEAST (the marks are of a size, as the game's frames are), and
    the points and their rim stay in the picture."""
    return min(max((reach + 0.5) / ((1 - 2 * MARK_LINE) * MARK_SIDE), (MARK_LEAST if least is None else least) * size),
               0.92 * size / 2 * math.sqrt(2))


def _mark_plate(size, tip):
    """The plate's three masks (rim, plate, inside) on a picture `size` across: the points `tip`
    pixels from its middle, toward the corners."""
    from PIL import Image, ImageDraw
    up = 8
    def shape(r):
        mask = Image.new('L', (size * up, size * up), 0)
        points = []
        for i in range(240):
            a = 2 * math.pi * i / 240
            c, s = math.cos(a), math.sin(a)
            x = math.copysign(abs(c) ** (2 / MARK_POWER), c) * r
            y = math.copysign(abs(s) ** (2 / MARK_POWER), s) * r
            x, y = (x - y) * math.sqrt(0.5), (x + y) * math.sqrt(0.5)      # the points to the corners
            points.append(((size / 2 + x) * up, (size / 2 + y) * up))
        ImageDraw.Draw(mask).polygon(points, fill=255)
        return mask.resize((size, size), Image.LANCZOS)
    return shape(tip * (1 + MARK_RIM)), shape(tip), shape(tip * (1 - 2 * MARK_LINE))


def _mark(style, reach, sign='light', least=None):
    """A mark drawn anew from the game's picture: its sign (what is light within `reach` of the
    picture's half from its middle, or with sign='dark' what is dark there) on the alpha's
    plate; style 'event': a dark plate with a pale edge and the sign pale; 'objective': a pale
    plate with the sign dark. The pale is the game's own frame's colour. `least`: the plate's
    least size, where it is not MARK_LEAST."""
    def made(original):
        def f(image):
            from PIL import Image, ImageChops, ImageDraw
            image = image.convert('RGBA')
            size = min(image.size)
            r, g, b, a = image.split()
            value = ImageChops.lighter(r, ImageChops.lighter(g, b))
            # the frame's colour: the mean of the picture's lightest tenth
            raw = image.tobytes()
            seen = sorted(((max(raw[i:i + 3]), tuple(raw[i:i + 3])) for i in range(0, len(raw), 4) if raw[i + 3] > 200), reverse=True)
            top = [c for _, c in seen[:max(1, len(seen) // 10)]]
            pale = tuple(sum(c[k] for c in top) // len(top) for k in range(3)) if top else (255, 255, 255)
            # the sign: within its reach of the middle, soft at the edge
            up = 8
            disc = Image.new('L', (size * up, size * up), 0)
            rr = reach * size / 2 * up
            ImageDraw.Draw(disc).ellipse((size * up / 2 - rr, size * up / 2 - rr, size * up / 2 + rr, size * up / 2 + rr), fill=255)
            disc = disc.resize((size, size), Image.LANCZOS)
            ink = value if sign == 'light' else value.point(lambda v: 255 - v)
            ink = ImageChops.multiply(ImageChops.multiply(ink.point(lambda v: 0 if v < 70 else min(255, (v - 70) * 255 // 110)), disc), a)
            rim, plate, inside = _mark_plate(size, _mark_tip(reach * size / 2, size, least))
            out = Image.new('RGBA', image.size, MARK_DARK + (0,))
            out.paste(MARK_DARK + (235,), (0, 0), rim)
            out.paste(pale + (255,), (0, 0), plate)
            if style == 'event':
                out.paste(MARK_DARK + (255,), (0, 0), inside)
                colours = image.convert('RGB') if sign == 'light' else Image.new('RGB', image.size, pale)
                out.paste(colours, (0, 0), ink)                 # the game's own sign, as it is
            else:
                out.paste(MARK_DARK + (255,), (0, 0), ink)
            return out
        return f
    return made


def _after(first, then):
    """Two filters as one: `then` on what `first` made."""
    return lambda original: (lambda image: then(original)(first(original)(image)))


# The minimap's marks (fe_permanent, hud_minimap_<name>_diffuse): the events, the strike team and
# the objectives on the plate; the enemies' dots are small plates. (The frameless ones stay: the
# large kill's skull, the triangle, the base's badge, the hive.)
def _dot(reach):
    """An enemy's dot as a small pale plate with its dark rim."""
    def draw(size, box):
        from PIL import Image
        n = min(size)
        rim, plate, _ = _mark_plate(n, reach * n / 2 * math.sqrt(2))
        out = Image.new('RGBA', size, MARK_DARK + (0,))
        out.paste(MARK_DARK + (235,), (0, 0), rim)
        out.paste((255, 255, 255, 255), (0, 0), plate)
        return out
    return draw


MINIMAP_MARKS = {**{f'hud_minimap_{name}_diffuse.dds': _mark('event', 0.53) for name in (
                     'event_consume', 'event_glide', 'event_goto', 'event_infected', 'event_kill', 'event_locomotion',
                     'event_military', 'event_war', 'event_woi')},
                 'hud_minimap_enemystriketeam_diffuse.dds': _mark('event', 0.47),
                 **{f'hud_minimap_{name}_diffuse.dds': _mark('objective', 0.47) for name in (
                     'objective_consume', 'objective_goto', 'objective_mission', 'objective_protect')}}
MINIMAP_DOTS = {'hud_minimap_enemylarge_diffuse.dds': _dot(0.52), 'hud_minimap_enemysmall_diffuse.dds': _dot(0.32)}
# The pause map's own marks (fe_pause): those the game drew in a colour are bone first (the
# white ones the game tints itself: game/p1/marks.cpp), then each framed one is on the plate.
PAUSE_FILTERS = {f'protomap__{name}.dds': _map_icon for name in ('I45', 'I48', 'I4C')}
PAUSE_FILTERS.update({f'protomap__{name}.dds': _mark('event', 0.40) for name in ('I27', 'I2B', 'I2F', 'I33', 'I41')})
PAUSE_FILTERS.update({f'protomap__{name}.dds': _mark('event', 0.53, 'dark') for name in ('I16', 'I37', 'I3B')})
PAUSE_FILTERS['protomap__I24.dds'] = _after(_map_icon, _mark('event', 0.52))
PAUSE_FILTERS['protomap__I13.dds'] = _mark('objective', 0.34, least=0.50)       # (a small sign: a smaller plate)
PAUSE_FILTERS.update({f'protomap__{name}.dds': _after(_map_icon, _mark('objective', 0.34, least=0.50)) for name in ('I10', 'IA', 'ID')})
# The zones' colours and the events' discs the minimap lays over its map: the footage's map is its
# streets alone (as the 2008 mod's).
PERMANENT_PICTURES = {f'hud_minimap_{name}_diffuse.dds': pb._clear for name in pb.MINIMAP_AREAS}
PERMANENT_PICTURES.update(MINIMAP_DOTS)
# ... and the red smears behind the game's popups, in the HUD and in the menus (fe_permanent too).
POPUP_PANELS = {name: _dark_panel for name in ('protonewpopup__I38.dds', 'protopopup__I24.dds', 'protopopup__I29.dds')}
PERMANENT_FILTERS = {**MINIMAP_MARKS, **POPUP_PANELS, **LOADING_SIGNS}
