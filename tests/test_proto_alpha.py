#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The alpha mod's HUD (scripts/proto_alpha.py): the minimap in the bottom left corner on its
plate (the map's mask redrawn as the plate's outline, a dark plate under the map), the discs off
the screen, the overlay's picture larger for the thorns, the health bar in the same hand (a dark
plate between two pale lines, a white fill, the masks' ends slanting); and its pictures (the
skin with its edge and four thorns and the plate's rim, the plate, the map as white streets on
dark, the emblem's small star). The movie here is made up: the HUD's parts, placed and named as
the game's."""
import json
import math
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import proto_alpha as pa  # noqa: E402
import proto_beta as pb  # noqa: E402
import proto_menu as pm  # noqa: E402
from test_proto_beta_health import END, SHOW, image, place, shape, sprite  # noqa: E402

RING_PICTURE, BEHIND_PICTURE, HEAD_PICTURE = 1, 2, 3
RING, FLAT, BEHIND, MASK = 20, 21, 22, 23
OVERLAY, LINES, MINIMAP, HEALTH, LOOKS, AWARE = 30, 31, 40, 50, 60, 61
# the health bar's parts (the game's own numbers are others)
BAR_MASK, HEAD, STRIP, BRACKET_SHAPE = 70, 71, 72, 73
MASKS, BACKING, BRACKET, FILL_BODY, FILL, HURT, NORM, ICON, ICON_ONE, SCAN = 80, 81, 82, 83, 84, 85, 86, 87, 88, 89
CREAM = ((0, 0, 0, 45), (255, 234, 207, 0))
SHOWN = ((256, 256, 256, 230), None)
RED_LIGHT = ((0, 0, 0, 102), (153, 0, 0, 0))     # the game's place of the lines behind its map


def sized_shape(char, bitmap, bounds):
    """A shape with bounds (x0, x1, y0, y1 in the HUD's units), as the game's: a picture's, or
    (bitmap None) a flat one."""
    w = pb._BitWriter()
    values = [round(v * 20) for v in bounds]
    n = pb._nbits(*values)
    w.u(n, 5)
    for v in values:
        w.s(v, n)
    fill = b'\x40' + struct.pack('<H', bitmap) + pb._matrix(20, 20, 0, 0) if bitmap else b'\0\xff\xff\xff'
    return pm.tag(2, struct.pack('<H', char) + w.bytes() + b'\x01' + fill + b'\0' + b'\x10' + b'\0')


def placed(depth, char, matrix, name=None, cx=None, clip=None, move=0):
    f = {'move': move, 'depth': depth}
    if char is not None:
        f['char'] = char
    if matrix is not None:
        f['matrix'] = tuple(round(v) for v in matrix)
    for key, value in (('name', name), ('cx', cx), ('clip', clip)):
        if value is not None:
            f[key] = value
    return pm.tag(26, pb._build_place(f))


def health_bar(lines_free=True):
    """normHealth and its emblem as the game lays them out: the masks one sprite of one shape
    (300 by 16) drawn twice as wide, the backing a pale flat layer, a strip under the bar, a
    bracket, red scan lines, a red fill with its light, and a state that puts a red backing and
    a red strip in the bar's place and flashes them."""
    S = 65536
    hurt = pm.tag(39, struct.pack('<HH', HURT, 2)
                  + placed(1, BACKING, (S, S, 0, 0, 0, -12), cx=((0, 0, 0, 51), (204, 0, 0, 0)))
                  + placed(3, STRIP, (S, S, 0, 0, 0, 0), cx=((0, 0, 0, 256), (204, 0, 0, 0))) + SHOW
                  + placed(1, None, None, cx=((0, 0, 0, 30), (220, 40, 40, 0)), move=1)
                  + placed(3, None, None, cx=((23, 23, 23, 256), (185, 0, 0, 0)), move=1) + SHOW + END)
    norm = pm.tag(39, struct.pack('<HH', NORM, 2)
                  + placed(1, SCAN, (S, S, 0, 0, 3899, -780), name=b'mcScanlines')
                  + placed(4, MASKS, (2 * S, S, 0, 0, 0, 0), name=b'BGMask', clip=10)
                  + placed(6, BACKING, (S, S, 0, 0, 6100, -202), cx=CREAM)
                  + (b'' if lines_free else placed(7, FLAT, (S, S, 0, 0, 0, 0)))
                  + placed(8, STRIP, (S, S, 0, 0, 6100, -190), cx=SHOWN)
                  + placed(12, BRACKET, (S, S, 0, 0, 5780, -660), cx=SHOWN)
                  + placed(34, MASKS, (2 * S, S, 0, 0, 0, -20), name=b'normHPMask', clip=42)
                  + placed(36, FILL, (S, S, 0, 0, 6100, -200), cx=SHOWN) + SHOW
                  + placed(6, HURT, (S, S, 0, 0, 6100, -190)) + SHOW + END)
    return (image(HEAD_PICTURE, pa.EMBLEM)
            + sized_shape(BAR_MASK, None, (0, 300, 0, 16)) + sized_shape(HEAD, HEAD_PICTURE, (-32, 32, -32, 32))
            + shape(STRIP) + shape(BRACKET_SHAPE)
            + sprite(MASKS, placed(1, BAR_MASK, (65536, 1.875 * 65536, 0, 0, -3000, -300)))
            + sprite(BACKING, place(1, FLAT)) + sprite(BRACKET, place(1, BRACKET_SHAPE)) + sprite(SCAN, place(1, FLAT))
            + sprite(FILL_BODY, place(1, FLAT))
            + sprite(FILL, placed(1, FILL_BODY, (2 * S, S, 0, 0, 0, 0), cx=((0, 0, 0, 256), (155, 0, 0, 0))),
                     placed(3, FILL_BODY, (2 * S, 6554, 0, 0, 0, 0), cx=((0, 0, 0, 256), (255, 51, 0, 0))))
            + hurt + norm
            + sprite(ICON_ONE, placed(1, HEAD, (S, S, 0, 0, -100, 0), cx=SHOWN))
            + sprite(ICON, place(1, ICON_ONE, (640, 640)))
            + sprite(HEALTH, place(1, ICON, (30, 17), name=b'mcIcon'), place(3, NORM, (-4760, 680), name=b'normHealth')))


