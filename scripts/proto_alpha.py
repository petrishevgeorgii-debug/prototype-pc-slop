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
ALPHA_FILTERS): the overlay is the skin, its line and the plate's rim; the N is clear; the map is white streets on dark; the health bar's emblem is
the small star. In fe_permanent (PERMANENT_PICTURES) the zones' colours over the map are clear.

The map's zoom is the engine's (game/p1/minimap.cpp: 220, 160 and 75 hundredths by Alex's speed
become ALPHA_ZOOM); the red opening is the picture's (post_process.frag, the health sent by
game/p1/console.cpp, THEORDER_BETA with h). The game folder is only read; scripts/proto_menu.py
writes the overrides, for a loose dump and for one in archives alike."""
import math
import random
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
PLATE_DARK = ((18, 17, 16), 129)   # the plate under the map: its colour and alpha (of 256)
PLATE_SIZE = 0.975                 # ... its outline: inside the rim's, under the map's mask's edge
BEHIND = 'protohud__I1C3.dds'      # the picture behind the game's map (its red lines): not shown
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


def _rect(data, at):
    """(x0, x1, y0, y1) px of the RECT at `at`."""
    bits = ''.join(f'{b:08b}' for b in data[at:at + 18])
    n = int(bits[:5], 2)
    values = []
    for i in range(4):
        v = int(bits[5 + i * n:5 + (i + 1) * n], 2)
        values.append((v - (1 << n) if v >> (n - 1) else v) / 20)
    return tuple(values)


def shape_bounds(data, shape_id):
    """(x0, x1, y0, y1) of a shape's bounds in the HUD's units, or None."""
    found = shape_tag(data, shape_id)
    if not found:
        return None
    return _rect(data, found[1] + 2)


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
    # The plate under the map: a shape of its own, the plate's outline (in the minimap's own
    # units) about the map's middle, dark and half seen through. (b70-b101 put the game's
    # picture behind its map there, drawn anew as the plate: but the game's shape draws that
    # picture twice, the top half of a ring and the same mirrored under it, each into a
    # rectangle half the shape's height; the plate came out as two flattened ovals, one over
    # the map and one under it, their ends out of the window above and below: "what are the
    # see-through ovals over and under the minimap".)
    depth = max((f['depth'] for f in inside if f['depth'] < masks[0]['depth']), default=0) + 1
    if depth < masks[0]['depth']:
        plate = max(pb._char_ids(data)) + 1
        made = pb._define_at(data, minimap, pm.tag(2, polygon_shape(plate, [(x / k * 20, y / k * 20) for x, y in outline(PLATE_SIZE)])))
        if made is not data:
            data = pb.add_place(made, minimap, {'move': 0, 'depth': depth, 'char': plate, 'cx': _tint(*PLATE_DARK),
                                                'matrix': (65536, 65536, 0, 0, round(ox * 20), round(oy * 20))})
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

    return patch_vehicle(plated_rest(recolour(data, mine), mine))


# ... and then in its hand (b120: "not all the HUD is in the alpha's style yet"): the scan lines
# the game puts behind the events' meter, the mission's callout and the events' messages (a band
# of red lines with a red line along its top and bottom, under the menus' picture a grey one) are
# the objective popup's plate: dark between two pale lines (the band's own place and size; its
# fades are the plate's); the red glow about the texts (the hints, the callouts, the timer, the
# meters' names, the messages) is a dark one, as a text on the HUD's plates (the red static
# behind the messages is already the popups' dark panel: POPUP_PANELS); the meters' red-edged
# cream caps are not shown, as the health bar's bracket; the weapons' and
# vehicles' large bracket is the minimap's skin (pale bone, its edge lighter).
SCANS = tuple(f'protohud__{n}.dds' for n in ('IF8', 'IFA', 'I18B', 'I18F', 'I17A', 'I17D'))   # the scan bands' pictures
REST_GLOW = (20, 19, 18)          # (the plates' dark: PAUSE_DARK)


def _dark_glows(rest):
    """A PlaceObject3's filters with its red glows and shadows dark (as strong), or None."""
    if not rest:
        return None
    out, p, changed = bytearray(rest), 1, False
    sizes = {0: 23, 1: 9, 2: 15, 3: 27, 4: 19, 5: 19, 6: 80, 7: 19}
    for _ in range(rest[0]):
        if p >= len(rest) or rest[p] not in sizes:
            break
        kind = rest[p]
        if kind in (0, 2) and p + 4 <= len(rest):
            r, g, b = rest[p + 1:p + 4]
            if r >= 100 and g < 0.45 * r and b < 0.45 * r:
                out[p + 1:p + 4] = bytes(REST_GLOW)
                changed = True
        p += 1 + sizes[kind]
    return bytes(out) if changed else None


def _bounds(data, char, matrix, depth=0):
    """(x0, y0, x1, y1) of everything a character shows, through `matrix` (no turns), or None."""
    if depth > 6 or matrix[2] or matrix[3]:
        return None
    sx, sy, tx, ty = matrix[0] / 65536, matrix[1] / 65536, matrix[4] / 20, matrix[5] / 20
    b = shape_bounds(data, char)
    if b:
        xs, ys = (tx + sx * b[0], tx + sx * b[1]), (ty + sy * b[2], ty + sy * b[3])
        return min(xs), min(ys), max(xs), max(ys)
    boxes, masks = [], []
    for f in pb._places(data, char) or []:
        if 'char' in f and not f['move']:
            m = f.get('matrix') or (65536, 65536, 0, 0, 0, 0)
            inner = _bounds(data, f['char'], m, depth + 1)
            if inner is None:
                return None
            xs = (tx + sx * inner[0], tx + sx * inner[2])
            ys = (ty + sy * inner[1], ty + sy * inner[3])
            (masks if 'clip' in f else boxes).append((min(xs), min(ys), max(xs), max(ys), f['depth'], f.get('clip', 0)))
    # what a mask covers shows only inside it
    for i, b in enumerate(boxes):
        for m in masks:
            if m[4] < b[4] <= m[5]:
                boxes[i] = (max(b[0], m[0]), max(b[1], m[1]), min(b[2], m[2]), min(b[3], m[3]), b[4], b[5])
    boxes = [b for b in boxes if b[2] > b[0] and b[3] > b[1]]
    if not boxes:
        return None
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)


def _bands(data):
    """{a scan band's sprite: its box (x0, y0, x1, y1)}: a sprite that shows the scan bands'
    pictures and nothing else, at least twice as wide as tall (and not inside another band)."""
    ids = pb.image_ids(data)
    scans = {ids[n] for n in SCANS if n in ids}
    if not scans:
        return {}
    shapes = {c for i in scans for c in pb._shapes_with(data, i)}
    pictures = {}
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code in (2, 22, 32, 83):
            c = struct.unpack_from('<H', data, body)[0]
            pictures[c] = c in shapes
    memo = {}

    def only_scans(char, depth=0):
        if char in memo:
            return memo[char]
        if char in pictures:
            memo[char] = pictures[char]
            return memo[char]
        inside = [f['char'] for f in pb._places(data, char) or [] if 'char' in f and not f['move'] and 'clip' not in f]
        memo[char] = bool(inside) and depth < 6 and all(only_scans(c, depth + 1) for c in inside)
        return memo[char]
    found = {}
    for code, _, body, _ in pm.tags(data, pm.movie_start(data), len(data)):
        if code != 39:
            continue
        sprite = struct.unpack_from('<H', data, body)[0]
        if not only_scans(sprite):
            continue
        box = _bounds(data, sprite, (65536, 65536, 0, 0, 0, 0))
        if box and box[2] - box[0] > 2 * (box[3] - box[1]) > 0:
            found[sprite] = box
    # a band inside another band: the outer one only
    inner = {f['char'] for b in found for f in pb._places(data, b) or [] if 'char' in f}
    return {b: box for b, box in found.items() if b not in inner}


def has_rest_plates(data):
    """Whether the rest of the HUD is in the alpha's hand: a scan band is a plate of the mod's."""
    mark = bytes(b'\0' + bytes(PAUSE_DARK + (BAR_PLATE_ALPHA,)) + b'\0' + bytes(LINE + (240,)))
    return any(mark in data[t[1]:t[2]] for t in (shape_tag(data, c) for c in pb._char_ids(data)) if t)


def plated_rest(data, mine):
    """protohud.gfx's rest (`mine`: its characters) in the alpha's hand (see above)."""
    bands = _bands(data)                        # (placed by the rest only: the health bar's stays)
    for band, (x0, y0, x1, y1) in sorted(bands.items()):
        plate = max(pb._char_ids(data)) + 1
        w = BAR_LINE
        shape = pm.tag(32, styled_shape(plate, [PAUSE_DARK + (BAR_PLATE_ALPHA,), LINE + (240,)], [], [
            (_twips([(x0, y0), (x1, y0), (x1, y1), (x0, y1)]), 1, 0, 0),
            (_twips([(x0, y0), (x1, y0), (x1, y0 + w), (x0, y0 + w)]), 2, 0, 0),
            (_twips([(x0, y1 - w), (x1, y1 - w), (x1, y1), (x0, y1)]), 2, 0, 0)]))
        made = pb._define_at(data, band, shape)
        if made is data:
            continue
        data = made
        owners = []

        def find(pos, end, owner):
            for code, _, body, tag_end in pm.tags(data, pos, end):
                if code == 39:
                    find(body + 4, tag_end, struct.unpack_from('<H', data, body)[0])
                elif code in (26, 70) and owner is not None and pb._parse_place(data, body, code, tag_end).get('char') == band:
                    owners.append(owner)
        find(pm.movie_start(data), len(data), None)
        for owner in sorted(set(owners) & set(mine)):
            depths = {f['depth'] for f in pb._places(data, owner) or [] if f.get('char') == band}

            thin = y1 - y0 < 8                  # a band's own line (a plate has its two): not shown

            def to_plate(f, depths=depths, plate=plate, thin=thin):
                if f['depth'] not in depths:
                    return False
                if f.get('char') == band:
                    f['char'] = plate
                cx = f.get('cx')
                if thin:
                    f['cx'] = ((256, 256, 256, 0), None)
                elif cx is not None:            # its fades stay (the band's faint: the plate's full), its tint goes
                    alpha = cx[0][3] if cx[0] else 256
                    f['cx'] = ((256, 256, 256, min(256, round(alpha * 2.5))), None)
                rest = f.get('rest')
                if f.get('flags3', 0) & 2 and rest and len(rest) == 1:
                    f['flags3'] &= ~2                   # (its adding blend: the plate's own)
                    f.pop('rest', None)
                return True
            data = pb.edit_places(data, owner, to_plate)

    def glows(f):
        if not f.get('flags3', 0) & 1:
            return False
        new = _dark_glows(f.get('rest'))
        if new is None:
            return False
        f['rest'] = new
        return True
    for char in sorted(mine):
        if pb._places(data, char):
            data = pb.edit_places(data, char, glows)
    return data


def patch_vehicle(data):
    """protohud.gfx with the vehicle's health (a tank's, a helicopter's) as Alex's: on a dark plate
    between two pale lines, its fill white, the game's slanting dark band not shown; unchanged
    when the bar is not laid out as the game's."""
    root = {}
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code in (26, 70):
            f = pb._parse_place(data, body, code, end)
            if f.get('name') and 'char' in f:
                root[f['name']] = f['char']
    bar = root.get(b'vehicleHealthHUD')
    places = pb._places(data, bar) or [] if bar is not None else []
    named = {f.get('name'): f for f in places if not f['move'] and 'char' in f}
    if not all(n in named for n in (b'BG', b'damage', b'nodes')) or any(f['depth'] == 2 for f in places):
        return data
    nodes = named[b'nodes']
    mask = next((f for f in pb._places(data, nodes['char']) or [] if 'clip' in f and 'char' in f and 'matrix' in f), None)
    if not mask:
        return data
    m = nodes['matrix']
    inner = _bounds(data, mask['char'], mask['matrix'])
    if not inner or m[2] or m[3]:
        return data
    x0, x1 = sorted((m[4] / 20 + m[0] / 65536 * inner[0], m[4] / 20 + m[0] / 65536 * inner[2]))
    y0, y1 = sorted((m[5] / 20 + m[1] / 65536 * inner[1], m[5] / 20 + m[1] / 65536 * inner[3]))
    plate = max(pb._char_ids(data)) + 1
    w = BAR_LINE
    shape = pm.tag(32, styled_shape(plate, [PAUSE_DARK + (BAR_PLATE_ALPHA,), LINE + (240,)], [], [
        (_twips([(x0, y0), (x1, y0), (x1, y1), (x0, y1)]), 1, 0, 0),
        (_twips([(x0, y0), (x1, y0), (x1, y0 + w), (x0, y0 + w)]), 2, 0, 0),
        (_twips([(x0, y1 - w), (x1, y1 - w), (x1, y1), (x0, y1)]), 2, 0, 0)]))
    made = pb._define_at(data, bar, shape)
    if made is data:
        return data
    data = made

    def band(f):
        if f.get('name') == b'BG' or (f['move'] and f['depth'] == named[b'BG']['depth']):
            f['cx'] = ((256, 256, 256, 0), None)
            return True
        return False
    data = pb.edit_places(data, bar, band)
    data = pb.add_place(data, bar, {'move': 0, 'depth': 2, 'char': plate, 'matrix': (65536, 65536, 0, 0, 0, 0)})

    def white(f):
        cx = f.get('cx')
        if not cx or not cx[1] or 'clip' in f or tuple(cx[1][:3]) != REST_GOLD:
            return False
        f['cx'] = (cx[0], BAR_FILL + (cx[1][3],))
        return True
    return pb.edit_places(data, nodes['char'], white)


