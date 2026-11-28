#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The alpha mod's HUD: the game's HUD as the earliest footage of the game shows it.

That footage (filmed off a screen, a year and more before the game) has one thing on the screen:
a small map in the bottom left corner. Measured on its sharpest frames set straight (b81; b80's
was drawn from a blurred average and from a preview that had the map at the wrong zoom):

  - a dark plate, taller than wide (about 114 by 144 of the HUD's 1280 x 720), an uneven rounded
    shield leaning to the left, with a thin grey rim;
  - on it the map as a bold grid: white streets about as wide as two fifths of their pitch on
    near black blocks, five to seven streets across the plate (the game's own minimap shows two
    and a half), more of them the faster Alex moves;
  - round it a thin pale line that keeps close to the plate and runs out into four long thin
    thorns: up and to the left, to the right and down, down, and to the left;
  - no health bar: the picture is seen through an opening in red that closes in as Alex is hurt.

protohud.gfx (patch_hud): the minimap smaller and in the corner; the map cut to the plate's own
outline (the game's round mask redrawn as that outline) and no longer see-through; a dark plate
under the map (where the island ends the game's map is clear); the overlay's picture a little
larger for the thorns; the health bar and the disguise's and the awareness's discs off the
screen; the overlay tinted by the alert as the 2008 mod's ring is. Its pictures in fe_ingame
(ALPHA_PICTURES, ALPHA_FILTERS): the overlay is the plate's rim and the line with its thorns, the
picture behind the map is the plate, the N is clear, the map is white streets on near black. In
fe_permanent (PERMANENT_PICTURES) the zones' colours over the map are clear.

The map's zoom is the engine's (game/p1/minimap.cpp: 220, 160 and 75 hundredths by Alex's speed
become ALPHA_ZOOM); the red opening is the picture's (post_process.frag, the health sent by
game/p1/console.cpp, THEORDER_BETA with h). The game folder is only read; scripts/proto_menu.py
writes the overrides, for a loose dump and for one in archives alike."""
import math
import struct

import proto_beta as pb
import proto_menu as pm

# The minimap in the footage, in the HUD's 1280 x 720.
MINIMAP_CENTRE = (80.0, 605.0)     # the plate's middle (the game's ring: 178, 589)
MINIMAP_SCALE = 0.76               # the minimap's size: the marks the game keeps at its ring's edge sit on the plate's sides
MINIMAP_ORIGIN = (6.0, -4.0)       # what the map and its marks turn about, from the minimap's own origin
OVERLAY_SCALE = 1.2                # the overlay's picture drawn this much larger: room for the thorns
OVERLAY_HALF = 128                 # half the overlay's shape, in the HUD's units (its picture is 512 across)
OFF = (-4000, -4000)               # where the parts the footage does not have are put
GONE = (b'healthHUD', b'perceptionHUD', b'awarenessHUD')
# The plate's outline about its middle, in the HUD's units on the screen (clockwise from its top
# left corner; its corners are rounded off: outline()).
PLATE = ((-42, -73), (29, -66), (55, -30), (59, 22), (31, 64), (5, 75), (-40, 38), (-59, -15))
PLATE_HALF = 57.0                  # the plate's half width
CORNER = 7.5                      # how far from its point a corner is cut and rounded
RIM = 5.0                          # the rim's width
CLIP = 0.955                       # the map's mask: the outline this much smaller (its edge under the rim)
GAP = 3.5                          # the line round the plate: this far from it ...
# ... and its thorns: (direction in degrees, clockwise from the right; the tip's distance from
# the plate's middle; how wide the thorn spreads at its foot, in degrees)
THORNS = ((-110.5, 116.0, 5.0), (25.0, 106.0, 6.0), (105.0, 114.0, 5.0), (169.0, 84.0, 7.0))
CUSP = 0.62                        # how sharply a thorn's sides curve in (1: evenly; less: hollower)
LINE = (226, 216, 192)             # the line: a pale bone
MAP_STREET, MAP_BLOCK = (242, 242, 236), (24, 23, 23)
MAP_GROW = 0                       # the streets wider by this many of the picture's pixels on each side (0: as the game draws them with their outlines)
PLATE_DARK = (15, 14, 14)
BEHIND = 'protohud__I1C3.dds'      # the picture behind the game's map (its red lines): the plate
OVERLAY = 'protohud__I1D0.dds'     # the game's ring
# The map's zoom in hundredths, standing, running and at speed (the game's: 220, 160, 75): the
# streets' pitch on the plate about 21, 17 and 11 units, as the footage's (it has 14 to 22).
ALPHA_ZOOM = (124, 96, 60)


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


def reach(points, degrees):
    """How far the outline `points` (about the origin) reaches in a direction."""
    a = math.radians(degrees)
    dx, dy = math.cos(a), math.sin(a)
    best = 0.0
    for i, (x0, y0) in enumerate(points):
        x1, y1 = points[(i + 1) % len(points)]
        ex, ey = x1 - x0, y1 - y0
        den = dx * ey - dy * ex
        if abs(den) < 1e-9:
            continue
        t = (x0 * ey - y0 * ex) / den           # along the ray
        s = (x0 * dy - y0 * dx) / den           # along the edge
        if t > 0 and -1e-9 <= s <= 1 + 1e-9:
            best = max(best, t)
    return best


def frame_line(count=720):
    """The line round the plate with its thorns: [(x, y)] about the plate's middle, in the
    HUD's units on the screen. It keeps GAP from the plate and rises to each thorn's tip as a
    cusp, so a thorn's two sides curve in toward each other."""
    plate = outline()
    # (the thorns' own directions are among them: a tip is a point)
    turns = sorted({360.0 * i / count for i in range(count)} | {at % 360.0 for at, _, _ in THORNS})
    out = []
    for degrees in turns:
        r = reach(plate, degrees) + GAP
        for at, tip, spread in THORNS:
            off = abs((degrees - at + 180.0) % 360.0 - 180.0)
            rise = tip - (reach(plate, at) + GAP)
            r += rise * math.exp(-((off / spread) ** CUSP))
        a = math.radians(degrees)
        out.append((r * math.cos(a), r * math.sin(a)))
    return out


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
        if f.get('name') == b'map':                 # (the game's is 192 of 256: the ground shows through)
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
    return pb.edit_places(data, overlay['char'], larger)


BEHIND_BOUNDS = (-141.0, 115.0, -112.0, 116.0)   # the picture behind the map: its shape in the game's HUD


def _mask(size, k, points):
    """The outline `points` filled, about the picture's middle; k: the picture's pixels to a unit."""
    from PIL import Image, ImageDraw
    m = Image.new('L', size, 0)
    ImageDraw.Draw(m).polygon([(size[0] / 2 + x * k[0], size[1] / 2 + y * k[1]) for x, y in points], fill=255)
    return m


def _frame(size, box):
    """The minimap's overlay (the game's ring): the plate's rim, and round the plate the pale
    line with its four thorns. The picture's middle is the map's (`box`, the game's ring in the
    picture, is not used)."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    up = 3
    W, H = size[0] * up, size[1] * up
    # the picture's pixels to one of the HUD's units on the screen
    k = size[0] / (2 * OVERLAY_HALF) / (MINIMAP_SCALE * OVERLAY_SCALE) * up
    plate = _mask((W, H), (k, k), outline())
    soft = ImageFilter.GaussianBlur(up * 0.5)
    rim = ImageChops.subtract(plate, _mask((W, H), (k, k), outline(1 - RIM / PLATE_HALF))).filter(soft)
    hair = ImageChops.subtract(plate, _mask((W, H), (k, k), outline(1 - 1.6 / PLATE_HALF))).filter(soft)
    # the line: drawn by hand, its width never quite the same
    points = frame_line()
    wander = pb._noise((len(points), 1), 81, 14).load()
    line = Image.new('L', (W, H), 0)
    draw = ImageDraw.Draw(line)
    for i, (x, y) in enumerate(points):
        nx, ny = points[(i + 1) % len(points)]
        width = (1.9 + (wander[i, 0] - 128) / 128 * 1.6) * k
        draw.line((W / 2 + x * k, H / 2 + y * k, W / 2 + nx * k, H / 2 + ny * k), fill=255, width=max(2, round(width)))
    line = line.filter(ImageFilter.GaussianBlur(up * 0.6))
    shadow = line.filter(ImageFilter.GaussianBlur(up * 2.2)).point(lambda v: min(255, v * 2))
    rgb = Image.new('RGB', (W, H), (20, 18, 16))
    rgb.paste((104, 104, 92), (0, 0), hair)          # the rim's own edge, a dull grey
    grain = pb._noise((W, H), 82, up * 1.5).point(lambda v: 128 + (v - 128) // 5)
    bone = Image.merge('RGB', [ImageChops.add(Image.new('L', (W, H), c), grain, 1, -128) for c in LINE])
    rgb.paste(bone, (0, 0), line)
    alpha = shadow.point(lambda v: v * 120 // 255)   # a dark breath under the line: it reads on a pale street
    alpha = ImageChops.lighter(ImageChops.lighter(alpha, rim), line)
    out = rgb.convert('RGBA')
    out.putalpha(alpha)
    return out.resize(size, Image.LANCZOS)


def _plate(size, box):
    """The picture behind the map: the dark plate itself, a little inside its rim's edge."""
    from PIL import Image, ImageFilter
    x0, x1, y0, y1 = BEHIND_BOUNDS
    up = 4
    k = (size[0] / (x1 - x0) / MINIMAP_SCALE * up, size[1] / (y1 - y0) / MINIMAP_SCALE * up)
    mask = _mask((size[0] * up, size[1] * up), k, outline(0.975))
    mask = mask.filter(ImageFilter.GaussianBlur(up * 0.6)).resize(size, Image.LANCZOS)
    out = Image.new('RGBA', size, PLATE_DARK + (0,))
    out.putalpha(mask.point(lambda v: v * 250 // 255))
    return out


def _map(original):
    """The city map as the footage's: white streets, wider than the game's, on near black
    blocks, nothing see-through; the water is clear (the plate is under it)."""
    def f(image):
        from PIL import Image, ImageChops, ImageFilter
        w, h = original.size
        land = original.getchannel('A').point(lambda a: 255 if a >= 192 else 0)
        light = original.convert('RGB').convert('L')
        street = ImageChops.multiply(light.point(lambda v: 255 if v >= 100 else 0), land)
        if MAP_GROW > 0:   # (a rank filter of size 1 stops Pillow dead)
            street = street.filter(ImageFilter.MaxFilter(2 * MAP_GROW + 1))
        street = street.filter(ImageFilter.GaussianBlur(0.8)).point(lambda v: 255 if v > 110 else 0)
        street = ImageChops.multiply(street.filter(ImageFilter.GaussianBlur(0.5)), land)
        grain = pb._noise((w, h), 2010, 0.8).point(lambda v: 128 + (v - 128) // 14)
        road = Image.merge('RGB', [ImageChops.add(Image.new('L', (w, h), c), grain, 1, -128) for c in MAP_STREET])
        out = Image.composite(road, Image.new('RGB', (w, h), MAP_BLOCK), street)
        out.putalpha(land)
        return out
    return f


ALPHA_PICTURES = {
    OVERLAY: _frame,                    # the minimap's overlay (the game's ring)
    'protohud__I1D3.dds': pb._clear,    # the N
    BEHIND: _plate,                     # behind the minimap (the game's red lines)
}
ALPHA_FILTERS = {'protohud__I1C7.dds': _map}
# The zones' colours and the events' discs the minimap lays over its map: the footage's map is its
# streets alone (as the 2008 mod's).
PERMANENT_PICTURES = {f'hud_minimap_{name}_diffuse.dds': pb._clear for name in pb.MINIMAP_AREAS}