def movie(masks=1, bar=True, lines_free=True):
    head = b'GFX\x08' + b'\0\0\0\0' + b'\x08\0' + struct.pack('<HH', 0x1e00, 1)
    health = health_bar(lines_free) if bar else sprite(HEALTH, place(1, FLAT))
    body = (image(RING_PICTURE, pa.OVERLAY) + image(BEHIND_PICTURE, pa.BEHIND)
            + shape(RING, RING_PICTURE) + shape(FLAT) + shape(MASK)
            + sized_shape(BEHIND, BEHIND_PICTURE, pa.BEHIND_BOUNDS)
            + sprite(LINES, place(2, BEHIND))
            + sprite(OVERLAY, place(1, FLAT, (-1280, -1280), name=b'mcStrikeTeam'), place(5, RING))
            + sprite(MINIMAP, place(1, LINES, (96, -53), cx=RED_LIGHT),
                     *[place(4 + i, MASK, (-176, 112), clip=11) for i in range(masks)],
                     place(6, FLAT, (121, -77), name=b'map', cx=((256, 256, 256, 192), None)),
                     place(12, OVERLAY, (100, -53), name=b'minimapOverlay'),
                     place(24, FLAT, (120, -80), name=b'player', scale=6553))
            + health + sprite(LOOKS, place(1, FLAT)) + sprite(AWARE, place(1, FLAT))
            + place(124, HEALTH, (1657, 945), name=b'healthHUD')
            + place(373, MINIMAP, (3389, 11840), name=b'minimapHUD')
            + place(398, AWARE, (5322, 10663), name=b'awarenessHUD')
            + place(400, LOOKS, (2036, 9265), name=b'perceptionHUD'))
    return pm.with_length(head + body + SHOW + END)


class HudTests(unittest.TestCase):
    def setUp(self):
        self.out = pa.patch_hud(movie())
        self.root = {}

        def look(f):
            if 'name' in f:
                self.root[f['name']] = f
            return False
        pb.edit_root_places(self.out, look)
        self.inside = pb._places(self.out, MINIMAP)

    def test_the_minimap_is_small_in_the_bottom_left_corner(self):
        sx, sy, _, _, tx, ty = self.root[b'minimapHUD']['matrix']
        self.assertAlmostEqual(sx / 65536, pa.MINIMAP_SCALE, places=3)
        self.assertAlmostEqual(sy / 65536, pa.MINIMAP_SCALE, places=3)
        # the map's own middle comes to MINIMAP_CENTRE
        self.assertAlmostEqual(tx / 20 + pa.MINIMAP_SCALE * pa.MINIMAP_ORIGIN[0], pa.MINIMAP_CENTRE[0], delta=0.06)
        self.assertAlmostEqual(ty / 20 + pa.MINIMAP_SCALE * pa.MINIMAP_ORIGIN[1], pa.MINIMAP_CENTRE[1], delta=0.06)
        # the plate is on the screen (1280 x 720), in its bottom left corner
        xs, ys = zip(*pa.outline())
        self.assertGreater(pa.MINIMAP_CENTRE[0] + min(xs), 8)
        self.assertLess(pa.MINIMAP_CENTRE[0] + max(xs), 200)
        self.assertGreater(pa.MINIMAP_CENTRE[1] + min(ys), 500)
        self.assertLess(pa.MINIMAP_CENTRE[1] + max(ys), 700)
        # the game keeps its marks on its own round window's edge (72.5 units): the plate's rim
        self.assertAlmostEqual(72.5 * pa.MINIMAP_SCALE, pa.PLATE_HALF, delta=2)

    def test_the_discs_are_off_the_screen_and_the_health_bar_stays(self):
        self.assertEqual(set(pa.GONE), {b'perceptionHUD', b'awarenessHUD'})
        for name in pa.GONE:
            tx, ty = self.root[name]['matrix'][4:]
            self.assertLess(tx / 20, -2000, name)
            self.assertLess(ty / 20, -2000, name)
        self.assertEqual(self.root[b'healthHUD']['matrix'][4:], (1657, 945))

    def test_the_maps_mask_is_the_plates_outline_about_the_maps_middle(self):
        mask = next(f for f in self.inside if 'clip' in f)
        self.assertEqual(mask['matrix'], (65536, 65536, 0, 0, 120, -80))
        self.assertEqual(mask['clip'], 11)
        code, body, end = pa.shape_tag(self.out, MASK)
        self.assertEqual(code, 2)
        points = pa.shape_polygon(self.out[body:end])
        want = [(x / pa.MINIMAP_SCALE * 20, y / pa.MINIMAP_SCALE * 20) for x, y in pa.outline(pa.CLIP)]
        self.assertEqual(len(points), len(want))
        for (x, y), (wx, wy) in zip(points, want):
            self.assertAlmostEqual(x, wx, delta=0.51)
            self.assertAlmostEqual(y, wy, delta=0.51)
        self.assertTrue(pa.has_plate(self.out))
        self.assertFalse(pa.has_plate(movie()))

    def test_the_map_is_not_see_through_and_alex_is_red_on_it(self):
        named = {f.get('name'): f for f in self.inside}
        self.assertEqual(named[b'map']['cx'], ((256, 256, 256, 256), None))
        mul, add = named[b'player']['cx']
        self.assertTrue(mul[0] > 150 and mul[1] < 40 and mul[2] < 40 and mul[3] == 256 and add is None, mul)

    def test_the_plate_is_under_the_map_and_the_games_red_lines_are_gone(self):
        lines = next(f for f in self.inside if f.get('char') == LINES)
        self.assertEqual(lines['cx'][0][3], 0)                      # the game's own place of it: nothing shown
        plate = next(f for f in self.inside if f.get('char') == BEHIND)
        self.assertNotIn('cx', plate)
        mask = next(f for f in self.inside if 'clip' in f)
        self.assertTrue(lines['depth'] < plate['depth'] < mask['depth'])   # under the mask: not cut by it
        x0, x1, y0, y1 = pa.BEHIND_BOUNDS
        # the picture's middle on the map's
        self.assertAlmostEqual(plate['matrix'][4] / 20 + (x0 + x1) / 2, pa.MINIMAP_ORIGIN[0], delta=0.06)
        self.assertAlmostEqual(plate['matrix'][5] / 20 + (y0 + y1) / 2, pa.MINIMAP_ORIGIN[1], delta=0.06)
        self.assertEqual(pa.shape_bounds(self.out, BEHIND), pa.BEHIND_BOUNDS)

    def test_the_overlays_picture_is_larger_with_its_middle_on_the_maps(self):
        rows = {f['depth']: f for f in pb._places(self.out, OVERLAY)}
        self.assertAlmostEqual(rows[5]['matrix'][0] / 65536, pa.OVERLAY_SCALE, places=3)
        # the overlay is at (100, -53) twips in the minimap: its picture's own place makes up for it
        self.assertEqual(rows[5]['matrix'][4:], (120 - 100, -80 + 53))
        self.assertEqual(rows[1]['matrix'][:2], (65536, 65536))         # the strike team's mark as it was
        self.assertEqual(struct.unpack_from('<I', self.out, 4)[0], len(self.out))
        self.assertEqual(pa.patch_hud(b'GFX\x08' + movie()[4:]), self.out)   # the same each time

    def test_a_hud_laid_out_otherwise_has_no_plate(self):
        for other in (movie(masks=0), movie(masks=2)):
            self.assertFalse(pa.has_plate(pa.patch_hud(other)))