def _skin_bracket(original):
    """The large bracket (dark metal with a pale edge) as the minimap's skin: its dark the skin's
    bone, see-through as the skin, its pale edge the skin's line."""
    def f(image):
        from PIL import Image, ImageChops
        r, g, b, a = image.convert('RGBA').split()
        light = ImageChops.lighter(r, ImageChops.lighter(g, b))
        edge = light.point(lambda v: 255 if v > 150 else round(v * 255 / 150) if v > 60 else 0)
        skin = Image.new('RGB', image.size, VEIL[0])
        out = Image.composite(Image.new('RGB', image.size, LINE), skin, edge).convert('RGBA')
        alpha = ImageChops.multiply(a, Image.composite(Image.new('L', image.size, 255), Image.new('L', image.size, VEIL[1]), edge))
        out.putalpha(alpha)
        return out
    return f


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


# ---- the main menu
#
# The game's main menu is a list down the left edge in a bracket of fine red lines, the logo shown
# once as the menu comes in and gone at rest, over the game's film of the city. The alpha's (b105;
# b84-b104 had the logo in the middle and the list on one plate under it: "it looks strange all
# the same, do it all as you like, only make it something really interesting") is the alpha's
# HUD grown to a menu:
#  - on the right, the whole island: the pause map's streets (its shape copied from protomap.gfx)
#    faint bone, the virus spreading under them in the big map's gold and the army in its steel
#    (ragged spots inside the shore, seen between the streets; b106 had them under the streets'
#    shape as a mask, which the game showed nothing of), each growing, staying and fading in a
#    time of its own; a pale scan goes down across the brackets; the island fits between the bars
#    the game draws over the menu's top and bottom;
#    the HUD's marks on it; brackets at its corners (b105 had the minimap's star there, the city
#    going round in its window: "the idea is cool, the doing not so much, do something else");
#  - on the left, the logo, and under it the list; the chosen row lies on a dark plate between
#    two pale lines with the HUD's mark at its head, which slides to the row chosen (a script of
#    the movie's own reads which button is lit);
#  - from the plate a pale lead draws itself out to a place on the island for each row, where a
#    sight closes on it and holds, its ring going out (the same script sends the lead's sprite to
#    the row's frame; b107);
#  - the screen's title ("main menu") is not shown: the logo says it.
# All of it is drawn in the movie itself (no picture of the game's is needed), in the HUD's bone,
# white and dark, which the menus' picture leaves as they are. Positions in the screen's 1280 x 720.
MAIN_LOGO = (300.0, 184.0, 0.92)        # the logo's middle and scale
MAIN_LIST = (150.0, 292.0, 40.0)        # the list: its texts' left edge, the first row's top, a row
MAIN_ROWS = (('mcBtnNew',), ('mcBtnContinue',), ('mcBtnOptions',), ('mcBtnExtra',), ('mcBtnQuit', 'mcBtnSwitchProfile'), ('mcBtnDev',))
MAIN_PICK = (112.0, 470.0, -6.0, 32.0)  # the chosen row's plate: left, right, top and bottom from its text's top
MAIN_PICK_EASE = 0.35                   # how much of the way to the row chosen the plate goes in a frame
MAIN_LINE = 1.6
MAIN_CITY = (930.0, 354.0, 0.45)        # the island: its middle on the screen (its bounds'), its scale
MAIN_CITY_TINT = (214, 208, 194, 120)   # the streets' colour multiplied: faint bone
MAIN_EDGE = 16.0                        # the brackets at the island's corners: how far out, their arms
# the virus going over the island, under its streets (all of each inside its shore, with the game's
# map): (middle on the map, radius in its units, frames it grows,
# frames it stays, frames it fades, the frame it starts at); the army's (steel) last
MAIN_SPREAD = (((-55.0, -300.0), 150.0, 900, 300, 180, 0), ((45.0, 60.0), 120.0, 780, 360, 180, 420),
               ((-50.0, 290.0), 75.0, 840, 240, 240, 800), ((45.0, 455.0), 110.0, 720, 300, 180, 200))
MAIN_ARMY = ((-80.0, 80.0), 110.0, 1500, 600, 300, 600)
MAIN_RIM = (1.22, 90)                   # the spread's fainter edge: its size, the core's, and its alpha
MAIN_SPREAD_ALPHA = 200                 # the virus's and the army's alpha at their fullest
MAIN_INTRO = (84, 4, 46, 16, 12)        # the island coming in: frames, the frame its scan starts, the scan's frames, the brackets', a mark's pop
MAIN_INTRO_SCAN = 235                   # that scan's alpha at its foot
MAIN_SCAN = (300, 150, 30.0, 90)        # the scan down the island: frames going, frames waiting, its height px, its alpha
MAIN_MARKS = (((-60.0, -280.0), 'event'), ((120.0, 40.0), 'event'), ((-130.0, 330.0), 'event'),
              ((20.0, -120.0), 'objective'), ((40.0, 520.0), 'objective'))   # on the map, in its units
MAIN_MARK = (11.0, 13.0)                # a mark's plate: its tip on the screen, an event's and an objective's
MAIN_LOGO_DEPTH, MAIN_GLOW_DEPTH, MAIN_COLUMN_DEPTHS = 17, 19, (21, 25)   # as scripts/proto_beta.py has them
MAIN_FREE = (26, 10, 24)                # depths of the main timeline nothing is at: the chosen row's plate (under the buttons), the island, the lead
# the lead: from the chosen row's plate a line goes out to a place on the island, where a sight
# closes on it; a place for each row on the screen: one of MAIN_MARKS each, where city_tags puts
# them with the game's map (its streets' bounds -299.1, 314.7, -500.7, 646.15)
MAIN_SITES = ((899.5, 195.3), (935.5, 267.3), (980.5, 339.3), (868.0, 469.8), (944.5, 555.3))
MAIN_ELBOW = 716.0                      # where the lead turns towards the place, on the screen
MAIN_LEAD = (8, 10, 12, 1.8, 16.0)      # frames the first part draws, the second, the sight closing; the line's width; the sight's size
MAIN_SIGHT_PULSE = 72                   # frames of the sight's ring going out
MAIN_LEAD_NAME = 'mcAlphaLead'
MAIN_TITLE = '$MAIN_MENU'               # the screen's title, not shown


def styled_shape(shape_id, fills, lines, contours):
    """A DefineShape3 tag's body: `contours` [(points in twips, fill inside, fill outside, line)]
    of straight edges, the fills and lines numbered from 1 in `fills` [(r, g, b, a)] and `lines`
    [(width px, (r, g, b, a))], 0 for none. Which side is inside goes by each outline's own turn."""
    every = [p for c in contours for p in c[0]]
    xs, ys = [int(round(p[0])) for p in every], [int(round(p[1])) for p in every]
    w = pb._BitWriter()
    n = pb._nbits(min(xs), max(xs), min(ys), max(ys))
    w.u(n, 5)
    for v in (min(xs), max(xs), min(ys), max(ys)):
        w.s(v, n)
    out = bytearray(struct.pack('<H', shape_id) + w.bytes())
    out += bytes((len(fills),)) + b''.join(b'\0' + bytes(c) for c in fills)
    out += bytes((len(lines),)) + b''.join(struct.pack('<H', round(width * 20)) + bytes(c) for width, c in lines)
    fill_bits, line_bits = max(1, len(fills)).bit_length(), max(1, len(lines)).bit_length() if lines else 0
    w = pb._BitWriter()
    w.u(fill_bits, 4)
    w.u(line_bits, 4)
    for points, inside, outside, line in contours:
        points = [(int(round(x)), int(round(y))) for x, y in points]
        area = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]))
        left, right = (inside, outside) if area > 0 else (outside, inside)   # (the left of a clockwise outline is inside)
        x, y = points[0]
        w.u(0, 1)
        w.u(0b01111 if line_bits else 0b00111, 5)       # a move, fill 0, fill 1 (and a line)
        n = pb._nbits(x, y)
        w.u(n, 5)
        w.s(x, n)
        w.s(y, n)
        w.u(left, fill_bits)
        w.u(right, fill_bits)
        if line_bits:
            w.u(line, line_bits)
        for nx, ny in points[1:] + points[:1]:
            dx, dy = nx - x, ny - y
            x, y = nx, ny
            if (dx, dy) == (0, 0):
                continue
            n = max(pb._nbits(dx, dy), 2)
            w.u(0b11, 2)
            w.u(n - 2, 4)
            w.u(1, 1)
            w.s(dx, n)
            w.s(dy, n)
    w.u(0, 6)
    return bytes(out + w.bytes())


def _twips(points, k=1.0, x=0.0, y=0.0):
    return [((px * k + x) * 20, (py * k + y) * 20) for px, py in points]


def _circle(radius, n=48, x=0.0, y=0.0):
    return [(x + radius * math.cos(2 * math.pi * i / n), y + radius * math.sin(2 * math.pi * i / n)) for i in range(n)]


def _place(depth, char, matrix=(65536, 65536, 0, 0, 0, 0), cx=None, name=None, clip=None, move=False):
    f = {'move': int(move), 'depth': depth}
    if char is not None:
        f['char'] = char
    if matrix is not None:
        f['matrix'] = matrix
    if cx is not None:
        f['cx'] = cx
    if name is not None:
        f['name'] = name
    if clip is not None:
        f['clip'] = clip
    return pm.tag(26, pb._build_place(f))


def _sprite(sprite_id, frames):
    """A DefineSprite of `frames`: each a list of whole tags, shown in turn."""
    body = b''.join(b''.join(tags) + pm.tag(1, b'') for tags in frames) + pm.tag(0, b'')
    return pm.tag(39, struct.pack('<HH', sprite_id, len(frames)) + body)


def _turning(k, degrees, x=0.0, y=0.0):
    """A place's matrix: scaled `k`, turned `degrees` clockwise on the screen, at (x, y) px."""
    t = math.radians(degrees)
    c, s = math.cos(t) * k, math.sin(t) * k
    return (round(c * 65536), round(c * 65536), round(s * 65536), round(-s * 65536), round(x * 20), round(y * 20))


def map_streets(map_movie):
    """(the body of the pause map's streets shape (a DefineShape4 of colours) with its id at
    0, its streets white, the park dark), or None when the map is not laid out as the game's."""
    found = _map_parts(map_movie) if map_movie else None
    if not found:
        return None
    for shape, (fills, lines) in found[1].items():
        if any(c[:3] in MAP_FILLS for _, c in fills):
            code, body, end = shape_tag(map_movie, shape)
            out = bytearray(map_movie[body:end])
            for offset, colour in fills:
                new = MAP_STREET if colour[:3] == (46, 41, 31) else MAIN_PARK if colour[:3] == (34, 30, 24) else None
                if new:
                    out[offset - body:offset - body + 4] = bytes(new) + b'\xff'
            for offset, colour in lines:
                out[offset - body:offset - body + 4] = bytes(MAP_STREET) + b'\xff'
            struct.pack_into('<H', out, 0, 0)
            return bytes(out)
    return None


MAIN_PARK = (70, 68, 62)


def _blob(radius, seed, n=40):
    """A round shape with a ragged edge: the virus's spread."""
    rnd = random.Random(seed)
    waves = [(rnd.uniform(0.04, 0.12), rnd.randint(2, 7), rnd.uniform(0, 2 * math.pi)) for _ in range(4)]
    out = []
    for i in range(n):
        t = 2 * math.pi * i / n
        r = radius * (1 + sum(a * math.sin(k * t + p) for a, k, p in waves))
        out.append((r * math.cos(t), r * math.sin(t)))
    return out


def _cycle(spread):
    """[(scale, alpha of 256)] of a spread's frames, from the frame it starts at."""
    _, _, grow, stay, fade, start = spread
    every = ([((0.15 + 0.85 * (1 - (1 - f / grow) ** 2)), min(256, round(256 * f / 60))) for f in range(grow)] + [(1.0, 256)] * stay
             + [(1.0, round(256 * (1 - (f + 1) / fade))) for f in range(fade)])
    return every[start:] + every[:start]


