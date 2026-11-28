#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The alpha mod's HUD: the game's HUD as the earliest footage of the game shows it.

That footage (filmed off a screen, a year and more before the game) has one thing on the screen:
a small map in the bottom left corner, white streets on a dark plate with six sides, inside a thin
pale frame of four points. There is no health bar: the sides of the screen go red as Alex is hurt.

protohud.gfx (patch_hud): the minimap smaller and in the corner, the health bar and the disguise's
and the awareness's discs off the screen, the minimap's overlay tinted by the alert as the 2008
mod's ring is (the frame goes yellow, then red: the discs that said so are gone). Its pictures in
fe_ingame (ALPHA_PICTURES, ALPHA_FILTERS): the overlay is the plate's rim and the frame, the N and
the lines behind the map are clear, the map has white streets on near black blocks. The health
goes to the picture: game/p1/console.cpp sends it (THEORDER_BETA with h), post_process.frag
reddens the screen's sides. The game folder is only read; scripts/proto_menu.py writes the
overrides, for a loose dump and for one in archives alike."""
import math

import proto_beta as pb
import proto_menu as pm

# The minimap in the footage, in the HUD's 1280 x 720 (measured on frames set straight).
MINIMAP_CENTRE = (100.0, 620.0)    # the plate's middle (the game's ring: 178, 589)
MINIMAP_SCALE = 0.66               # the plate about 110 across, the frame 180 (the game's ring: 133)
OVERLAY_SCALE = 1.3                # the overlay's picture drawn this much larger: room for the frame's points
MINIMAP_RING = pb.MINIMAP_RING     # the ring's middle from the minimap's own origin
OFF = (-4000, -4000)               # where the parts the footage does not have are put
GONE = (b'healthHUD', b'perceptionHUD', b'awarenessHUD')
TILT = -12.0                       # the frame leans a little to the left
MAP_STREET, MAP_BLOCK, MAP_BLOCK_ALPHA = (238, 238, 232), (20, 20, 22), 242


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

    def place(f):
        if f['move'] or 'matrix' not in f:
            return False
        sx, sy, r0, r1, tx, ty = f['matrix']
        if f.get('name') == b'minimapHUD':
            x, y = MINIMAP_CENTRE[0] - k * MINIMAP_RING[0], MINIMAP_CENTRE[1] - k * MINIMAP_RING[1]
            f['matrix'] = (round(sx * k), round(sy * k), r0, r1, round(x * 20), round(y * 20))
            return True
        if f.get('name') in GONE:
            f['matrix'] = (sx, sy, r0, r1, OFF[0] * 20, OFF[1] * 20)
            return True
        return False
    data = pb.edit_root_places(data, place)
    # The overlay's picture larger about the minimap's middle: the frame's points reach past
    # where the game's ring ends.
    root = {}

    def look(f):
        if f.get('name') == b'minimapHUD' and 'char' in f:
            root['minimap'] = f['char']
        return False
    pb.edit_root_places(data, look)
    overlay = next((f.get('char') for f in pb._places(data, root.get('minimap')) or [] if f.get('name') == b'minimapOverlay'), None)
    ring = pb.image_ids(data).get('protohud__I1D0.dds')
    if overlay is None or ring is None:
        return data
    shapes = set(pb._shapes_with(data, ring))

    def larger(f):
        if f['move'] or f.get('char') not in shapes or 'matrix' not in f:
            return False
        sx, sy, r0, r1, tx, ty = f['matrix']
        f['matrix'] = (round(sx * OVERLAY_SCALE), round(sy * OVERLAY_SCALE), r0, r1,
                       round(tx * OVERLAY_SCALE), round(ty * OVERLAY_SCALE))
        return True
    return pb.edit_places(data, overlay, larger)


def _frame(size, box):
    """The minimap's overlay (the game's ring): the dark rim of a plate with six sides about the
    map's circle, and round it a thin pale frame of four points, its sides curved in. `box`: the
    game's ring in the picture."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    k = 3
    W, H = size[0] * k, size[1] * k
    cx, cy = (box[0] + box[2]) / 2 * k, (box[1] + box[3]) / 2 * k
    outer = (box[2] - box[0]) / 2 * k
    turn = math.radians(TILT)

    def at(radius, degrees, tall=1.0):
        a = math.radians(degrees)
        x, y = radius * math.cos(a), radius * math.sin(a) * tall
        return (cx + x * math.cos(turn) - y * math.sin(turn), cy + x * math.sin(turn) + y * math.cos(turn))

    def mask(draw):
        m = Image.new('L', (W, H), 0)
        draw(ImageDraw.Draw(m))
        return m
    # In the picture the map's circle is smaller by OVERLAY_SCALE (the picture is drawn larger):
    # it shows inside `hole`, and the game's own clip of it ends inside the plate's rim.
    unit = outer / OVERLAY_SCALE
    # the plate: six sides, a point up and a point down, its corners eased
    corners = [at(unit * 1.04, 90 + 60 * i) for i in range(6)]
    plate = mask(lambda d: d.polygon(corners, fill=255)).filter(ImageFilter.GaussianBlur(unit * 0.045))
    plate = plate.point(lambda v: 255 if v > 127 else 0).filter(ImageFilter.GaussianBlur(k * 0.6))
    hole = mask(lambda d: d.ellipse((cx - unit * 0.80, cy - unit * 0.80, cx + unit * 0.80, cy + unit * 0.80), fill=255))
    rim = ImageChops.subtract(plate, hole.filter(ImageFilter.GaussianBlur(k * 0.6)))
    edge = ImageChops.subtract(plate, plate.filter(ImageFilter.MinFilter(2 * round(unit * 0.028) + 1)))
    # the frame: four points, each side a curve drawn in toward the plate
    tip, pull, width = unit * 1.72, unit * 0.86, max(2, round(unit * 0.045))
    points = []
    for i in range(4):
        a, b, c = at(tip, 90 * i), at(pull, 90 * i + 45), at(tip, 90 * i + 90)
        for step in range(24):
            t = step / 24
            points.append(((1 - t) ** 2 * a[0] + 2 * t * (1 - t) * b[0] + t * t * c[0],
                           (1 - t) ** 2 * a[1] + 2 * t * (1 - t) * b[1] + t * t * c[1]))
    frame = mask(lambda d: d.line(points + points[:2], fill=255, width=width, joint='curve'))
    shadow = frame.filter(ImageFilter.MaxFilter(2 * round(width * 0.4) + 1)).filter(ImageFilter.GaussianBlur(k * 0.8))
    wear = pb._noise((W, H), 1911, unit * 0.03).point(lambda v: 214 - (v - 128) // 8)
    out = Image.new('RGBA', (W, H), (22, 22, 24, 0))
    alpha = Image.new('L', (W, H), 0)
    alpha.paste(shadow.point(lambda v: v * 150 // 255), (0, 0), shadow)       # a dark line under the frame
    alpha.paste(240, (0, 0), rim)
    out.paste((132, 132, 128, 255), (0, 0), ImageChops.multiply(edge, rim))   # the plate's own edge, lighter
    out.paste(Image.merge('RGB', (wear, wear, wear.point(lambda v: v - 6))), (0, 0), frame)
    alpha.paste(255, (0, 0), frame)
    out.putalpha(alpha)
    return out.resize(size, Image.LANCZOS)


def _map(original):
    """The city map with white streets on near black blocks (the 2008 mod's way of drawing it)."""
    return pb._grey_map(original, MAP_STREET, MAP_BLOCK, MAP_BLOCK_ALPHA)


ALPHA_PICTURES = {
    'protohud__I1D0.dds': _frame,       # the minimap's overlay (the game's ring)
    'protohud__I1D3.dds': pb._clear,    # the N
    'protohud__I1C3.dds': pb._clear,    # the lines behind the minimap
}
ALPHA_FILTERS = {'protohud__I1C7.dds': _map}