class HealthTests(unittest.TestCase):
    """The health bar in the alpha's hand (patch_health)."""

    def setUp(self):
        self.game = movie()
        self.out = pa.patch_hud(self.game)
        self.bar = pb._places(self.out, NORM)
        self.first = {}
        for f in self.bar:
            if not f['move'] and 'char' in f:
                self.first.setdefault(f['depth'], f)

    def test_a_dark_plate_between_two_pale_lines_in_the_backings_mask(self):
        mask = self.first[4]
        plate, top, bottom = self.first[5], self.first[7], self.first[9]
        self.assertTrue(mask['depth'] < 5 and 9 < mask['clip'])
        self.assertEqual(len({plate['char'], top['char'], bottom['char']}), 1)       # one white bar, placed three times
        code, body, end = pa.shape_tag(self.out, plate['char'])
        self.assertEqual(pa.shape_polygon(self.out[body:end]), [(0, 0), (12000, 0), (12000, 20), (0, 20)])
        # the game's bar is y -10.1 .. -0.1 at x 305: the plate is BAR_PLATE high about its middle
        self.assertEqual(plate['matrix'][4], 6100)
        self.assertAlmostEqual(plate['matrix'][1] / 65536, pa.BAR_PLATE, places=3)
        self.assertAlmostEqual(plate['matrix'][5] / 20 + pa.BAR_PLATE / 2, -5.1, delta=0.06)
        mul, add = plate['cx']
        self.assertTrue(max(mul[:3]) < 30 and mul[3] == pa.BAR_PLATE_ALPHA and add is None, plate['cx'])
        for line, y in ((top, -13.1), (bottom, -13.1 + pa.BAR_PLATE)):
            self.assertAlmostEqual(line['matrix'][1] / 65536, pa.BAR_LINE, places=3)
            self.assertAlmostEqual(line['matrix'][5] / 20 + pa.BAR_LINE / 2, y, delta=0.06)
            self.assertTrue(min(line['cx'][0][:3]) > 190 and line['cx'][0][3] > 200)
        # the shape is defined before the sprite that places it
        order = [struct.unpack_from('<H', self.out, body)[0] for code, _, body, _ in
                 pm.tags(self.out, pm.movie_start(self.out), len(self.out)) if code in (2, 39)]
        self.assertLess(order.index(plate['char']), order.index(NORM))

    def test_the_games_backing_strip_bracket_and_scan_lines_are_not_shown(self):
        for depth in (1, 6, 8, 12):
            self.assertEqual(self.first[depth]['cx'][0][3], 0, depth)
        self.assertEqual(self.first[6]['matrix'], (65536, 65536, 0, 0, 6100, -202))   # where it was

    def test_the_fill_is_white(self):
        body, light = [f for f in pb._places(self.out, FILL) if 'char' in f]
        self.assertEqual(body['cx'], ((0, 0, 0, 256), pa.BAR_FILL + (0,)))
        self.assertEqual(light['cx'], ((0, 0, 0, 256), (255, 255, 252, 0)))
        self.assertEqual(self.first[36]['cx'], SHOWN)

    def test_every_masks_end_slants(self):
        code, body, end = pa.shape_tag(self.out, BAR_MASK)
        points = pa.shape_polygon(self.out[body:end])
        # 16 high, drawn 1.875 times as tall and twice as wide: BAR_SLANT over the plate's height
        lean = pa.BAR_SLANT * (16 * 1.875) / pa.BAR_PLATE / 2
        self.assertEqual(points[:2] + points[3:], [(0, 0), (6000, 0), (0, 320)])
        self.assertAlmostEqual(points[2][0], (300 - lean) * 20, delta=0.51)
        self.assertEqual(points[2][1], 320)
        self.assertEqual((self.first[4]['matrix'], self.first[34]['matrix'][:2]), ((131072, 65536, 0, 0, 0, 0), (131072, 65536)))

    def test_a_state_flashes_its_colour_over_the_plate_and_its_strip_is_never_shown(self):
        steps = pb._places(self.out, HURT)
        backing = next(f for f in steps if f.get('char') == BACKING)
        self.assertEqual(backing['cx'], ((0, 0, 0, 51), (204, 0, 0, 0)))                # its own colour
        self.assertAlmostEqual(backing['matrix'][1] / 65536, pa.BAR_PLATE / 10, places=3)
        self.assertEqual(backing['matrix'][5], -12 - round((pa.BAR_PLATE - 10) / 2 * 20))
        later = [f for f in steps if f['move'] and f['depth'] == 1]
        self.assertEqual(later[0]['cx'], ((0, 0, 0, 30), (220, 40, 40, 0)))             # ... at every step
        strip = [f for f in steps if f['depth'] == 3]
        self.assertEqual(len(strip), 2)
        for f in strip:
            self.assertEqual(f['cx'][0][3], 0)
            self.assertEqual(f['cx'][1][3], 0)

    def test_the_emblems_picture_is_larger_about_its_middle(self):
        head = next(f for f in pb._places(self.out, ICON_ONE) if f.get('char') == HEAD)
        self.assertEqual(head['matrix'], (round(65536 * pa.EMBLEM_GROW), round(65536 * pa.EMBLEM_GROW), 0, 0, -100, 0))
        self.assertEqual(head['cx'], SHOWN)

    def test_a_bar_laid_out_otherwise_stays_and_the_minimap_is_still_the_alphas(self):
        for other in (movie(lines_free=False), movie(bar=False)):
            made = pa.patch_hud(other)
            self.assertTrue(pa.has_plate(made))
            self.assertEqual(pb._places(made, NORM), pb._places(other, NORM))
            self.assertEqual(pa.patch_health(other), other)
        self.assertEqual(struct.unpack_from('<I', self.out, 4)[0], len(self.out))
        self.assertEqual(pa.patch_hud(self.game), self.out)                             # the same each time