def city_tags(first_id, streets=None):
    """(the tags that define the island and all on it, its sprite's id): the pause map's streets
    at MAIN_CITY's scale, faint, the virus going over them (gold) and the army (steel), a scan
    going down them, the HUD's marks, brackets at its corners. `streets`: map_streets' body,
    None for the brackets and the marks alone."""
    k = MAIN_CITY[2]
    ids = iter(range(first_id, first_id + 64))
    tags = []

    def shape(fills, lines, contours):
        i = next(ids)
        tags.append(pm.tag(32, styled_shape(i, fills, lines, contours)))
        return i

    def sprite(frames):
        i = next(ids)
        tags.append(_sprite(i, frames))
        return i
    parts = []
    # the island comes in when the menu does (MAIN_INTRO): the brackets close in, a bright scan
    # goes down and the streets come up behind it (faint till it is well down), each mark pops up as the scan reaches it, the
    # virus and the army fade in; then it stops, all in it going on
    total, start, sweep, close, pop = MAIN_INTRO
    swept = lambda f: _ease(max(0.0, min(1.0, (f - start) / sweep)))
    spread_in = lambda f: max(0.0, min(1.0, (f - start - sweep * 0.7) / (total - 1 - start - sweep * 0.7)))
    layers = []                         # (depth, character, the frame it comes in, its matrix and colour by frame or None)
    if streets:
        city = next(ids)
        tags.append(pm.tag(83, struct.pack('<H', city) + streets[2:]))
        x0, x1, y0, y1 = (v * k for v in _rect(streets, 2))
        ox, oy = -(x0 + x1) / 2, -(y0 + y1) / 2             # the map's middle from the island's
        x0, x1, y0, y1 = x0 + ox, x1 + ox, y0 + oy, y1 + oy
        lengths = []
        for n, (spread, colour) in enumerate([(s_, MAP_ZONES[b'mcInfectedLayer'][0]) for s_ in MAIN_SPREAD]
                                             + [(MAIN_ARMY, MAP_ZONES[b'mcMilitaryLayer'][0])]):
            (mx, my), radius = spread[:2]
            core = shape([colour + (255,)], [], [(_twips(_blob(radius * k, n)), 1, 0, 0)])
            rim = shape([colour + (MAIN_RIM[1],)], [], [(_twips(_blob(radius * k * MAIN_RIM[0], n + 50)), 1, 0, 0)])
            blob = sprite([[_place(1, rim), _place(2, core)]])          # its edge: a fainter ring ahead of it
            steps = _cycle(spread)
            lengths.append(len(steps))
            parts.append((blob, mx * k + ox, my * k + oy, steps))
        # the scan: slices of a band across the brackets, brightest at its foot, going down past the island
        going, waiting, height, alpha = MAIN_SCAN
        slices = 10
        band = shape([WHEEL_WHITE + (max(1, round(alpha * ((i + 1) / slices) ** 2)),) for i in range(slices)], [],
                     [(_twips([(x0 - MAIN_EDGE, -height + height * i / slices), (x1 + MAIN_EDGE, -height + height * i / slices),
                               (x1 + MAIN_EDGE, -height + height * (i + 1) / slices), (x0 - MAIN_EDGE, -height + height * (i + 1) / slices)]), i + 1, 0, 0)
                      for i in range(slices)])
        scan = sprite([[_place(1, band if f == 0 else None, _scaled(1, 0, y0 + (y1 - y0 + height) * f / going), move=f > 0)]
                       for f in range(going)] + [[_place(1, None, _scaled(1, 0, y0 - height * 2), move=True)]] + [[]] * (waiting - 1))
        spreads = []
        for blob, x, y, steps in parts:
            spreads.append(sprite([[_place(1, blob if f == 0 else None, _scaled(scale_, x, y), cx=((256, 256, 256, a * MAIN_SPREAD_ALPHA // 256), None), move=f > 0)]
                                   for f, (scale_, a) in enumerate(steps)]))
        # under the streets, seen between them (no mask: the game's menus did not show what one held)
        for i, s_ in enumerate(spreads):
            layers.append((1 + i, s_, 0, lambda f: (None, ((256, 256, 256, round(256 * spread_in(f))), None))))
        layers.append((1 + len(spreads), scan, total - 1, None))
        layers.append((2 + len(spreads), city, 0, lambda f: (_scaled(k, ox, oy), (MAIN_CITY_TINT[:3] + (round(MAIN_CITY_TINT[3] * swept(f) ** 2.2),), None))))
        depth = 3 + len(spreads)
    else:
        x0, x1, y0, y1 = -180.0, 180.0, -300.0, 380.0
        depth, ox, oy = 1, 0.0, 0.0
    # the marks
    event = shape([PAUSE_DARK + (240,), WHEEL_WHITE + (255,)], [(1.2, LINE + (255,))],
                  [(_plate_points(MAIN_MARK[0]), 1, 0, 1), (_twips(_circle(2.6, 16)), 2, 0, 0)])
    goal = shape([WHEEL_WHITE + (255,), PAUSE_DARK + (255,)], [(1.2, PAUSE_DARK + (255,))],
                 [(_plate_points(MAIN_MARK[1]), 1, 0, 1), (_twips(_circle(3.0, 16)), 2, 0, 0)])
    halo = shape([LINE + (255,)], [], [(_twips(_circle(MAIN_MARK[1] * 1.6, 40)), 1, 0, 0),
                                        (_twips(_circle(MAIN_MARK[1] * 1.35, 40)), 0, 1, 0)])
    beats = 96
    pulse = sprite([[_place(1, halo, _scaled(0.6), cx=((256, 256, 256, 200), None)), _place(2, goal)]] +
                   [[_place(1, None, _scaled(0.6 + 0.9 * f / beats), cx=((256, 256, 256, round(200 * (1 - f / beats) ** 1.5)), None), move=True)]
                    for f in range(1, beats)])
    height = MAIN_SCAN[2]
    foot = lambda f: y0 - MAIN_EDGE + (y1 - y0 + 2 * MAIN_EDGE + height) * swept(f)
    for (x, y), kind in MAIN_MARKS:
        mx, my = x * k + ox, y * k + oy
        at = next((f for f in range(start, total) if foot(f) >= my), total - 1 - pop)
        at = min(at, total - 1 - pop)
        sizes = lambda f, at=at, mx=mx, my=my: (_scaled(_pop(min(1.0, (f - at) / pop)), mx, my), None)
        layers.append((depth, pulse if kind == 'objective' else event, at, sizes))
        depth += 1
    # the brackets at the corners
    m, arm = MAIN_EDGE, MAIN_EDGE * 1.6
    w = 1.6
    corners = []
    for cx_, cy_, sx, sy in ((x0 - m, y0 - m, 1, 1), (x1 + m, y0 - m, -1, 1), (x0 - m, y1 + m, 1, -1), (x1 + m, y1 + m, -1, -1)):
        corners.append((_twips([(cx_, cy_), (cx_ + sx * arm, cy_), (cx_ + sx * arm, cy_ + sy * w), (cx_ + sx * w, cy_ + sy * w),
                                (cx_ + sx * w, cy_ + sy * arm), (cx_, cy_ + sy * arm)]), 1, 0, 0))
    brackets = shape([LINE + (200,)], [], corners)
    layers.append((depth, brackets, 0, lambda f: (_scaled(1 + 0.22 * (1 - _ease(min(1.0, (f + 1) / close)))),
                                                    ((256, 256, 256, round(256 * min(1.0, (f + 1) / close))), None))))
    # the bright scan of the coming in, over the streets
    slices = 10
    lit = shape([WHEEL_WHITE + (max(1, round(MAIN_INTRO_SCAN * ((i + 1) / slices) ** 2)),) for i in range(slices)], [],
                [(_twips([(x0 - MAIN_EDGE, -height + height * i / slices), (x1 + MAIN_EDGE, -height + height * i / slices),
                          (x1 + MAIN_EDGE, -height + height * (i + 1) / slices), (x0 - MAIN_EDGE, -height + height * (i + 1) / slices)]), i + 1, 0, 0)
                 for i in range(slices)])
    frames = [[] for _ in range(total)]
    for depth_, char, at, state in layers:
        last = None
        for f in range(at, total):
            matrix, cx = state(f) if state else (None, None)
            if f == at:
                frames[f].append(_place(depth_, char, matrix if matrix is not None else (65536, 65536, 0, 0, 0, 0), cx=cx))
            elif (matrix, cx) != last:
                frames[f].append(_place(depth_, None, matrix, cx=cx, move=True))
            last = (matrix, cx)
            if state is None:
                break
    band = depth + 1
    for f in range(start, start + sweep + 1):
        frames[f].append(_place(band, lit if f == start else None, _scaled(1, 0, foot(f)), move=f > start))
    frames[start + sweep + 1].append(pm.tag(28, struct.pack('<H', band)))
    frames[-1].append(pm.tag(12, b'\x07\0'))                       # stop: it has come in
    island = sprite(frames)
    return b''.join(tags), island


def _pop(t):
    """A mark's size as it pops up (t from 0 to 1): past its own and back."""
    if t < 0.55:
        return 0.2 + 1.1 * _ease(t / 0.55)
    return 1.3 - 0.3 * _ease((t - 0.55) / 0.45)


def picker_tags(first_id, buttons, rows=None):
    """(the tags that define the chosen row's plate, its sprite's id): a dark plate between two
    pale lines with the HUD's mark at its head, which goes each frame to the row whose button is
    lit (frame 2 of the game's protoButton: Highlight), and is not shown while none is."""
    left, right, top, bottom = MAIN_PICK
    dx, dy = pb.MAIN_TEXT
    y0, y1 = top + dy, bottom + dy                         # from the button's own place
    x0, x1 = left, right                                   # on the screen: the sprite stands at x 0
    plate = first_id
    tags = [pm.tag(32, styled_shape(plate, [PAUSE_DARK + (225,), LINE + (240,), WHEEL_WHITE + (255,)], [], [
        (_twips([(x0, y0), (x1, y0), (x1, y1), (x0, y1)]), 1, 0, 0),
        (_twips([(x0, y0), (x1, y0), (x1, y0 + MAIN_LINE), (x0, y0 + MAIN_LINE)]), 2, 0, 0),
        (_twips([(x0, y1 - MAIN_LINE), (x1, y1 - MAIN_LINE), (x1, y1), (x0, y1)]), 2, 0, 0),
        (_plate_points(7.5, 0.8)[::-1] and [(px + (x0 + 17) * 20, py + (y0 + y1) / 2 * 20) for px, py in _plate_points(7.5, 0.8)], 3, 0, 0)]))]
    a = pm.Asm()
    rows = rows or [0] * len(buttons)
    a.push('t', pm.UNDEF); a.op('SetVariable')
    a.push('n', 1); a.op('SetVariable')
    for i, name in enumerate(buttons):
        a.push('_parent'); a.op('GetVariable'); a.push(name); a.op('GetMember')
        a.push('_currentframe'); a.op('GetMember'); a.push(2); a.op('Equals2', 'Not'); a.branch('If', f'skip{i}')
        a.push('n', rows[i] + 2); a.op('SetVariable')                 # the lead's frame: the row's
        a.push('t'); a.push('_parent'); a.op('GetVariable'); a.push(name); a.op('GetMember'); a.push('_y'); a.op('GetMember')
        a.op('SetVariable')
        a.label(f'skip{i}')
    # the lead: to the frame of the row lit (1: none), when it is another
    a.get('n'); a.get('last'); a.op('Equals2'); a.branch('If', 'same')
    a.get('n'); a.push(1); a.push('_parent'); a.op('GetVariable'); a.push(MAIN_LEAD_NAME); a.op('GetMember')
    a.push('gotoAndStop'); a.op('CallMethod', 'Pop')
    a.push('last'); a.get('n'); a.op('SetVariable')
    a.label('same')
    a.get('t'); a.push(pm.UNDEF); a.op('Equals2', 'Not'); a.branch('If', 'lit')
    a.push('this'); a.op('GetVariable'); a.push('_visible', False); a.op('SetMember')
    a.push('seen', False); a.op('SetVariable')
    a.branch('Jump', 'end')
    a.label('lit')
    a.get('seen'); a.branch('If', 'ease')
    a.push('this'); a.op('GetVariable'); a.push('_y'); a.get('t'); a.op('SetMember')
    a.push('seen', True); a.op('SetVariable')
    a.label('ease')
    # this._y = this._y + (t - this._y) * ease
    a.push('this'); a.op('GetVariable'); a.push('_y')
    a.push('this'); a.op('GetVariable'); a.push('_y'); a.op('GetMember')
    a.get('t'); a.push('this'); a.op('GetVariable'); a.push('_y'); a.op('GetMember'); a.op('Subtract')
    a.push(MAIN_PICK_EASE); a.parts.append(b'\x0c')       # Multiply
    a.op('Add2', 'SetMember')
    a.push('this'); a.op('GetVariable'); a.push('_visible', True); a.op('SetMember')
    a.label('end')
    code = pm.tag(12, a.bytes() + b'\0')
    sprite = first_id + 1
    tags.append(pm.tag(39, struct.pack('<HH', sprite, 2) + _place(1, plate) + code + pm.tag(1, b'') + code + pm.tag(1, b'') + pm.tag(0, b'')))
    return b''.join(tags), sprite


def _ease(t):
    return 1 - (1 - t) ** 3


def _stretched(length, degrees, x, y):
    """A place's matrix: a line MAIN_LEAD's unit long along x made `length` px, turned `degrees` clockwise, from (x, y)."""
    t = math.radians(degrees)
    c, s = math.cos(t), math.sin(t)
    return (round(c * length * 65536), round(c * 65536), round(s * length * 65536), round(-s * 65536), round(x * 20), round(y * 20))


def lead_tags(first_id, rows):
    """(the tags of the lead, its sprite's id): frame 1 empty, then a frame for each of `rows`
    rows; each holds a sprite that draws a pale line from the row's plate out to MAIN_ELBOW and on
    to the row's place on the island (MAIN_SITES), where a sight closes on it and then holds, its
    ring going out. The plate's script goes to the row's frame (gotoAndStop): each frame's sprite
    is another, so it draws itself again each time."""
    ids = iter(range(first_id, first_id + 64))
    tags = []

    def shape(fills, lines, contours):
        i = next(ids)
        tags.append(pm.tag(32, styled_shape(i, fills, lines, contours)))
        return i

    def sprite(frames):
        i = next(ids)
        tags.append(_sprite(i, frames))
        return i
    stop = pm.tag(12, b'\x07\0')
    first, second, close, width, size = MAIN_LEAD
    line = shape([LINE + (230,)], [], [(_twips([(0, -width / 2), (1, -width / 2), (1, width / 2), (0, width / 2)]), 1, 0, 0)])
    dot = shape([WHEEL_WHITE + (255,)], [], [(_twips(_circle(2.6, 16)), 1, 0, 0)])
    arm, w = size * 0.55, 1.8
    corners = []
    for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        cx_, cy_ = -sx * size, -sy * size
        corners.append((_twips([(cx_, cy_), (cx_ + sx * arm, cy_), (cx_ + sx * arm, cy_ + sy * w), (cx_ + sx * w, cy_ + sy * w),
                                (cx_ + sx * w, cy_ + sy * arm), (cx_, cy_ + sy * arm)]), 1, 0, 0))
    brackets = shape([WHEEL_WHITE + (255,)], [], corners)
    ring = shape([WHEEL_WHITE + (255,)], [], [(_twips(_circle(size * 0.9, 40)), 1, 0, 0), (_twips(_circle(size * 0.9 - 1.4, 40)), 0, 1, 0)])
    beat = MAIN_SIGHT_PULSE
    sight = sprite([[_place(1, ring, _scaled(0.6), cx=((256, 256, 256, 220), None)), _place(2, brackets), _place(3, dot)]] +
                   [[_place(1, None, _scaled(0.6 + 1.2 * f / beat), cx=((256, 256, 256, round(220 * (1 - f / beat) ** 2)), None), move=True)]
                    for f in range(1, beat)])
    leads = []
    left, top, step = MAIN_LIST
    for row in range(rows):
        tx, ty = MAIN_SITES[min(row, len(MAIN_SITES) - 1)]
        x0, y0 = MAIN_PICK[1], top + row * step + (MAIN_PICK[2] + MAIN_PICK[3]) / 2      # the plate's right edge, its middle
        ex = MAIN_ELBOW
        dx, dy = tx - ex, ty - y0
        dist = math.hypot(dx, dy)
        degrees = math.degrees(math.atan2(dy, dx))
        reach = max(0.0, dist - size * 1.05)               # the line stops at the sight's edge
        frames = []
        for f in range(first + second + close + 1):
            tags_ = []
            a1 = _ease(min(1.0, (f + 1) / first))
            tags_.append(_place(1, line if f == 0 else None, _stretched(max(0.01, (ex - x0) * a1), 0, x0, y0), move=f > 0))
            if f == 0:
                tags_.append(_place(3, dot, _scaled(1, x0, y0)))
            if f >= first:
                a2 = _ease(min(1.0, (f - first + 1) / second))
                tags_.append(_place(2, line if f == first else None, _stretched(max(0.01, reach * a2), degrees, ex, y0), move=f > first))
            if f >= first + second - 2:
                g = min(1.0, (f - first - second + 3) / close)
                e = _ease(g)
                tags_.append(_place(4, sight if f == first + second - 2 else None, _turning(2.4 - 1.4 * e, 45 * (1 - e), tx, ty),
                                    cx=((256, 256, 256, round(256 * min(1.0, g * 1.6))), None), move=f > first + second - 2))
            frames.append(tags_)
        frames[-1].append(stop)
        leads.append(sprite(frames))
    lead = next(ids)
    body = [[stop]]
    for row, s_ in enumerate(leads):
        body.append(([pm.tag(28, struct.pack('<H', 1))] if row else []) + [_place(1, s_)])
    tags.append(_sprite(lead, body))
    return b''.join(tags), lead


def patch_main_menu(data, map_movie=None):
    """protomainmenu.gfx as the alpha's (see above); raises ValueError when the movie is not laid
    out as the game's. `map_movie`: protomap.gfx, for the city's streets in the star's window."""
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
    # the screen's title: not shown
    for _ in range(4):
        try:
            data = pm.replace_push(data, lambda a: pm.is_push(a, MAIN_TITLE), lambda v: ['' if x == MAIN_TITLE else x for x in v], 'the title')
        except ValueError:
            break
    # the star and the chosen row's plate: defined, and placed before the first frame is shown
    first = max(pb._char_ids(data)) + 1
    star_tags, star = city_tags(first, map_streets(map_movie))
    buttons = [(b, row) for row, names in enumerate(MAIN_ROWS) for b in names]
    pick_tags, pick = picker_tags(star + 1, [b for b, _ in buttons], [row for _, row in buttons])
    lead_tags_, lead = lead_tags(pick + 1, len(MAIN_ROWS))
    pick_tags += lead_tags_
    cx, cy = MAIN_CITY[:2]
    places = (_place(MAIN_FREE[1], star, _scaled(1, cx, cy)) + _place(MAIN_FREE[0], pick, _scaled(1, 0, 0), name=b'mcAlphaPick')
              + _place(MAIN_FREE[2], lead, name=MAIN_LEAD_NAME.encode()))
    start = pm.movie_start(data)
    for code, head, body, end in pm.tags(data, start, len(data)):
        if code == 1:
            return pm.with_length(bytes(data[:head]) + star_tags + pick_tags + places + bytes(data[head:]))
    raise ValueError('a main menu without a frame')


def has_main_menu(data):
    """Whether a main menu movie has the alpha's layout: the plate lies on its main timeline."""
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code in (26, 70) and pb._parse_place(data, body, code, end)['depth'] == MAIN_FREE[0]:
            return True
    return False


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


# ---- the pause menu's list
#
# The game's pause list is a column on the left: a GENTEK plate, five buttons and four more, each
# a dark box with its name in dark gold, the chosen one lit by a soft blob that swells and
# fades; two pairs of faint dashes close the two groups. The alpha's is in the hand of its power
# wheel: every button on a dark plate with a pale edge, its name in bone; the chosen one on a
# white plate, its name dark; one not to be had dim. (b97 had the names bare between lines, the
# chosen one on a see-through plate: "not very good"; this one was picked from three drawn.)
#
# Each button has a box of its own behind it in the list (mcBk0 to mcBk8: one sprite, with the
# button's own states, which the game's script turns with the button): the box's two pictures
# give way there to the two plates, whole and still. The blob, the name's blurred shadow and the
# dashes are not shown; the names stand a little in from the plates' left edge.
PAUSE = 'protoingamepause.gfx'
PAUSE_BOXES = ('protoingamepause__I47.dds', 'protoingamepause__I4A.dds')
PAUSE_GLOW = 'protoingamepause__I3A.dds'
PAUSE_DASH = 'protoingamepause__I50.dds'
PAUSE_PLATE = (-69.3, -17.0, 80.7, 17.0)    # a button's plate, from its box's own origin: the column across, 34 of the rows' 38.7 high
PAUSE_EDGE = (1.2, 150)                     # the pale edge: its width and alpha
PAUSE_INSET = 6.0                           # the names, moved in from the plate's left edge
PAUSE_DARK = (20, 19, 18)                   # the plates' dark and the chosen name's (the marks' dark: MARK_DARK, below)
PAUSE_NAMES = {'unhighlight': LINE, 'highlight': PAUSE_DARK, 'highlighted': PAUSE_DARK, 'disabled': (110, 107, 98)}


def _pause_boxes(data):
    """(the sprite of the boxes behind the list's buttons, its first place's depth), or None."""
    overlay = pb.exports(data).get('PauseOverlay')
    box = next((f.get('char') for f in pb._places(data, overlay) or [] if f.get('name') == b'mcBk0'), None) if overlay is not None else None
    inside = pb._places(data, box) or [] if box is not None else []
    first = next((f for f in inside if 'char' in f and not f['move']), None)
    return (box, first['depth']) if first else None


def has_pause(data):
    """Whether a pause menu has the alpha's list: its buttons' boxes hold the plates."""
    found = _pause_boxes(data)
    if not found:
        return False
    first = next(f for f in pb._places(data, found[0]) if 'char' in f and not f['move'])
    return any(shape_tag(data, f.get('char', -1)) and shape_polygon(data[shape_tag(data, f['char'])[1]:shape_tag(data, f['char'])[2]])
               for f in pb._places(data, first['char']) or [])


def patch_pause(data):
    """protoingamepause.gfx with the alpha's list (see above); unchanged when the movie is not
    laid out as the game's."""
    ids = pb.image_ids(data)
    named = pb.exports(data)
    overlay, button = named.get('PauseOverlay'), named.get('PauseButton')
    found = _pause_boxes(data)
    glows = pb._shapes_with(data, ids[PAUSE_GLOW]) if PAUSE_GLOW in ids else []
    boxes = {name: {owner for shape in pb._shapes_with(data, ids[name]) for owner in pb._owners(data, shape)} if name in ids else set()
             for name in PAUSE_BOXES}
    if overlay is None or button is None or not found or len(glows) != 1 or has_pause(data):
        return data
    box, depth = found
    # the two pictures' sprites as the box places them: the plain one and the chosen one
    placed = [f['char'] for f in pb._places(data, box) if f['depth'] == depth and 'char' in f and not f['move']]
    kinds = {}
    for char in set(placed):
        inside = {g.get('char') for g in pb._places(data, char) or []} | {char}
        kinds[char] = 'chosen' if inside & boxes[PAUSE_BOXES[1]] or char in boxes[PAUSE_BOXES[1]] else \
            'plain' if inside & boxes[PAUSE_BOXES[0]] or char in boxes[PAUSE_BOXES[0]] else None
    if len(placed) < 2 or None in kinds.values() or set(kinds.values()) != {'plain', 'chosen'}:
        return data

    def unseen(chars):
        def f(place):
            if place.get('char') not in chars:
                return False
            mul = (place.get('cx') or (None, None))[0] or (256, 256, 256, 256)
            place['cx'] = ((mul[0], mul[1], mul[2], 0), (place.get('cx') or (None, None))[1])
            return True
        return f
    # the blob, wherever it is shown (faint under a plain button, and swelling under the chosen
    # one: there every step of its swelling too, where the place holds nothing but the blob)
    for holder in pb._owners(data, glows[0]):
        for owner in pb._owners(data, holder):
            inside = pb._places(data, owner) or []
            held = {f['depth'] for f in inside if f.get('char') == holder}
            alone = {d for d in held if all(f.get('char') == holder for f in inside if f['depth'] == d and 'char' in f and not f['move'])}

            def gone(place, holder=holder, alone=alone):
                if place.get('char') != holder and not (place['move'] and place['depth'] in alone):
                    return False
                mul = (place.get('cx') or (None, None))[0] or (256, 256, 256, 256)
                place['cx'] = ((mul[0], mul[1], mul[2], 0), (place.get('cx') or (None, None))[1])
                return True
            data = pb.edit_places(data, owner, gone)
    # the game's dashes under the groups
    dashes = {owner for shape in (pb._shapes_with(data, ids[PAUSE_DASH]) if PAUSE_DASH in ids else ()) for owner in pb._owners(data, shape)}
    if dashes:
        data = pb.edit_places(data, overlay, unseen(dashes))
    # a white square and the two plates: the movie's own, before the box's sprite
    square = max(pb._char_ids(data)) + 1
    plain, chosen = square + 1, square + 2
    show, end = pm.tag(1, b''), pm.tag(0, b'')

    def laid(at, x0, y0, x1, y1, tint):
        return pm.tag(26, pb._build_place({'move': 0, 'depth': at, 'char': square, 'cx': tint,
                                           'matrix': (round((x1 - x0) * 65536), round((y1 - y0) * 65536), 0, 0, round(x0 * 20), round(y0 * 20))}))
    x0, y0, x1, y1 = PAUSE_PLATE
    wide, edge = PAUSE_EDGE[0], _tint(LINE, PAUSE_EDGE[1])
    dark = laid(1, x0, y0, x1, y1, _tint(PAUSE_DARK, 256)) + laid(2, x0, y0, x1, y0 + wide, edge) + laid(3, x0, y1 - wide, x1, y1, edge) \
        + laid(4, x0, y0 + wide, x0 + wide, y1 - wide, edge) + laid(5, x1 - wide, y0 + wide, x1, y1 - wide, edge)
    white = laid(1, x0, y0, x1, y1, _tint(WHEEL_WHITE, 256))
    tags = pm.tag(2, polygon_shape(square, [(0, 0), (20, 0), (20, 20), (0, 20)])) \
        + pm.tag(39, struct.pack('<HH', plain, 1) + dark + show + end) + pm.tag(39, struct.pack('<HH', chosen, 1) + white + show + end)
    made = pb._define_at(data, box, tags)
    if made is data:
        return data
    data = made

    def plated(f):                                  # the box's pictures, their tints and fades: the plates, whole and still
        if f['depth'] != depth:
            return False
        if 'char' in f and not f['move']:
            f['char'] = chosen if kinds[f['char']] == 'chosen' else plain
        if 'matrix' in f or not f['move']:
            f['matrix'] = (65536, 65536, 0, 0, 0, 0)
        if 'cx' in f:
            f['cx'] = ((256, 256, 256, 256), None)
        return True
    data = pb.edit_places(data, box, plated)
    # the names: in from the plate's edge, without their blurred shadow, in the colour of their state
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
    blurred = {f['depth'] for f in pb._places(data, button) or [] if f.get('name') == b'mcTextBlur'}

    def names(f):
        if f.get('name') == b'txtLabel' and 'matrix' in f:
            sx, sy, r0, r1, tx, ty = f['matrix']
            f['matrix'] = (sx, sy, r0, r1, tx + round(PAUSE_INSET * 20), ty)
            return True
        if f['depth'] in blurred:
            mul = (f.get('cx') or (None, None))[0] or (256, 256, 256, 256)
            f['cx'] = ((mul[0], mul[1], mul[2], 0), (f.get('cx') or (None, None))[1])
            return True
        return False
    data = pb.edit_places(data, button, names)
    for char, colour in colours.items():
        data = _text_colour(data, char, colour)
    return data


# The pause's map, in the minimap's hand: the game draws the streets olive on black with red and
# blue lights over the two sides' ground. Here the streets are grey bands with the HUD's pale
# edge, the park a dark field, the two grounds flat films (the infected's a dull gold, the
# military's a steel blue: neither a red or an orange, which the menus' picture sets anew), and
# the districts' names white with a dark rim. The streets are not white as the minimap's: the
# map's pointer and every mark on it are pale, and are lost on white.
MAP = 'protomap.gfx'
MAP_STREETS = (132, 129, 118)
MAP_PARK = (44, 43, 40)
MAP_FILLS = {(46, 41, 31): MAP_STREETS, (34, 30, 24): MAP_PARK}    # the game's fills: the streets and bridges, the park
MAP_EDGES = {(112, 101, 71): LINE}                                 # the game's line along the streets
MAP_ZONES = {b'mcInfectedLayer': ((186, 164, 60), 141), b'mcMilitaryLayer': ((70, 82, 100), 154)}   # a ground's colour, its alpha of 256
MAP_NAMES = WHEEL_WHITE
MAP_RIM = (3.0, 10.0)       # the names' dark rim: the glow's blur and its strength (the game's: 2, 1)


def shape_styles(data, shape_id):
    """([(offset, (r, g, b, a))] of the fills, the same of the lines) of a DefineShape4 with solid
    styles only, every set of styles in it; None for any other shape."""
    found = shape_tag(data, shape_id)
    if not found or found[0] != 83:
        return None
    fills, lines = [], []

    def styles(p):
        for kind in (fills, lines):
            n = data[p]
            p += 1
            if n == 0xff:
                n = struct.unpack_from('<H', data, p)[0]
                p += 2
            for _ in range(n):
                if kind is fills:
                    if data[p] != 0:
                        raise ValueError('a fill that is not a colour')
                    p += 1
                else:
                    flags = struct.unpack_from('>H', data, p + 2)[0]
                    if flags & 0x0800:
                        raise ValueError('a line with a fill')
                    p += 6 if (flags >> 12) & 3 == 2 else 4
                kind.append((p, tuple(data[p:p + 4])))
                p += 4
        return p
    try:
        r = pb._BitReader(data, found[1] + 2)
        for _ in range(2):                                  # the shape's bounds, its edges' bounds
            n = r.u(5)
            r.u(4 * n)
            r = pb._BitReader(data, r.end())
        r = pb._BitReader(data, styles(r.end() + 1))
        fill_bits, line_bits = r.u(4), r.u(4)
        while r.end() <= found[2]:
            if r.u(1):
                if r.u(1):                                  # a straight edge
                    n = r.u(4) + 2
                    r.u(2 * n if r.u(1) else n + 1)
                else:                                       # a curved one
                    r.u(4 * (r.u(4) + 2))
                continue
            flags = r.u(5)
            if flags == 0:
                return fills, lines
            if flags & 1:
                r.u(2 * r.u(5))
            r.u(fill_bits * bool(flags & 2) + fill_bits * bool(flags & 4) + line_bits * bool(flags & 8))
            if flags & 16:
                r = pb._BitReader(data, styles(r.end()))
                fill_bits, line_bits = r.u(4), r.u(4)
    except (ValueError, IndexError, struct.error):
        pass
    return None


def _map_parts(data):
    """(the map's sprite, {shape: its styles} of the shapes it places), or None."""
    owner = pb._sprite_placing(data, b'mcMap')
    placed = pb._places(data, owner) or [] if owner is not None else []
    if not all(any(f.get('name') == name for f in placed) for name in MAP_ZONES):
        return None
    shapes = {}
    for f in placed:
        found = shape_styles(data, f['char']) if 'char' in f else None
        if found:
            shapes[f['char']] = found
    return owner, shapes


def has_map(data):
    """Whether a map is the alpha's: its streets are in the mod's grey."""
    found = _map_parts(data)
    return bool(found) and any(colour[:3] == MAP_STREETS for fills, _ in found[1].values() for _, colour in fills)


def patch_map(data):
    """protomap.gfx with the alpha's map (see above); unchanged when the movie is not laid out
    as the game's."""
    found = _map_parts(data)
    if not found or has_map(data):
        return data
    owner, shapes = found
    if not any(colour[:3] in MAP_FILLS for fills, _ in shapes.values() for _, colour in fills):
        return data
    out = bytearray(data)
    for fills, lines in shapes.values():                    # the colours where they are: nothing moves
        for group, colours in ((fills, MAP_FILLS), (lines, MAP_EDGES)):
            for offset, colour in group:
                if colour[:3] in colours:
                    out[offset:offset + 3] = bytes(colours[colour[:3]])
    data = bytes(out)

    def grounds(f):                                         # a film over the map, not a light added to it
        if f['move'] or f.get('name') not in MAP_ZONES:
            return False
        colour, alpha = MAP_ZONES[f['name']]
        f['cx'] = ((0, 0, 0, alpha), (*colour, 0))
        if f.get('flags3') == 2 and len(f.get('rest') or b'') == 1:
            f['rest'] = b'\x01'                             # (the blend alone follows: the plain one for the adding one)
        return True
    data = pb.edit_places(data, owner, grounds)
    districts = pb._sprite_placing(data, b'mcDistricts')
    names = {f['char'] for f in pb._places(data, districts) or [] if 'char' in f} if districts is not None else set()

    def rimmed(f):                                          # the game's own glow about a name, wider and solid
        rest = f.get('rest') or b''
        if f.get('flags3', 0) != 1 or len(rest) != 17 or rest[:2] != b'\x01\x02':
            return False
        f['rest'] = rest[:2] + bytes((0, 0, 0, 255)) + struct.pack('<ii', *(round(MAP_RIM[0] * 65536),) * 2) \
            + struct.pack('<H', round(MAP_RIM[1] * 256)) + rest[16:]
        return True
    if names:
        data = pb.edit_places(data, districts, rimmed)
        for char in sorted(names):
            data = _text_colour(data, char, MAP_NAMES)
    return data


# The upgrades' list (the pause's shop of powers), on the pause list's plates. The game's rows
# are a see-through black bar each with the upgrade's name in dim brown, a bought one's in
# orange, the chosen row's bar red and swelling; a section's header is a white bar in a red
# frame with its name in red: under the menus' picture, which makes red bone, a name not to be
# read. Here every row is a dark plate with a pale edge, its name in bone, a bought one's in
# the HUD's gold; the chosen row a white plate, its name dark; a header a dark plate between two
# pale lines, as the objectives', its name white. The texts' red glow is not shown.
#
# A row is one sprite (protoupgradeentry2) with a frame for each state, its bar at one depth
# all through: placed for the plain row, recoloured for the chosen one, taken away and placed
# anew for the header, moved back for the bought one.
SHOP = 'protopowerpurchase.gfx'
SHOP_ROW = b'protoupgradeentry2'
SHOP_EDGE = PAUSE_EDGE                      # a row's pale edge
SHOP_HEADER = (196, 1.4, 240)               # a header: how dark of 256, its lines' width and alpha
SHOP_NAMES = {'unhighlight': LINE, 'highlight': PAUSE_DARK, 'header': WHEEL_WHITE, 'purchased': REST_GOLD, 'new': LINE}
SHOP_PLATES = {'unhighlight': 'plain', 'highlight': 'chosen', 'header': 'header', 'purchased': 'plain', 'new': 'plain'}
SHOP_TEXTS = (b'upgradeTxt', b'smallCostTxt', b'costTxt')    # a row's name, and its cost (two fields)
SHOP_INSET = 6.0                            # the costs, moved in from the plate's right edge


def _shop_row(data):
    """What a shop's row is made of: (its sprite, the bar's depth, {state: the bar's box in the
    row's units (x0, y0, x1, y1)}, the bar's sprite), or None."""
    row = pb.exports(data).get(SHOP_ROW.decode())
    if row is None:
        return None
    labels = pb._sprite_frames(data, row)[1]
    if not all(name in labels for name in ('unhighlight', 'highlight', 'header', 'purchased')):
        return None
    frames = _timeline(data, row)
    first = min((f for f in frames[labels['unhighlight']] if 'char' in f and not f['move']), key=lambda f: f['depth'], default=None)
    if not first or 'matrix' not in first:
        return None
    inside = [f for f in pb._places(data, first['char']) or [] if 'char' in f]
    bounds = shape_bounds(data, inside[0]['char']) if len(inside) == 1 else None
    if not bounds:
        return None
    boxes = {}
    for name in ('unhighlight', 'header'):
        f = next((f for f in frames[labels[name]] if f['depth'] == first['depth'] and f.get('char') == first['char'] and 'matrix' in f), None)
        if not f or f['matrix'][2] or f['matrix'][3]:
            return None
        sx, sy, _, _, tx, ty = f['matrix']
        boxes[name] = (tx / 20 + sx / 65536 * bounds[0], ty / 20 + sy / 65536 * bounds[2],
                       tx / 20 + sx / 65536 * bounds[1], ty / 20 + sy / 65536 * bounds[3])
    return row, first['depth'], boxes, first['char']


def has_shop(data):
    """Whether a shop's rows are the alpha's: the plain row's bar is a plate of the mod's."""
    row = pb.exports(data).get(SHOP_ROW.decode())
    labels = pb._sprite_frames(data, row)[1] if row is not None else {}
    if 'unhighlight' not in labels:
        return False
    first = min((f for f in _timeline(data, row)[labels['unhighlight']] if 'char' in f and not f['move']), key=lambda f: f['depth'], default=None)
    return bool(first) and any(shape_tag(data, f.get('char', -1)) and shape_polygon(data[shape_tag(data, f['char'])[1]:shape_tag(data, f['char'])[2]])
                               for f in pb._places(data, first['char']) or [])


def patch_shop(data):
    """protopowerpurchase.gfx with the alpha's rows (see above); unchanged when the movie is
    not laid out as the game's."""
    found = _shop_row(data)
    if not found or has_shop(data):
        return data
    row, depth, boxes, bar = found
    # every place of the row in the order of its tags: the state it is in
    states, texts, state = [], {}, None
    for code, _, body, tag_end in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 39 and struct.unpack_from('<H', data, body)[0] == row:
            for c2, _, b2, e2 in pm.tags(data, body + 4, tag_end):
                if c2 == 43:
                    state = data[b2:data.index(b'\0', b2)].decode('latin-1')
                elif c2 in (26, 70):
                    states.append(state)
                    f = pb._parse_place(data, b2, c2, e2)
                    if 'char' in f and state in SHOP_NAMES:
                        if f.get('name') in SHOP_TEXTS:
                            texts[f['char']] = SHOP_NAMES[state]
                        for g in pb._places(data, f['char']) or [] if f.get('name') else []:    # (the blinking name of a new one)
                            if g.get('name') in SHOP_TEXTS and 'char' in g:
                                texts.setdefault(g['char'], SHOP_NAMES['new'])
    swelling = {f['char'] for f in pb._places(data, row) or []
                if 'char' in f and f['char'] != bar and bar in {g.get('char') for g in pb._places(data, f['char']) or []}}
    # a white square and the three plates: the movie's own, before the row's sprite
    square = max(pb._char_ids(data)) + 1
    plates = {'plain': square + 1, 'chosen': square + 2, 'header': square + 3}
    show, end = pm.tag(1, b''), pm.tag(0, b'')

    def laid(at, x0, y0, x1, y1, tint):
        return pm.tag(26, pb._build_place({'move': 0, 'depth': at, 'char': square, 'cx': tint,
                                           'matrix': (round((x1 - x0) * 65536), round((y1 - y0) * 65536), 0, 0, round(x0 * 20), round(y0 * 20))}))
    x0, y0, x1, y1 = boxes['unhighlight']
    wide, edge = SHOP_EDGE[0], _tint(LINE, SHOP_EDGE[1])
    plain = laid(1, x0, y0, x1, y1, _tint(PAUSE_DARK, 256)) + laid(2, x0, y0, x1, y0 + wide, edge) + laid(3, x0, y1 - wide, x1, y1, edge) \
        + laid(4, x0, y0 + wide, x0 + wide, y1 - wide, edge) + laid(5, x1 - wide, y0 + wide, x1, y1 - wide, edge)
    chosen = laid(1, x0, y0, x1, y1, _tint(WHEEL_WHITE, 256))
    hx0, hy0, hx1, hy1 = boxes['header']
    dark, wide, alpha = SHOP_HEADER
    header = laid(1, hx0, hy0, hx1, hy1, _tint(PAUSE_DARK, dark)) + laid(2, hx0, hy0, hx1, hy0 + wide, _tint(LINE, alpha)) \
        + laid(3, hx0, hy1 - wide, hx1, hy1, _tint(LINE, alpha))
    tags = pm.tag(2, polygon_shape(square, [(0, 0), (20, 0), (20, 20), (0, 20)]))
    for name, body in (('plain', plain), ('chosen', chosen), ('header', header)):
        tags += pm.tag(39, struct.pack('<HH', plates[name], 1) + body + show + end)
    made = pb._define_at(data, row, tags)
    if made is data:
        return data
    data = made
    at = iter(states)

    def costs(f):                                           # a cost a little in from the plate's right edge
        if f.get('name') not in SHOP_TEXTS[1:] or 'matrix' not in f:
            return False
        sx, sy, r0, r1, tx, ty = f['matrix']
        f['matrix'] = (sx, sy, r0, r1, tx - round(SHOP_INSET * 20), ty)
        return True

    def plated(f):
        state = next(at)
        if f.get('char') in swelling:                       # the chosen row's swelling red: not shown
            f['cx'] = ((256, 256, 256, 0), None)
            return True
        if f.get('name') in SHOP_TEXTS:
            rest, changed = f.get('rest') or b'', False
            if f.get('flags3') == 1 and len(rest) == 17 and rest[:2] == b'\x01\x02':
                f['rest'], changed = rest[:5] + b'\0' + rest[6:], True      # a text's red glow: there, and not seen
            return costs(f) or changed
        if f['depth'] != depth or state not in SHOP_PLATES or not ('char' in f or f['move']):
            return False
        f['char'] = plates[SHOP_PLATES[state]]              # (a move with a character puts it in the old one's place)
        f['matrix'] = (65536, 65536, 0, 0, 0, 0)
        f['cx'] = ((256, 256, 256, 256), None)
        return True
    data = pb.edit_places(data, row, plated)
    # the header's red frame over its bar
    frames = {f['char'] for f in _timeline(data, row)[pb._sprite_frames(data, row)[1]['header']]
              if 'char' in f and f['depth'] != depth and (shape_styles(data, next((g['char'] for g in pb._places(data, f['char']) or [] if 'char' in g), -1)) or ((), ()))[1]}

    def unframed(f):
        if f.get('char') not in frames:
            return False
        f['cx'] = ((256, 256, 256, 0), None)
        return True
    if frames:
        data = pb.edit_places(data, row, unframed)
    for inner in sorted({f['char'] for f in pb._places(data, row) or [] if 'char' in f and f.get('name') and f.get('name') not in SHOP_TEXTS}):
        if any(g.get('name') in SHOP_TEXTS[1:] for g in pb._places(data, inner) or []):
            data = pb.edit_places(data, inner, costs)
    for char, colour in sorted(texts.items()):
        data = _text_colour(data, char, colour)
    return data


# The pause's other lists, the events' and the statistics', on the same plates. A row there is a
# sprite too (evententry: plain, chosen, not to be had; statentry: one state), its bar a dark
# picture under a mask, red and swelling when chosen, the texts orange with a red glow. The
# plates are the upgrades': 30 high in rows 40 apart, as wide as the game's bar.
LISTS = {'protoevents.gfx': (b'evententry', (b'txtEventName', b'txtScore', b'txtAward'), (b'txtScore', b'txtAward')),
         'protostatistics.gfx': (b'statentry', (b'txtStatName', b'txtResult'), (b'txtResult',))}    # a row, its texts, those at its right
LIST_HIGH = 30.0
LIST_NAMES = {None: LINE, 'unhighlight': LINE, 'highlight': PAUSE_DARK, 'unavailable': PAUSE_NAMES['disabled']}


def _list_bar(data, export):
    """(a list's row sprite, the place of its bar: the lowest thing of its first frame that is
    neither a mask nor named nor a text), or None."""
    row = pb.exports(data).get(export.decode())
    if row is None:
        return None
    texts = {struct.unpack_from('<H', data, body)[0] for code, _, body, _ in pm.tags(data, pm.movie_start(data), len(data)) if code == 37}
    bar = min((f for f in _timeline(data, row)[0] if 'char' in f and not f['move'] and 'clip' not in f and 'name' not in f
               and 'matrix' in f and f['char'] not in texts), key=lambda f: f['depth'], default=None)
    return (row, bar) if bar else None


def _list_row(data, export):
    """(a list's row sprite, its bar's depth, the plate's box in the row's units: as wide as the
    game's bar and inside the mask over it, LIST_HIGH high about the bar's middle), or None."""
    found = _list_bar(data, export)
    if not found or found[1]['matrix'][2] or found[1]['matrix'][3]:
        return None
    row, bar = found
    inside = [f for f in pb._places(data, bar['char']) or [] if 'char' in f]
    bounds = shape_bounds(data, inside[0]['char'] if len(inside) == 1 else bar['char'])
    if not bounds:
        return None
    sx, sy, _, _, tx, ty = bar['matrix']
    middle = round(ty / 20 + sy / 65536 * (bounds[2] + bounds[3]) / 2)
    x0, x1 = tx / 20 + sx / 65536 * bounds[0], tx / 20 + sx / 65536 * bounds[1]
    for f in _timeline(data, row)[0]:
        if 'clip' in f and 'char' in f and f['depth'] < bar['depth'] <= f['clip']:
            mask, (msx, _, _, _, mtx, _) = shape_bounds(data, f['char']), f.get('matrix') or (65536, 65536, 0, 0, 0, 0)
            if mask:
                x0, x1 = max(x0, mtx / 20 + msx / 65536 * mask[0]), min(x1, mtx / 20 + msx / 65536 * mask[1])
    return row, bar['depth'], (x0, middle - LIST_HIGH / 2, x1, middle + LIST_HIGH / 2)


def has_rows(data, export):
    """Whether a list's rows are the alpha's: the bar is a plate of the mod's."""
    found = _list_bar(data, export)
    return bool(found) and any(shape_tag(data, f.get('char', -1)) and shape_polygon(data[shape_tag(data, f['char'])[1]:shape_tag(data, f['char'])[2]])
                               for f in pb._places(data, found[1]['char']) or [])


def patch_rows(data, export, names, right):
    """A list's movie with its rows on the alpha's plates (see above): `export` the row's sprite,
    `names` its texts, `right` those that end at its right edge; unchanged when the row is not
    laid out as the game's."""
    found = _list_row(data, export)
    if not found or has_rows(data, export):
        return data
    row, depth, (x0, y0, x1, y1) = found
    first = {f['char'] for f in _timeline(data, row)[0] if 'char' in f}
    states, texts, swelling, state = [], {}, set(), None
    for code, _, body, tag_end in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 39 and struct.unpack_from('<H', data, body)[0] == row:
            for c2, _, b2, e2 in pm.tags(data, body + 4, tag_end):
                if c2 == 43:
                    state = data[b2:data.index(b'\0', b2)].decode('latin-1')
                elif c2 in (26, 70):
                    states.append(state)
                    f = pb._parse_place(data, b2, c2, e2)
                    if f.get('name') in names and 'char' in f and state in LIST_NAMES:
                        texts[f['char']] = LIST_NAMES[state]
                    elif state == 'highlight' and 'char' in f and not f['move'] and 'name' not in f and 'clip' not in f \
                            and f['char'] not in first and pb._places(data, f['char']):
                        swelling.add(f['char'])                 # the chosen row's red, swelling: a sprite of its own
    square = max(pb._char_ids(data)) + 1
    plain, chosen = square + 1, square + 2
    show, end = pm.tag(1, b''), pm.tag(0, b'')

    def laid(at, x0, y0, x1, y1, tint):
        return pm.tag(26, pb._build_place({'move': 0, 'depth': at, 'char': square, 'cx': tint,
                                           'matrix': (round((x1 - x0) * 65536), round((y1 - y0) * 65536), 0, 0, round(x0 * 20), round(y0 * 20))}))
    wide, edge = SHOP_EDGE[0], _tint(LINE, SHOP_EDGE[1])
    dark = laid(1, x0, y0, x1, y1, _tint(PAUSE_DARK, 256)) + laid(2, x0, y0, x1, y0 + wide, edge) + laid(3, x0, y1 - wide, x1, y1, edge) \
        + laid(4, x0, y0 + wide, x0 + wide, y1 - wide, edge) + laid(5, x1 - wide, y0 + wide, x1, y1 - wide, edge)
    white = laid(1, x0, y0, x1, y1, _tint(WHEEL_WHITE, 256))
    tags = pm.tag(2, polygon_shape(square, [(0, 0), (20, 0), (20, 20), (0, 20)])) \
        + pm.tag(39, struct.pack('<HH', plain, 1) + dark + show + end) + pm.tag(39, struct.pack('<HH', chosen, 1) + white + show + end)
    made = pb._define_at(data, row, tags)
    if made is data:
        return data
    data = made
    at = iter(states)

    def plated(f):
        state = next(at)
        if f.get('char') in swelling:
            f['cx'] = ((256, 256, 256, 0), None)
            return True
        if f.get('name') in names:
            rest, changed = f.get('rest') or b'', False
            if f.get('flags3') == 1 and len(rest) == 17 and rest[:2] == b'\x01\x02':
                f['rest'], changed = rest[:5] + b'\0' + rest[6:], True      # a text's red glow: there, and not seen
            if 'matrix' in f:                               # in from the plate's edges: a name from the left, a result from the right
                sx, sy, r0, r1, tx, ty = f['matrix']
                f['matrix'], changed = (sx, sy, r0, r1, tx + round(SHOP_INSET * 20) * (-1 if f['name'] in right else 1), ty), True
            return changed
        if f['depth'] != depth or 'clip' in f or not ('char' in f or f['move']):
            return False
        f['char'] = chosen if state == 'highlight' else plain   # (a move with a character puts it in the old one's place)
        f['matrix'] = (65536, 65536, 0, 0, 0, 0)
        f['cx'] = ((256, 256, 256, 256), None)
        return True
    data = pb.edit_places(data, row, plated)
    for char, colour in sorted(texts.items()):
        data = _text_colour(data, char, colour)
    return data


# The windows beside those lists (an upgrade's description and the evolution points, an event's
# name and its map, the map's own windows): the game draws a thin red outline about each, added
# to the dark box under it at a third of its strength; under the menus' picture a faint gold
# frame. Here each lies between two pale lines, as the objectives' plate: the outline is not
# shown, a line runs along its top and one along its bottom; the red glow of the texts in the
# window is not shown either. Only a window's outline is taken: a sprite that holds nothing but
# a shape of red lines without a fill, placed faint, 150 to 400 wide and 30 or more high (not a
# row's frame, not the screen's own, not the small marks drawn the same way). The upgrade's
# description keeps no line: the game's hatched strip lies across where its top one would run,
# and the evolution points' window under it has the two of its own.
BOXES = ('protopowerpurchase.gfx', 'protoevents.gfx', 'protomap.gfx')
BOX_LINE = (1.4, 240)               # a line's width and alpha
BOX_WIDE, BOX_HIGH, BOX_FAINT = (150.0, 400.0), 30.0, 128
BOX_BARE = b'mcCoreUpgrade'        # a window that holds this (the upgrade's description) gets no lines


def _outline(data, sprite):
    """(the place of the outline a sprite holds and nothing else, its bounds), or None."""
    inside = [f for f in pb._places(data, sprite) or [] if 'char' in f]
    if len(inside) != 1 or inside[0]['move']:
        return None
    styles = shape_styles(data, inside[0]['char'])
    if not styles or styles[0] or not styles[1] or any(c[0] < 100 or c[1] or c[2] for _, c in styles[1]):
        return None
    bounds = shape_bounds(data, inside[0]['char'])
    return (inside[0], bounds) if bounds else None


def _boxes(data):
    """{an outline's sprite: (its inner place, its bounds, the scale down it is first placed
    with, whether it stays without lines)} of the windows' outlines, and the sprites that place
    them (None: the main timeline)."""
    found, holders, bare = {}, set(), set()

    def look(holder):
        if holder is not None and any(g.get('name') == BOX_BARE for g in pb._places(data, holder) or []):
            bare.add(holder)

        def f(place):
            cx = place.get('cx')
            alpha = cx[0][3] if cx and cx[0] else 256
            if place['move'] or 'char' not in place or 'matrix' not in place or not 0 < alpha <= BOX_FAINT:
                return False
            got = found.get(place['char']) or _outline(data, place['char'])
            if not got:
                return False
            sx, sy = abs(place['matrix'][0]) / 65536, abs(place['matrix'][1]) / 65536
            x0, x1, y0, y1 = got[1]
            if not BOX_WIDE[0] <= (x1 - x0) * sx <= BOX_WIDE[1] or (y1 - y0) * sy < BOX_HIGH or place['matrix'][2] or place['matrix'][3]:
                return False
            found.setdefault(place['char'], (got[0], got[1], sy, holder in bare))
            holders.add(holder)
            return False
        return f
    for code, _, body, _ in list(pm.tags(data, pm.movie_start(data), len(data))):
        if code == 39:
            sprite = struct.unpack_from('<H', data, body)[0]
            pb.edit_places(data, sprite, look(sprite))
    pb.edit_root_places(data, look(None))
    return found, holders


def has_boxes(data):
    """Whether a movie's windows are the alpha's: a sprite holds a hidden outline and nothing
    else, or that and the two lines."""
    for code, _, body, _ in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 39:
            inside = [f for f in pb._places(data, struct.unpack_from('<H', data, body)[0]) or [] if 'char' in f]
            styles = shape_styles(data, inside[0]['char']) if len(inside) in (1, 3) else None
            if styles and not styles[0] and styles[1] and inside[0].get('cx') and inside[0]['cx'][0] and inside[0]['cx'][0][3] == 0 and all(
                    shape_tag(data, f['char']) and shape_polygon(data[shape_tag(data, f['char'])[1]:shape_tag(data, f['char'])[2]]) for f in inside[1:]):
                return True
    return False


def patch_boxes(data):
    """A movie with its windows between two pale lines (see above); unchanged when it has no
    window's outline."""
    found, holders = _boxes(data)
    if not found:
        return data
    square = max(pb._char_ids(data)) + 1
    first = next(struct.unpack_from('<H', data, body)[0] for code, _, body, _ in pm.tags(data, pm.movie_start(data), len(data))
                 if code == 39 and struct.unpack_from('<H', data, body)[0] in found)
    made = pb._define_at(data, first, pm.tag(2, polygon_shape(square, [(0, 0), (20, 0), (20, 20), (0, 20)])))
    if made is data:
        return data
    data = made
    for sprite, (inner, (x0, x1, y0, y1), scale, bare) in sorted(found.items()):
        wide = BOX_LINE[0] / scale                          # (the window's place draws it this much larger or smaller)

        def hidden(f, depth=inner['depth']):
            if f['depth'] != depth:
                return False
            f['cx'] = ((256, 256, 256, 0), None)
            return True
        data = pb.edit_places(data, sprite, hidden)
        for n, top in enumerate(() if bare else (y0, y1 - wide)):
            data = pb.add_place(data, sprite, {'move': 0, 'depth': inner['depth'] + 1 + n, 'char': square, 'cx': _tint(LINE, BOX_LINE[1]),
                                               'matrix': (round((x1 - x0) * 65536), round(wide * 65536), 0, 0, round(x0 * 20), round(top * 20))})

    def plain(f):
        if f.get('char') in found and not f['move']:
            cx = f.get('cx')
            if cx and cx[0] and 0 < cx[0][3] <= BOX_FAINT:
                f['cx'] = ((256, 256, 256, 256), None)
                if f.get('flags3') == 2 and len(f.get('rest') or b'') == 1:
                    f['rest'] = b'\x01'                     # (the plain blend for the adding one)
                return True
            return False
        rest = f.get('rest') or b''
        if f.get('flags3') == 1 and len(rest) == 17 and rest[:2] == b'\x01\x02' and rest[2] and not rest[3] and not rest[4] and rest[5]:
            f['rest'] = rest[:5] + b'\0' + rest[6:]         # a text's red glow: there, and not seen
            return True
        return False
    for holder in sorted(holders, key=lambda h: -1 if h is None else h):
        data = pb.edit_root_places(data, plain) if holder is None else pb.edit_places(data, holder, plain)
    return data


EVENTS, STATISTICS = 'protoevents.gfx', 'protostatistics.gfx'
SCREENS = (MAP, SHOP, EVENTS, STATISTICS)       # the pause's screens the alpha makes over, beside its list


def patch_screen(name, data):
    """One of the pause's screens (SCREENS) as the alpha's: its map, its rows on plates, its
    windows between lines; a part that is not laid out as the game's stays the game's."""
    steps = [patch_map] if name == MAP else [patch_shop] if name == SHOP else \
        [lambda d: patch_rows(d, *LISTS[name])] if name in LISTS else []
    for step in steps + ([patch_boxes] if name in BOXES else []):
        try:
            data = step(data)
        except (ValueError, StopIteration, IndexError, KeyError, struct.error):
            pass
    return data




# ---- the rest of the menus: the rows and buttons every screen is made of
#
# The game's menus are made of a few controls of their own, in two movies every screen imports:
# protolist.gfx (a list's button, the options' toggle and slider, the controls' key row) and
# protocontrols.gfx (the menus' button, a popup's choice). Each has an UnHighlight and a Highlight
# frame; chosen, it lies on a red bar (a soft picture tinted red), a red swell runs over it and its
# texts glow red; the popup's choice has gold brackets at its ends, the menus' button its name in
# brackets ([NEW GAME]). Under the menus' picture the bar is a dull gold, the brackets bone.
# The alpha's is its main menu's chosen row in every list: a dark plate between two pale lines
# (the bar's own place and size), its name white; no swell, no glow, no brackets. Found by what
# the frames hold (a red-tinted picture as wide as a row in the Highlight frame), so another
# build's control stays the game's.
CONTROL_MOVIES = ('protolist.gfx', 'protocontrols.gfx')
ROW_PLATE = 225                     # the plate's dark, of 255
ROW_LINE = (1.4, 240)               # the pale lines: their width and alpha
ROW_WIDE = 150.0                    # a bar is at least this wide


def _red_tint(cx):
    """Whether a colour transform tints its picture red (its own colour off, red added)."""
    if not cx or not cx[1]:
        return False
    mul, add = cx
    return add[0] >= 100 and not add[1] and not add[2] and (mul is None or not any(mul[:3]) or True)


def _control_rows(data, sprite):
    """[(the state the frame is in, the place)] of a control's places, in order, and its labels."""
    rows, state, labels = [], None, []
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 39 and struct.unpack_from('<H', data, body)[0] == sprite:
            for c2, _, b2, e2 in pm.tags(data, body + 4, end):
                if c2 == 43:
                    state = data[b2:data.index(b'\0', b2)].decode('latin-1').lower()
                    labels.append(state)
                elif c2 in (26, 70):
                    rows.append((state, pb._parse_place(data, b2, c2, e2)))
            break
    return rows, labels


def _bar(data, rows):
    """(the place of a control's chosen bar, its box in the control's units), or None."""
    at, matrix = {}, {}
    for state, f in rows:
        if 'char' in f:
            at[f['depth']] = f['char']
        if 'matrix' in f:
            matrix[f['depth']] = f['matrix']
        if state != 'highlight' or not _red_tint(f.get('cx')) or f.get('name'):
            continue
        char = at.get(f['depth'])
        bounds = shape_bounds(data, char) if char is not None else None
        m = matrix.get(f['depth'])
        if not bounds or not m or m[2] or m[3]:
            continue
        sx, sy, _, _, tx, ty = m
        x0, x1 = sorted((tx / 20 + sx / 65536 * bounds[0], tx / 20 + sx / 65536 * bounds[1]))
        y0, y1 = sorted((ty / 20 + sy / 65536 * bounds[2], ty / 20 + sy / 65536 * bounds[3]))
        if x1 - x0 >= ROW_WIDE and 8 <= y1 - y0 <= 80:
            return f, (x0, y0, x1, y1)
    return None


def has_controls(data):
    """Whether a movie's controls are the alpha's: a chosen state lies on a plate of the mod's."""
    for code, _, body, _ in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 39:
            rows, labels = _control_rows(data, struct.unpack_from('<H', data, body)[0])
            for s, f in rows:
                found = shape_tag(data, f['char']) if s == 'highlight' and f.get('char') is not None else None
                if found and bytes(b'\0' + bytes(PAUSE_DARK + (ROW_PLATE,)) + b'\0' + bytes(LINE + (ROW_LINE[1],))) in data[found[1]:found[2]]:
                    return True
    return False


def _brackets_off(data):
    """protocontrols.gfx: the menus' button without the brackets about its chosen name (its class
    sets the label as "[" + name + "]")."""
    start = pm.movie_start(data)
    out, changed = bytearray(data[:start]), False
    for code, head, body, end in pm.tags(data, start, len(data)):
        if code == 59 and b'protobutton' in data[body:end]:
            base = body + 2
            chunk = data[base:end]
            while True:
                acts = pm.actions(chunk, 0, len(chunk), [])
                hit = next((a for a in acts if a[1] == 0x96 and isinstance(a[4], list)
                            and (a[4] == ['text', '[', 1, 'mLabel'] or a[4] == [']'])), None)
                if hit is None:
                    break
                values = list(hit[4])               # (the 1 is a register, `this`: kept as one)
                values[1 if values[0] == 'text' else 0] = ''
                chunk = pm.splice(chunk, acts, hit[0], hit[2] + hit[3], pm.push_bytes(*values))
                changed = True
            out += pm.tag(59, data[body:base] + chunk)
            continue
        out += data[head:end]
    return pm.with_length(bytes(out)) if changed else data


def patch_controls(data):
    """A movie with its controls' chosen state as the alpha's (see above); unchanged when it has
    none laid out as the game's."""
    controls = []
    for code, _, body, _ in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 39:
            sprite = struct.unpack_from('<H', data, body)[0]
            rows, labels = _control_rows(data, sprite)
            if 'highlight' in labels and 'unhighlight' in labels:
                found = _bar(data, rows)
                if found:
                    controls.append((sprite, found[0]['depth'], found[1]))
    if not controls:
        return data
    for sprite, depth, (x0, y0, x1, y1) in controls:
        plate = max(pb._char_ids(data)) + 1
        w = ROW_LINE[0]
        shape = pm.tag(32, styled_shape(plate, [PAUSE_DARK + (ROW_PLATE,), LINE + (ROW_LINE[1],)], [], [
            (_twips([(x0, y0), (x1, y0), (x1, y1), (x0, y1)]), 1, 0, 0),
            (_twips([(x0, y0), (x1, y0), (x1, y0 + w), (x0, y0 + w)]), 2, 0, 0),
            (_twips([(x0, y1 - w), (x1, y1 - w), (x1, y1), (x0, y1)]), 2, 0, 0)]))
        made = pb._define_at(data, sprite, shape)
        if made is data:
            continue
        data = made
        states = iter(state for state, _ in _control_rows(data, sprite)[0])
        known = {}

        def chosen(f, depth=depth, plate=plate):
            state = next(states)
            if 'char' in f:
                known[f['depth']] = f['char']
            if state != 'highlight':
                return False
            if f['depth'] == depth and _red_tint(f.get('cx')):
                f['char'] = plate                       # the bar: the plate in its place
                f['matrix'] = (65536, 65536, 0, 0, 0, 0)
                f['cx'] = ((256, 256, 256, 256), None)
                return True
            changed = False
            rest = f.get('rest') or b''
            if f.get('flags3') == 1 and len(rest) == 17 and rest[:2] == b'\x01\x02':
                f['rest'], changed = rest[:5] + b'\0' + rest[6:], True    # the red glow: there, and not seen
            char = f.get('char')
            if not f['move'] and char is not None and not f.get('name') and \
                    (f.get('cx') and f['cx'][1] or pb._sprite_frames(data, char)[0] > 1):
                f['cx'] = ((256, 256, 256, 0), None)    # the swell, the brackets: not shown
                changed = True
            return changed
        data = pb.edit_places(data, sprite, chosen)
    return data


# The pause screens' header (protoingamepause.gfx's protoheader, which every pause screen imports):
# the screen's category and the two beside it, each on a soft bronze picture with a red glow
# behind it and a blurred red copy of its name. The alpha's: each on a dark plate between two pale
# lines as its rows, no glow, no blur.
HEADER = b'protoheader'


def _sprite_box(data, char, matrix):
    """The box (x0, y0, x1, y1) of a shape, or of a sprite that holds one shape, through `matrix`."""
    shape, m = char, (65536, 65536, 0, 0, 0, 0)
    for _ in range(4):                                  # down sprites that hold one thing
        inner = [f for f in pb._places(data, shape) or [] if 'char' in f]
        if len(inner) != 1:
            break
        inner_m = inner[0].get('matrix') or (65536, 65536, 0, 0, 0, 0)
        if inner_m[2] or inner_m[3]:
            return None
        m = (m[0] * inner_m[0] // 65536, m[1] * inner_m[1] // 65536, 0, 0,
             m[4] + m[0] * inner_m[4] // 65536, m[5] + m[1] * inner_m[5] // 65536)
        shape = inner[0]['char']
    bounds = shape_bounds(data, shape)
    if not bounds or m[2] or m[3] or matrix[2] or matrix[3]:
        return None
    xs = [m[4] / 20 + m[0] / 65536 * x for x in bounds[:2]]
    ys = [m[5] / 20 + m[1] / 65536 * y for y in bounds[2:]]
    xs = [matrix[4] / 20 + matrix[0] / 65536 * x for x in xs]
    ys = [matrix[5] / 20 + matrix[1] / 65536 * y for y in ys]
    return min(xs), min(ys), max(xs), max(ys)


def has_header(data):
    """Whether the pause screens' header is the alpha's: its category holds a plate of the mod's."""
    header = pb.exports(data).get(HEADER.decode())
    tab = next((f.get('char') for f in pb._places(data, header) or [] if f.get('name') == b'mcCategoryMid'), None) if header is not None else None
    for f in pb._places(data, tab) or [] if tab is not None else []:
        found = shape_tag(data, f['char']) if f.get('char') is not None else None
        if found and bytes(b'\0' + bytes(PAUSE_DARK + (ROW_PLATE,)) + b'\0' + bytes(LINE + (ROW_LINE[1],))) in data[found[1]:found[2]]:
            return True
    return False


def patch_header(data):
    """protoingamepause.gfx with its header's categories on the alpha's plates (see above);
    unchanged when the header is not laid out as the game's."""
    header = pb.exports(data).get(HEADER.decode())
    tab = next((f.get('char') for f in pb._places(data, header) or [] if f.get('name') == b'mcCategoryMid'), None) if header is not None else None
    places = pb._places(data, tab) or [] if tab is not None else []
    first = next((f for f in places if not f['move'] and 'char' in f and 'matrix' in f and f['depth'] == min(g['depth'] for g in places)), None)
    if not first or not any(f.get('name') == b'txtLabel' for f in places):
        return data
    box = _sprite_box(data, first['char'], first['matrix'])
    if not box:
        return data
    x0, y0, x1, y1 = box
    x0, x1 = x0 + 3, x1 - 3                                   # (a little apart)
    y0, y1 = y0 + (y1 - y0) * 0.12, y1 - (y1 - y0) * 0.12     # (the picture's soft ends off)
    plate = max(pb._char_ids(data)) + 1
    w = ROW_LINE[0]
    shape = pm.tag(32, styled_shape(plate, [PAUSE_DARK + (ROW_PLATE,), LINE + (ROW_LINE[1],)], [], [
        (_twips([(x0, y0), (x1, y0), (x1, y1), (x0, y1)]), 1, 0, 0),
        (_twips([(x0, y0), (x1, y0), (x1, y0 + w), (x0, y0 + w)]), 2, 0, 0),
        (_twips([(x0, y1 - w), (x1, y1 - w), (x1, y1), (x0, y1)]), 2, 0, 0)]))
    made = pb._define_at(data, tab, shape)
    if made is data:
        return data
    data = made
    texts = {f['depth'] for f in places if f.get('name') == b'txtLabel'}
    lowest = first['depth']

    def plated(f):
        if f['depth'] == lowest:
            if not f['move']:
                f['char'] = plate
            f['matrix'] = (65536, 65536, 0, 0, 0, 0)
            f['cx'] = ((256, 256, 256, 256), None)
            return True
        if f['depth'] in texts:
            rest = f.get('rest') or b''
            if f.get('flags3') == 1 and len(rest) == 17 and rest[:2] == b'\x01\x02':
                f['rest'] = rest[:5] + b'\0' + rest[6:]
                return True
            return False
        if 'clip' in f:
            return False
        f['cx'] = ((256, 256, 256, 0), None)            # the blur and the glow: not shown
        return True
    return pb.edit_places(data, tab, plated)


# The main menu's other screens (Options and its screens, Extras, the difficulty, Load, the
# credits): their buttons are the main menu's (protoButton) in a list down the left, in the main
# menu's bracket of fine lines with its ruler, 103 to 108. The alpha's: the bracket not shown (as
# its main menu), the chosen button on the main menu's plate (a dark plate between two pale lines
# with the HUD's mark at its head), which goes to the button lit; the buttons' brackets are off
# (_brackets_off). The pause's screens (Video, Audio, Controller, Quit): the column of panels on
# the right (screens of figures and graphs, the game's decoration) not shown.
FRONT_SCREENS = ('protooptions.gfx', 'protovideooption.gfx', 'protoaudiooption.gfx', 'protocontrolleroption.gfx',
                 'protoextras.gfx', 'protoselectdifficulty.gfx', 'protosaveload.gfx', 'protocredits.gfx', 'protooptionsoverlay.gfx')
PAUSE_PANELS = ('protopausevideo.gfx', 'protopauseaudio.gfx', 'protopausecontroller.gfx', 'protoquit.gfx')
BRACKET = (1.0, 1.12, 162.3, 354.4)     # the bracket's place on every one of those screens
FRONT_PICK = (-38.0, 320.0)             # the plate's left and right from a button's text's left edge


def _bracket_depths(data):
    out = set()
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code in (26, 70):
            f = pb._parse_place(data, body, code, end)
            m = f.get('matrix')
            if 'char' in f and m and not m[2] and not m[3] and all(abs(a - b) < 0.02 for a, b in zip(
                    (m[0] / 65536, m[1] / 65536), BRACKET[:2])) and abs(m[4] / 20 - BRACKET[2]) < 1 and abs(m[5] / 20 - BRACKET[3]) < 1:
                out.add(f['depth'])
    return out


def unbracketed(data):
    """A screen of the main menu's without its bracket (every place at its depth faded out)."""
    depths = _bracket_depths(data)
    if not depths:
        return data

    def gone(f):
        if f['depth'] not in depths:
            return False
        f['cx'] = ((256, 256, 256, 0), None)
        return True
    return pb.edit_root_places(data, gone)


def _button_ids(data):
    """The ids the movie's protoButton has (imported, or its own)."""
    out = set()
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code in (57, 71):
            p = data.index(b'\0', body) + 1 + (2 if code == 71 else 0)
            n, p = struct.unpack_from('<H', data, p)[0], p + 2
            for _ in range(n):
                cid, z = struct.unpack_from('<H', data, p)[0], data.index(b'\0', p + 2)
                if data[p + 2:z] == b'protoButton':
                    out.add(cid)
                p = z + 1
    if 'protoButton' in pb.exports(data):
        out.add(pb.exports(data)['protoButton'])
    return out


def front_picker(first_id, buttons):
    """(the tags of the chosen button's plate, its sprite's id): the main menu's plate (picker_tags)
    for a list of protoButtons anywhere: it goes to the lit one's place, and is not shown while
    none is."""
    dx, dy = pb.MAIN_TEXT
    left, right = FRONT_PICK
    _, _, top, bottom = MAIN_PICK
    x0, x1, y0, y1 = dx + left, dx + right, dy + top, dy + bottom
    plate = first_id
    tags = [pm.tag(32, styled_shape(plate, [PAUSE_DARK + (225,), LINE + (240,), WHEEL_WHITE + (255,)], [], [
        (_twips([(x0, y0), (x1, y0), (x1, y1), (x0, y1)]), 1, 0, 0),
        (_twips([(x0, y0), (x1, y0), (x1, y0 + MAIN_LINE), (x0, y0 + MAIN_LINE)]), 2, 0, 0),
        (_twips([(x0, y1 - MAIN_LINE), (x1, y1 - MAIN_LINE), (x1, y1), (x0, y1)]), 2, 0, 0),
        ([(px + (x0 + 17) * 20, py + (y0 + y1) / 2 * 20) for px, py in _plate_points(7.5, 0.8)], 3, 0, 0)]))]
    a = pm.Asm()
    a.push('t', pm.UNDEF); a.op('SetVariable')
    for i, name in enumerate(buttons):
        a.push('_parent'); a.op('GetVariable'); a.push(name); a.op('GetMember')
        a.push('_currentframe'); a.op('GetMember'); a.push(2); a.op('Equals2', 'Not'); a.branch('If', f'skip{i}')
        a.push('t'); a.push('_parent'); a.op('GetVariable'); a.push(name); a.op('GetMember'); a.push('_y'); a.op('GetMember')
        a.op('SetVariable')
        a.push('this'); a.op('GetVariable'); a.push('_x')
        a.push('_parent'); a.op('GetVariable'); a.push(name); a.op('GetMember'); a.push('_x'); a.op('GetMember')
        a.op('SetMember')
        a.label(f'skip{i}')
    a.get('t'); a.push(pm.UNDEF); a.op('Equals2', 'Not'); a.branch('If', 'lit')
    a.push('this'); a.op('GetVariable'); a.push('_visible', False); a.op('SetMember')
    a.push('seen', False); a.op('SetVariable')
    a.branch('Jump', 'end')
    a.label('lit')
    a.get('seen'); a.branch('If', 'ease')
    a.push('this'); a.op('GetVariable'); a.push('_y'); a.get('t'); a.op('SetMember')
    a.push('seen', True); a.op('SetVariable')
    a.label('ease')
    a.push('this'); a.op('GetVariable'); a.push('_y')
    a.push('this'); a.op('GetVariable'); a.push('_y'); a.op('GetMember')
    a.get('t'); a.push('this'); a.op('GetVariable'); a.push('_y'); a.op('GetMember'); a.op('Subtract')
    a.push(MAIN_PICK_EASE); a.parts.append(b'\x0c')       # Multiply
    a.op('Add2', 'SetMember')
    a.push('this'); a.op('GetVariable'); a.push('_visible', True); a.op('SetMember')
    a.label('end')
    code = pm.tag(12, a.bytes() + b'\0')
    sprite = first_id + 1
    tags.append(pm.tag(39, struct.pack('<HH', sprite, 2) + _place(1, plate) + code + pm.tag(1, b'') + code + pm.tag(1, b'') + pm.tag(0, b'')))
    return b''.join(tags), sprite


PICK_NAME = b'mcAlphaPick'


def has_front_picker(data):
    return PICK_NAME in data


def picked(data):
    """A screen of the main menu's with the plate under its list of buttons (front_picker): on
    the timeline that holds two or more protoButtons, under the lowest of them (that timeline's
    depths moved up by two when there is no room)."""
    ids = _button_ids(data)
    if not ids or has_front_picker(data):
        return data
    holders = {}
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code in (26, 70):
            f = pb._parse_place(data, body, code, end)
            if f.get('char') in ids and f.get('name'):
                holders.setdefault(None, []).append(f)
        elif code == 39:
            sid = struct.unpack_from('<H', data, body)[0]
            for f in pb._places(data, sid) or []:
                if f.get('char') in ids and f.get('name'):
                    holders.setdefault(sid, []).append(f)
    holder, buttons = next(((h, b) for h, b in holders.items() if len(b) >= 2), (None, None))
    if not buttons:
        return data
    names = [f['name'].decode('latin-1') for f in buttons]
    used = set()
    if holder is None:
        for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
            if code in (26, 70):
                used.add(pb._parse_place(data, body, code, end)['depth'])
    else:
        used = {f['depth'] for f in pb._places(data, holder) or []}
    lowest = min(f['depth'] for f in buttons)
    depth = next((d for d in range(lowest - 1, 0, -1) if d not in used), None)
    if depth is None:
        if holder is None:
            return data
        shift = {d: d + 2 for d in used}

        def moved(f):
            f['depth'] += 2
            return True
        data = pb.edit_places(data, holder, moved, removes=shift)
        depth = lowest + 1
    first = max(pb._char_ids(data)) + 1
    tags, sprite = front_picker(first, names)
    place = _place(depth, sprite, name=PICK_NAME)
    if holder is None:
        start = pm.movie_start(data)
        for code, head, body, end in pm.tags(data, start, len(data)):
            if code == 1:
                return pm.with_length(bytes(data[:head]) + tags + place + bytes(data[head:]))
        return data
    made = pb._define_at(data, holder, tags)
    if made is data:
        return data
    return pb.add_place(made, holder, {'move': 0, 'depth': depth, 'char': sprite, 'matrix': (65536, 65536, 0, 0, 0, 0), 'name': PICK_NAME})


def unpanelled(data):
    """A pause screen without its column of panels (mcPanels faded out)."""
    def gone(f):
        if f.get('name') != b'mcPanels':
            return False
        f['cx'] = ((256, 256, 256, 0), None)
        return True
    return pb.edit_root_places(data, gone)


def patch_front(name, data):
    """One of the menus' other screens as the alpha's (see above); a part not laid out as the
    game's stays the game's."""
    steps = [unpanelled] if name in PAUSE_PANELS else [unbracketed, picked]
    for step in steps:
        try:
            data = step(data)
        except (ValueError, StopIteration, IndexError, KeyError, struct.error):
            pass
    return data


def patch_control_movie(name, data):
    """protolist.gfx or protocontrols.gfx with the alpha's controls (and the menus' button without
    its brackets); a part not laid out as the game's stays the game's."""
    for step in (patch_controls, _brackets_off) if name == 'protocontrols.gfx' else (patch_controls,):
        try:
            data = step(data)
        except (ValueError, StopIteration, IndexError, KeyError, struct.error):
            pass
    return data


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
    'protohud__IF3.dds': pb._clear,     # the emblem's red glow
    'protohud__IF8.dds': pb._clear,     # the red scan lines of the emblem and the bar
    'protohud__I10B.dds': pb._clear,    # the meters' red-edged caps (b120)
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


ALPHA_FILTERS = {'protohud__I1C7.dds': _map, EMBLEM: _emblem, 'protohud__I54.dds': _gold_ring,
                 'protohud__IAC.dds': _skin_bracket}        # (b120: the rest of the HUD)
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
PERMANENT_FILTERS = {**MINIMAP_MARKS, **POPUP_PANELS}