class OutlineTests(unittest.TestCase):
    def test_the_plate_is_round_and_wider_to_the_left(self):
        points = pa.outline()
        self.assertEqual(len(points), 4 * len(pa.WINDOW))
        self.assertAlmostEqual(points[0][0], 0.0, places=6)                # from its top ...
        self.assertAlmostEqual(points[0][1], -pa.WINDOW[18], places=6)
        self.assertGreater(points[1][0], 0)                               # ... clockwise on the screen (y down)
        self.assertEqual(pa.outline(0.5), [(x * 0.5, y * 0.5) for x, y in points])
        for x, y in points:
            r, angle = math.hypot(x, y), math.degrees(math.atan2(y, x)) % 360
            if angle >= 315 or angle <= 150:                              # round to the right and below: the game's own window
                self.assertAlmostEqual(r, pa.PLATE_HALF, delta=0.3, msg=angle)
            else:                                                         # wider to the left and the top left, as the picture's
                self.assertTrue(60.5 < r < 73, (angle, r))
        widest = max(points, key=lambda q: math.hypot(*q))
        self.assertTrue(165 <= math.degrees(math.atan2(widest[1], widest[0])) % 360 <= 225)
        self.assertGreater(math.hypot(*widest), pa.PLATE_HALF + 8)
        # the eight sides the shader keeps clear: the plate lies in them, touching each
        for (x0, y0), (x1, y1) in zip(pa.PLATE, pa.PLATE[1:] + pa.PLATE[:1]):
            nx, ny = (y1 - y0) / math.hypot(x1 - x0, y1 - y0), -(x1 - x0) / math.hypot(x1 - x0, y1 - y0)
            away = nx * x0 + ny * y0
            self.assertAlmostEqual(max(abs(nx * x + ny * y) for x, y in points if (nx * x + ny * y) * away > 0), abs(away), delta=0.05)

    def test_a_shape_of_straight_edges_reads_back(self):
        points = [(-1234, -900), (800, -1500), (1700, 20), (40, 1999), (-1500, 300)]
        body = pa.polygon_shape(7, points)
        self.assertEqual(struct.unpack_from('<H', body)[0], 7)
        self.assertEqual(pa.shape_polygon(body), points)
        self.assertIsNone(pa.shape_polygon(struct.pack('<H', 7) + b'\x08\0' + b'\x01\0\xff\xff\xff\0\x10\0'))

    def test_the_skin_is_a_star_of_four_arms_with_a_corner(self):
        edge = pa.skin()
        for name, corner in pa.CORNERS.items():             # each corner is a point of the edge
            self.assertIn(tuple(float(v) for v in corner), edge, name)
        self.assertEqual(set(pa.CORNERS), {name for name, _ in pa.SKIN})
        self.assertEqual(pa.TIPS, {'top': pa.CORNERS['top'], 'right': pa.CORNERS['right']})
        # the arms: up and a little left and right and a little down, to a point ...
        self.assertTrue(pa.TIPS['top'][1] < -100 and -65 < pa.TIPS['top'][0] < -30)
        self.assertTrue(pa.TIPS['right'][0] > 95 and 30 < pa.TIPS['right'][1] < 60)
        # ... straight down and straight left, cut off square
        (rx, ry), (lx, ly) = pa.CORNERS['stem right'], pa.CORNERS['stem left']
        self.assertTrue(ry == ly and ry > 100 and 10 <= rx - lx <= 18 and abs(rx + lx) / 2 < 12)
        (bx, by), (hx, hy) = pa.CORNERS['arm low'], pa.CORNERS['arm high']
        self.assertTrue(bx == hx and bx < -105 and 10 <= by - hy <= 18 and abs(by + hy) / 2 < 12)
        for name in ('stem right', 'arm low'):               # their ends are straight
            self.assertEqual(dict(pa.SKIN)[name], ())
        # the whole star is on the screen
        for x, y in edge:
            self.assertTrue(4 < pa.MINIMAP_CENTRE[0] + x < 1276 and 4 < pa.MINIMAP_CENTRE[1] + y < 716, (x, y))
        # ... and in the overlay's picture
        self.assertLess(max(max(abs(x), abs(y)) for x, y in edge), pa.OVERLAY_HALF * pa.MINIMAP_SCALE * pa.OVERLAY_SCALE)
        # the plate lies in it whole: nowhere does the edge come inside the plate, or nearer
        # than a unit to it
        def within(x, y):
            odd = False
            for (x0, y0), (x1, y1) in zip(edge, edge[1:] + edge[:1]):
                if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
                    odd = not odd
            return odd
        for x, y in pa.outline():
            self.assertTrue(within(x, y), (x, y))
            self.assertGreater(min(math.hypot(x - ex, y - ey) for ex, ey in edge), 1.0, (x, y))
        # the corner is past the plate's top right; from the top arm the edge runs down to the
        # right and flattens over the plate's top
        self.assertTrue(pa.SHOULDER[0] > 45 and pa.SHOULDER[1] < -50 and math.hypot(*pa.SHOULDER) > pa.PLATE_HALF + 15)
        top = edge[:edge.index(tuple(float(v) for v in pa.SHOULDER)) + 1]
        down = [y for x, y in top if x < 5]
        self.assertEqual(down, sorted(down))
        self.assertTrue(all(-68 < y < -58 for x, y in top if x > 5))
        # the sides are hollow: each comes in to the plate's ring between its corners (a star,
        # not a kite: b87's lower left side was 19 units out)
        names = [name for name, _ in pa.SKIN]
        plate = pa.outline()
        near = {}
        for i, (name, way) in enumerate(pa.SKIN):
            if way:
                side = pa._through([pa.CORNERS[name], *way, pa.CORNERS[names[(i + 1) % len(names)]]])
                near[name] = min(math.hypot(x - px, y - py) for x, y in side for px, py in plate)
        self.assertEqual(set(near), {'top', 'shoulder', 'right', 'stem left', 'arm high'})
        self.assertTrue(all(1.0 < gap < 5.0 for name, gap in near.items() if name != 'arm high'), near)
        self.assertTrue(5.0 < near['arm high'] < 10.0, near)      # the top left side keeps a band of skin, as the picture's
        # the stem is thin a long way up from its end
        stem = [x for x, y in edge if y > 95]
        self.assertLess(max(stem) - min(stem), 17)
        # a turned, smaller one (the emblem's): the same shape
        small = pa.skin(0.5, 90)
        self.assertEqual(len(small), len(edge))
        for (x, y), (sx, sy) in zip(edge, small):
            self.assertAlmostEqual(sx, -y * 0.5, places=6)
            self.assertAlmostEqual(sy, x * 0.5, places=6)


class PictureTests(unittest.TestCase):
    def test_the_overlay_is_the_skin_with_its_edge_and_the_plates_ring(self):
        size = (512, 512)
        frame = pa._frame(size, (93, 93, 420, 420))
        self.assertEqual(frame.size, size)
        k = size[0] / (2 * pa.OVERLAY_HALF) / (pa.MINIMAP_SCALE * pa.OVERLAY_SCALE)   # pixels to a unit

        def at(x, y):
            return frame.getpixel((round(256 + x * k), round(256 + y * k)))
        self.assertEqual(at(0, 0)[3], 0)                                 # the map shows in the middle
        for x, y in pa.outline(0.80):                                    # ... and well toward the rim
            self.assertEqual(at(x, y)[3], 0)
        for x, y in pa.outline(pa.CLIP + 0.012):                         # the thin dark ring covers the mask's edge all round
            r, g, b, a = at(x, y)
            self.assertTrue(a > 200 and max(r, g, b) < 70, (x, y, r, g, b, a))
        for name, (x, y) in pa.TIPS.items():                             # the thorns: there near their tips, in the picture
            d = math.hypot(x, y)
            px, py = x * (d - 6) / d, y * (d - 6) / d
            near = [at(px + dx, py + dy) for dx in (-3, -2, -1, 0, 1, 2, 3) for dy in (-3, -2, -1, 0, 1, 2, 3)]
            self.assertTrue(any(p[3] > 120 and min(p[:3]) > 160 for p in near), (name, near))
            self.assertLess(abs(x) * k, 254)
            self.assertLess(abs(y) * k, 254)
        # the skin's edge is a lighter, denser band along it, just inside
        edge = pa.skin()
        inner = [at(x * 0.975, y * 0.975) for x, y in edge[::9] if math.hypot(x, y) < 90]
        self.assertGreater(sum(p[3] for p in inner) / len(inner), pa.VEIL[1] + 25)
        # the skin between the plate and its edge is a veil: grey, see-through
        for x, y in ((-88, -8), (-30, -72), (-98, -8), (45, -52)):      # in the left arm, over the top, in the corner
            r, g, b, a = at(x, y)
            self.assertTrue(abs(a - pa.VEIL[1]) < 12 and min(r, g, b) > 120, (x, y, r, g, b, a))
        for x, y in ((75, -60), (-95, -70), (95, 20), (40, 110)):       # past the edge: nothing
            self.assertLess(at(x, y)[3], 20, (x, y))
        self.assertEqual(frame.getpixel((2, 2))[3], 0)
        self.assertEqual(frame.getpixel((509, 2))[3], 0)

    def test_the_overlay_keeps_its_colours_in_the_package(self):
        """As it is stored (BC3) and read back: no pixel of the skin has a colour of its own
        (Pillow's writer left a hundred pink and yellow ones along the edge)."""
        import io
        from PIL import Image
        import proto_beta as pb
        made = pa._frame((512, 512), None)
        blocks = pb._bc3_small(made)
        dds = struct.pack('<4sIIIIIII44xIII20xI16x', b'DDS ', 124, 0x1007, 512, 512, 0, 0, 1, 32, 4,
                          struct.unpack('<I', b'DXT5')[0], 0x1000) + blocks
        back, drawn = Image.open(io.BytesIO(dds)).convert('RGBA').load(), made.load()
        for y in range(512):
            for x in range(512):
                got, want = back[x, y], drawn[x, y]
                self.assertLess(abs(got[3] - want[3]), 20, (x, y, got, want))   # (eight steps of alpha to a block)
                if got[3] > 8:                               # (Pillow's: up to 221 off)
                    self.assertLess(max(abs(u - v) for u, v in zip(got[:3], want[:3])), 40, (x, y, got, want))
                if got[3] > 60:
                    self.assertLess(max(got[:3]) - min(got[:3]), 40, (x, y, got))

    def test_the_plate_is_dark_under_the_map_and_clear_about_it(self):
        size = (512, 256)
        plate = pa._plate(size, (0, 0, 512, 256))
        x0, x1, y0, y1 = pa.BEHIND_BOUNDS
        kx, ky = size[0] / (x1 - x0) / pa.MINIMAP_SCALE, size[1] / (y1 - y0) / pa.MINIMAP_SCALE

        def at(x, y):
            return plate.getpixel((round(256 + x * kx), round(128 + y * ky)))
        for x, y in [(0, 0)] + pa.outline(0.9):                          # dark, and a little see-through
            r, g, b, a = at(x, y)
            self.assertTrue(abs(a - pa.PLATE_DARK[1]) < 6 and max(r, g, b) < 30, (x, y, r, g, b, a))
        for x, y in pa.outline(1.06):                                    # nothing past the rim's outer edge
            self.assertLess(at(x, y)[3], 12)
        for corner in ((0, 0), (511, 0), (0, 255), (511, 255)):
            self.assertEqual(plate.getpixel(corner)[3], 0)

    def test_the_map_is_white_streets_on_dark_see_through_blocks(self):
        from PIL import Image
        game = Image.new('RGBA', (96, 96), (0, 0, 0, 0))                 # water
        game.paste((0, 0, 0, 255), (8, 8, 88, 88))                       # the island: black blocks
        game.paste((140, 140, 140, 255), (8, 40, 88, 52))                # a street across it, 12 high
        made = pa._map(game)(game)
        street, block, water = made.getpixel((48, 46)), made.getpixel((48, 20)), made.getpixel((2, 2))
        self.assertTrue(street[3] == 255 and min(street[:3]) > 215, street)
        self.assertTrue(block[3] == pa.MAP_ALPHA[0] and max(block[:3]) < 70, block)
        self.assertEqual(water[3], pa.MAP_ALPHA[1])
        self.assertLess(pa.MAP_ALPHA[1], pa.MAP_ALPHA[0])
        # the street a pixel thinner on each side than the game draws it
        column = [made.getpixel((48, y)) for y in range(34, 58)]
        white = [y for y, p in zip(range(34, 58), column) if min(p[:3]) > 200]
        self.assertEqual((white[0], white[-1]), (41, 50), white)

    def test_the_emblem_is_a_small_star_with_the_games_head_on_its_plate(self):
        from PIL import Image, ImageDraw
        game = Image.new('RGBA', (128, 128), (0, 0, 0, 0))
        draw = ImageDraw.Draw(game)
        draw.ellipse((34, 14, 94, 114), fill=(255, 230, 208, 255), outline=(230, 50, 20, 255), width=5)   # a head, its line red
        made = pa._emblem(game)(game)
        self.assertEqual(made.size, (128, 128))
        k = 128 / (64 * pa.EMBLEM_GROW)
        r, g, b, a = made.getpixel((64, 64))                             # the head: the line's pale bone
        self.assertTrue(a > 240 and min(r, g, b) > 190 and r - b < 40, (r, g, b, a))
        edge = [made.getpixel((64, y)) for y in range(30, 64)]
        self.assertTrue(any(p[3] > 200 and max(p[:3]) < 60 for p in edge))        # ... its red line dark, and the plate
        px = made.load()
        self.assertFalse(any(px[x, y][3] > 100 and px[x, y][0] > 150 and px[x, y][1] < 90
                             for x in range(128) for y in range(128)))             # no red left
        # the right thorn runs along the bar: its tip to the right of the middle, near the picture's edge
        x, y = pa._turned([pa.TIPS['right']], pa.EMBLEM_TURN)[0]
        tip = (x * pa.EMBLEM_SCALE, y * pa.EMBLEM_SCALE)
        self.assertIn(tip, [(round(px, 9), round(py, 9)) for px, py in pa.skin(pa.EMBLEM_SCALE, pa.EMBLEM_TURN)] + [tip])
        self.assertGreater(tip[0], 34)
        self.assertLess(abs(tip[1] + 3.8), 1.0)                          # at the bar's own height (its middle is 3.8 above the emblem's)
        self.assertLess(tip[0] * k, 64)                                  # inside the picture
        self.assertEqual(made.getpixel((1, 1))[3], 0)

    def test_the_alphas_pictures(self):
        self.assertEqual(set(pa.ALPHA_PICTURES), {'protohud__I1D0.dds', 'protohud__I1D3.dds', 'protohud__I1C3.dds',
                                                  'protohud__IF3.dds', 'protohud__IF8.dds'})
        self.assertEqual(set(pa.ALPHA_FILTERS), {'protohud__I1C7.dds', 'protohud__IF0.dds'})
        for name in ('protohud__I1D3.dds', 'protohud__IF3.dds', 'protohud__IF8.dds'):
            self.assertEqual(pa.ALPHA_PICTURES[name]((64, 64), (0, 0, 64, 64)).getchannel('A').getextrema(), (0, 0))
        self.assertGreater(min(pa.MAP_STREET), 220)             # white streets
        self.assertLess(max(pa.MAP_BLOCK), 70)                  # on dark
        self.assertEqual(set(pa.PERMANENT_PICTURES), {f'hud_minimap_{n}_diffuse.dds' for n in (*pb.MINIMAP_AREAS, 'enemylarge', 'enemysmall')})
        # the engine's zooms: three, each well under the game's own (220, 160, 75)
        self.assertEqual(len(pa.ALPHA_ZOOM), 3)
        for mine, game in zip(pa.ALPHA_ZOOM, (220, 160, 75)):
            self.assertTrue(20 <= mine < game, (mine, game))


class MarksTests(unittest.TestCase):
    """The maps' marks: the pause map's coloured pictures in bone (PAUSE_FILTERS), and the colours
    the game gives its white ones by their kind (game/p1/marks.cpp)."""

    def test_a_coloured_mark_is_bone_and_gold_white_and_black_stay(self):
        from PIL import Image
        game = Image.new('RGBA', (8, 1))
        colours = [(200, 0, 0, 255), (255, 30, 20, 255), (160, 230, 255, 255), (0, 110, 201, 255), (10, 30, 60, 255),
                   (245, 184, 0, 255), (255, 255, 255, 255), (0, 0, 0, 180)]
        for x, c in enumerate(colours):
            game.putpixel((x, 0), c)
        made = pa._map_icon(game)(game.copy())
        for x in range(5):                                    # red, bright red, cyan, blue, navy
            r, g, b, a = made.getpixel((x, 0))
            self.assertEqual(a, colours[x][3])
            self.assertTrue(r >= g >= b and r - b < 40, (x, r, g, b))               # the bone's hue, no colour of its own
        self.assertGreater(made.getpixel((1, 0))[0], 220)       # as light as it was ...
        self.assertGreater(made.getpixel((0, 0))[0], made.getpixel((4, 0))[0] + 100)   # ... and the dark stays dark
        for x in (5, 6, 7):
            self.assertEqual(made.getpixel((x, 0)), colours[x])
        self.assertEqual(set(pa.PAUSE_FILTERS), {f'protomap__{n}.dds' for n in (
            'I10', 'I13', 'I16', 'I24', 'I27', 'I2B', 'I2F', 'I33', 'I37', 'I3B', 'I41', 'I45', 'I48', 'I4C', 'IA', 'ID')})

    @staticmethod
    def framed(size, frame, sign, ring=(0.62, 0.80), inside=0.30):
        """A mark as the game's: a ring in `frame`, dark inside it, a square sign in the middle."""
        from PIL import Image, ImageDraw
        im = Image.new('RGBA', (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        h = size / 2
        d.ellipse((h - 0.9 * h, h - 0.9 * h, h + 0.9 * h, h + 0.9 * h), fill=(0, 0, 0, 255))
        d.ellipse((h - ring[1] * h, h - ring[1] * h, h + ring[1] * h, h + ring[1] * h), fill=frame + (255,))
        d.ellipse((h - ring[0] * h, h - ring[0] * h, h + ring[0] * h, h + ring[0] * h), fill=(0, 0, 0, 255))
        d.rectangle((h - inside * h, h - inside * h, h + inside * h, h + inside * h), fill=sign + (255,))
        return im

    def test_an_event_is_its_sign_on_a_dark_plate_with_four_points_to_the_corners(self):
        game = self.framed(128, (255, 255, 255), (255, 255, 255))
        made = pa._mark('event', 0.45)(game)(game.copy())
        px = made.load()
        self.assertEqual(px[64, 64][:3], (255, 255, 255))                 # the sign, as the game's
        self.assertEqual(px[64 + 30, 64][:3], pa.MARK_DARK)               # the plate's dark about it (the game's ring is gone)
        self.assertEqual(px[64 + 52, 64][3], 0)                           # ... which was a ring out here: clear now
        # the plate's sides are hollow: its edge is nearer the middle along a side than toward a corner
        def edge(dx, dy):
            return next(k for k in range(1, 91) if px[int(64 + dx * k), int(64 + dy * k)][3] < 128)
        side, corner = edge(1, 0), edge(0.7071, 0.7071)
        self.assertGreater(corner, 1.5 * side)
        self.assertGreater(corner, 70)                                    # the points reach toward the corners
        row = [px[x, 64] for x in range(64, 128)]
        pale = [i for i, c in enumerate(row) if c[3] > 200 and min(c[:3]) > 200 and i > 25]
        self.assertTrue(pale and max(pale) - min(pale) < 0.12 * 64 + 3, pale)   # a pale edge, thin
        for corner_at in ((0, 0), (127, 0), (0, 127), (127, 127)):
            self.assertEqual(px[corner_at][3], 0)                         # the points and their rim stay in the picture

    def test_an_objective_is_a_pale_plate_with_its_sign_dark_in_the_frames_colour(self):
        gold = (245, 184, 0)
        game = self.framed(128, gold, gold)
        made = pa._mark('objective', 0.34, least=0.50)(game)(game.copy())
        px = made.load()
        self.assertEqual(px[64, 64][:3], pa.MARK_DARK)                    # the sign, dark
        r, g, b, a = px[64 + 28, 64]
        self.assertTrue(a == 255 and abs(r - 245) < 8 and abs(g - 184) < 8 and b < 12, (r, g, b, a))   # on the frame's gold
        small = self.framed(32, (255, 255, 255), (255, 255, 255))         # the minimap's: white, for the game's colour
        made = pa._mark('objective', 0.47)(small)(small.copy())
        self.assertEqual(made.getpixel((16, 16))[:3], pa.MARK_DARK)
        self.assertEqual(made.getpixel((16 + 10, 16)), (255, 255, 255, 255))

    def test_a_dark_sign_on_a_light_disc_is_drawn_light(self):
        from PIL import ImageDraw
        game = self.framed(128, (255, 255, 255), (0, 0, 0))
        ImageDraw.Draw(game).ellipse((64 - 36, 64 - 36, 64 + 36, 64 + 36), fill=(255, 255, 255, 255))     # a white disc ...
        ImageDraw.Draw(game).rectangle((64 - 14, 64 - 14, 64 + 14, 64 + 14), fill=(0, 0, 0, 255))         # ... with a black sign
        made = pa._mark('event', 0.53, 'dark')(game)(game.copy())
        self.assertGreater(min(made.getpixel((64, 64))[:3]), 230)         # the sign: pale
        self.assertEqual(made.getpixel((64 + 26, 64))[:3], pa.MARK_DARK)  # the disc about it: the plate's dark

    def test_the_minimaps_marks_and_dots(self):
        names = lambda keys: {k[len('hud_minimap_'):-len('_diffuse.dds')] for k in keys}
        self.assertEqual(names(pa.MINIMAP_MARKS), {'event_consume', 'event_glide', 'event_goto', 'event_infected', 'event_kill',
                                                    'event_locomotion', 'event_military', 'event_war', 'event_woi', 'enemystriketeam',
                                                    'objective_consume', 'objective_goto', 'objective_mission', 'objective_protect'})
        self.assertIs(pa.PERMANENT_FILTERS, pa.MINIMAP_MARKS)
        large = pa.MINIMAP_DOTS['hud_minimap_enemylarge_diffuse.dds']((32, 32), None)
        small = pa.MINIMAP_DOTS['hud_minimap_enemysmall_diffuse.dds']((32, 32), None)
        count = lambda im: sum(1 for x in range(32) for y in range(32) if im.getpixel((x, y))[3] > 200 and min(im.getpixel((x, y))[:3]) > 200)
        self.assertEqual(large.getpixel((16, 16)), (255, 255, 255, 255))  # white: the game gives it its colour
        self.assertGreater(count(large), 2 * count(small))
        self.assertGreater(count(small), 12)
        self.assertEqual(large.getpixel((0, 16))[3], 0)

    def test_the_games_colours_for_the_marks_kinds(self):
        import re
        text = (Path(__file__).resolve().parents[1] / 'game/p1/marks.cpp').read_text()
        table = lambda name: [int(v, 16) for v in re.findall(r'0x[0-9a-f]{8}', re.search(name + r'\[kMarks\] = \{(.*?)\};', text, re.S).group(1))]
        game, alpha = table('kGame'), table('kAlpha')
        self.assertEqual((len(game), len(alpha)), (25, 25))
        site = [int(v, 16) for v in re.findall(r'0x[0-9a-f]{2}\b', re.search(r'Native::Kind::Custom, kSite,\s*\{(.*?)\},\s*nullptr', text, re.S).group(1))]
        self.assertEqual(len(site), 250)
        for i, colour in enumerate(game):                     # the checked bytes are the 25 stores of the game's colours
            store = bytes(site[10 * i:10 * i + 10])
            self.assertEqual(store[:2], b'\xc7\x05')
            self.assertEqual(0x54dad1 + 10 * i + 10 + int.from_bytes(store[2:6], 'little', signed=True), 0x1347eb0 + 4 * i)
            self.assertEqual(int.from_bytes(store[6:], 'little'), colour)
        for was, now in zip(game, alpha):
            a, r, g, b = now >> 24, (now >> 16) & 255, (now >> 8) & 255, now & 255
            self.assertEqual(a, was >> 24)                                           # as see-through as it was
            wr, wg, wb = (was >> 16) & 255, (was >> 8) & 255, was & 255
            if was == 0xffff00cc:                                                    # (the magenta nothing shows)
                self.assertEqual(now, was)
            elif wg > wr or wb > wr:                                                 # green, teal, blue: bone or dim bone
                self.assertTrue(r >= g >= b and r - b < 40, hex(now))
            elif wr > 2 * max(wg, wb, 1):                                            # red: orange
                self.assertTrue(r > g > b and g > 0.4 * r, hex(now))
            self.assertFalse(g > r or b > r, hex(now))                                # nothing green or blue is left


class MenusTests(unittest.TestCase):
    """The alpha menus (post_process.frag, menu_alpha): the block is there, the settings' order is
    the shader's, and the grade does what it says (its arithmetic done again here)."""

    ROOT = Path(__file__).resolve().parents[1] / 'gpu/shadps4/video_core'

    def test_the_presenters_settings_are_the_shaders(self):
        import re
        frag = (self.ROOT / 'host_shaders/post_process.frag').read_text()
        block = re.search(r'uniform settings \{(.*?)\} pp;', frag, re.S).group(1)
        shader = re.findall(r'^\s*(?:float|bool|uint|int)\s+(\w+);', block, re.M)
        head = (self.ROOT / 'renderer_vulkan/host_passes/pp_pass.h').read_text()
        struct_ = re.search(r'struct Settings \{(.*?)\n    \};', head, re.S).group(1)
        host = re.findall(r'^\s*(?:float|u32)\s+(\w+)\s*=', struct_, re.M)
        self.assertEqual(shader, host)
        self.assertEqual(shader[-1], 'menu_alpha')
        self.assertLessEqual(4 * len(shader), 128)             # push constants: 128 bytes are always there
        presenter = (self.ROOT / 'renderer_vulkan/vk_presenter.cpp').read_text()
        self.assertIn('THEORDER_ALPHA_HUD', presenter)
        self.assertIn('!menus_beta2008) {\n        menus_alpha = true;', presenter)

    @staticmethod
    def grade(c):
        step = lambda a, b, v: (lambda t: t * t * (3 - 2 * t))(min(1.0, max(0.0, (v - a) / (b - a))))
        r, g, b = c
        most = max(c)
        span = max(most - min(c), 1e-4)
        hue = 60.0 * (g - b) / span
        w = (1.0 if r >= most - 1e-6 else 0.0) * (1 - step(36, 44, hue)) * (1 - step(12, 28, -hue)) * step(0.18, 0.45, span / max(most, 1e-4))
        orange = min(1.0, max(0.0, g / max(r, 1e-4)))
        f = 0.95 * r ** 1.45
        bright = f + (1 - f) * orange * step(0.3, 0.9, r)
        pale = [p + (q - p) * orange for p, q in zip((0.9255, 0.9020, 0.8235), (0.9804, 0.9725, 0.9490))]
        dim = 1 - step(0.18, 0.5, bright)
        colour = [p + (q - p) * dim for p, q in zip(pale, (1.25, 0.875, 0.45))]
        return tuple(v + (k * bright - v) * w for v, k in zip(c, colour))

    def test_the_menus_red_is_bone_the_chosen_row_white_and_the_dim_gold(self):
        frag = (self.ROOT / 'host_shaders/post_process.frag').read_text()
        for piece in ('pp.menu_alpha > 0.0', '0.95 * pow(k.r, 1.45)', 'vec3(0.9255, 0.9020, 0.8235)', 'vec3(1.25, 0.875, 0.45)',
                      'smoothstep(36.0, 44.0, hue)', 'w * pp.menu_alpha'):
            self.assertIn(piece, frag)
        text = self.grade((231 / 255, 0, 0))                                         # a menu's text
        self.assertTrue(0.62 < text[0] < 0.85 and text[0] >= text[1] >= text[2] and text[0] - text[2] < 0.12, text)
        chosen = self.grade((1.0, 179 / 255, 78 / 255))                              # the chosen row
        self.assertTrue(min(chosen) > 0.88 and chosen[0] > text[0] + 0.15, chosen)
        bar = self.grade((92 / 255, 0, 1 / 255))                                     # a row's bar, the film behind: dim gold
        self.assertTrue(bar[0] > bar[1] > bar[2] and bar[0] < 0.3 and bar[2] < 0.6 * bar[0], bar)
        for stays in ((0, 0, 0), (1, 1, 1), (0.5, 0.5, 0.5), (0.2, 0.5, 0.9), (0.96, 0.72, 0.0), (0.58, 0.97, 0.6), (0.93, 0.9, 0.82)):
            self.assertEqual(self.grade(stays), stays)                               # black, white, grey, blue, gold, green, bone


class PictureEdgeTests(unittest.TestCase):
    """The red opening (post_process.frag) leaves the minimap's plate clear: the shader's copy of
    the plate is the HUD's."""

    def test_the_shaders_plate_is_the_huds(self):
        import re
        text = (Path(__file__).resolve().parents[1] / 'gpu/shadps4/video_core/host_shaders/post_process.frag').read_text()
        centre = re.search(r'plate_centre = vec2\(([-\d.]+), ([-\d.]+)\)', text)
        sides = re.search(r'plate_sides\[8\] = vec3\[8\]\((.*?)\);', text, re.S)
        self.assertTrue(centre and sides)
        self.assertAlmostEqual(float(centre.group(1)) * 720, pa.MINIMAP_CENTRE[0], delta=0.05)
        self.assertAlmostEqual(float(centre.group(2)) * 720, pa.MINIMAP_CENTRE[1], delta=0.05)
        planes = [tuple(float(v) for v in m) for m in re.findall(r'vec3\(([-\d.]+), ([-\d.]+), ([-\d.]+)\)', sides.group(1))]
        self.assertEqual(len(planes), len(pa.PLATE))
        for (nx, ny, d), (x, y), (x1, y1) in zip(planes, pa.PLATE, pa.PLATE[1:] + pa.PLATE[:1]):
            self.assertAlmostEqual(math.hypot(nx, ny), 1.0, delta=0.001)
            for px, py in ((x, y), (x1, y1)):                    # both ends of the side lie on it
                self.assertAlmostEqual(nx * px + ny * py, d * 720, delta=0.1)
        for x, y in pa.outline(0.98):                            # the plate is inside all of them
            self.assertTrue(all(nx * x + ny * y < d * 720 for nx, ny, d in planes))
        for x, y in pa.TIPS.values():                            # and the thorns are outside
            self.assertTrue(any(nx * x + ny * y > d * 720 for nx, ny, d in planes))


class MenuTests(unittest.TestCase):
    def test_the_alpha_hud_is_all_of_it_or_none(self):
        self.assertEqual(pa.alpha_hud(movie()), pa.patch_hud(movie()))
        self.assertTrue(pa.has_plate(pa.alpha_hud(movie())))
        self.assertIsNone(pa.alpha_hud(movie(masks=0)))
        self.assertIsNone(pa.alpha_hud(movie(masks=2)))

    def test_the_zoom_goes_with_the_hud(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(pm.made_alpha(tmp))
            (Path(tmp) / 'menu.json').write_text(json.dumps({'key': 'k', 'display': False, 'alpha': True}))
            self.assertTrue(pm.made_alpha(tmp))

    def test_the_permanent_packages_pictures(self):
        self.assertEqual(pm.permanent_pictures(True, False), (pb.PERMANENT_PICTURES, None))
        self.assertEqual(pm.permanent_pictures(True, True), (pb.PERMANENT_PICTURES, None))
        self.assertEqual(pm.permanent_pictures(False, True), (pa.PERMANENT_PICTURES, pa.PERMANENT_FILTERS))
        self.assertEqual(pm.permanent_pictures(False, False), (None, None))


if __name__ == '__main__':
    unittest.main()
