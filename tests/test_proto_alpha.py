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
            + sized_shape(BEHIND, BEHIND_PICTURE, (-141.0, 115.0, -112.0, 116.0))     # (the game's: two half rings, see patch_hud)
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
        self.assertAlmostEqual(sx / 65536, pa.MINIMAP_SCALE * pa.RADAR_SCALE, places=3)
        self.assertAlmostEqual(sy / 65536, pa.MINIMAP_SCALE * pa.RADAR_SCALE, places=3)
        # the map's own middle comes to MINIMAP_CENTRE
        self.assertAlmostEqual(tx / 20 + pa.MINIMAP_SCALE * pa.RADAR_SCALE * pa.MINIMAP_ORIGIN[0], pa.MINIMAP_CENTRE[0], delta=0.06)
        self.assertAlmostEqual(ty / 20 + pa.MINIMAP_SCALE * pa.RADAR_SCALE * pa.MINIMAP_ORIGIN[1], pa.MINIMAP_CENTRE[1], delta=0.06)
        # the plate is on the screen (1280 x 720), in its bottom left corner
        xs, ys = zip(*pa.radar_window(pa.RADAR_SCALE))
        self.assertGreater(pa.MINIMAP_CENTRE[0] + min(xs), 8)
        self.assertLess(pa.MINIMAP_CENTRE[0] + max(xs), 216)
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
        self.assertAlmostEqual(self.root[b'healthHUD']['matrix'][0] / 65536, 1.0, places=3)
        self.assertEqual(self.root[b'healthHUD']['matrix'][4:], (840, 620))

    def test_the_maps_mask_is_the_plates_outline_about_the_maps_middle(self):
        mask = next(f for f in self.inside if 'clip' in f)
        self.assertEqual(mask['matrix'], (65536, 65536, 0, 0, 120, -80))
        self.assertEqual(mask['clip'], 11)
        code, body, end = pa.shape_tag(self.out, MASK)
        self.assertEqual(code, 2)
        points = pa.shape_polygon(self.out[body:end])
        want = [(x / pa.MINIMAP_SCALE * 20, y / pa.MINIMAP_SCALE * 20) for x, y in pa.radar_window(pa.CLIP)]
        self.assertEqual(len(points), len(want))
        for (x, y), (wx, wy) in zip(points, want):
            self.assertAlmostEqual(x, wx, delta=0.51)
            self.assertAlmostEqual(y, wy, delta=0.51)
        self.assertTrue(pa.has_plate(self.out))
        self.assertFalse(pa.has_plate(movie()))

    def test_map_uses_texture_alpha_and_alex_is_red_on_it(self):
        named = {f.get('name'): f for f in self.inside}
        self.assertEqual(named[b'map']['cx'], ((256, 256, 256, 256), None))
        mul, add = named[b'player']['cx']
        self.assertTrue(mul[0] > 150 and mul[1] < 40 and mul[2] < 40 and mul[3] == 256 and add is None, mul)

    def test_the_plate_is_under_the_map_and_the_games_red_lines_are_gone(self):
        lines = next(f for f in self.inside if f.get('char') == LINES)
        self.assertEqual(lines['cx'][0][3], 0)                      # the game's own place of it: nothing shown
        self.assertFalse(any(f.get('char') == BEHIND for f in self.inside))     # (its picture is two half rings: not the plate)
        mask = next(f for f in self.inside if 'clip' in f)
        plate = next(f for f in self.inside if lines['depth'] < f['depth'] < mask['depth'])   # under the mask: not cut by it
        self.assertNotIn(plate['char'], pb._char_ids(movie()))
        # dark and half seen through, its middle on the map's
        self.assertEqual(plate['cx'], pa._tint(*pa.PLATE_DARK))
        self.assertTrue(max(pa.PLATE_DARK[0]) < 30 and 100 < pa.PLATE_DARK[1] < 160)
        self.assertEqual(plate['matrix'], (65536, 65536, 0, 0, round(pa.MINIMAP_ORIGIN[0] * 20), round(pa.MINIMAP_ORIGIN[1] * 20)))
        # its outline: the plate's, a little inside the rim and just past the map's mask, in the minimap's units
        tag = pa.shape_tag(self.out, plate['char'])
        points = pa.shape_polygon(self.out[tag[1]:tag[2]])
        want = [(x / pa.MINIMAP_SCALE * 20, y / pa.MINIMAP_SCALE * 20) for x, y in pa.radar_window(pa.PLATE_SIZE)]
        self.assertEqual(len(points), len(want))
        for (x, y), (wx, wy) in zip(points, want):
            self.assertAlmostEqual(x, wx, delta=0.51)
            self.assertAlmostEqual(y, wy, delta=0.51)
        self.assertTrue(pa.CLIP < pa.PLATE_SIZE < 1 - 0.5 * pa.RIM / pa.PLATE_HALF)
        # The backing stays inside the same rounded contour as the mask.
        xs, ys = [x for x, _ in points], [y for _, y in points]
        self.assertLess(abs((max(xs) - min(xs)) - (max(ys) - min(ys))), 0.15 * (max(xs) - min(xs)))
        self.assertLessEqual(max(math.hypot(x, y) for x, y in points) / 20 * pa.MINIMAP_SCALE, max(math.hypot(*p) for p in pa.radar_window()) * pa.PLATE_SIZE + 0.1)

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

    def test_gauge_is_clipped_and_shadow_is_visible(self):
        mask = self.first[4]
        self.assertTrue(pa.has_bar(self.out))
        self.assertLess(self.first[3]['depth'], mask['depth'])
        for depth in (5,7,9):
            layer = self.first[depth]
            self.assertTrue(mask['depth'] < depth < mask['clip'])
            self.assertEqual(layer['matrix'][4:], (6100,-202))
            _, start, end = pa.shape_tag(self.out,layer['char'])
            points = pa.shape_polygon(self.out[start:end])
            self.assertTrue(min(x for x,y in points) < 0 and max(x for x,y in points) == 12000)
        self.assertLess(max(self.first[5]['cx'][0][:3]),30)
        icon = next(f for f in pb._places(self.out, HEALTH) if f.get('name') == b'mcIcon')
        original = next(f for f in pb._places(self.game, HEALTH) if f.get('name') == b'mcIcon')
        self.assertEqual(icon, original)
        gauge = next(f for f in pb._places(self.out, HEALTH) if f.get('name') == b'normHealth')
        self.assertAlmostEqual(gauge['matrix'][1]/65536, 1.6, places=3)

    def test_the_games_backing_strip_bracket_and_scan_lines_are_not_shown(self):
        for depth in (1, 6, 8, 12):
            self.assertEqual(self.first[depth]['cx'][0][3], 0, depth)
        self.assertEqual(self.first[6]['matrix'], (65536, 65536, 0, 0, 6100, -202))   # where it was

    def test_crimson_fill_has_bevel_and_highlight(self):
        layers = {f['depth']:f for f in pb._places(self.out,FILL) if 'char' in f}
        self.assertEqual(set(layers),{1,2,3})
        self.assertEqual(layers[1]['cx'],pa._tint(pa.BAR_FILL))
        self.assertGreater(layers[3]['cx'][0][1],layers[1]['cx'][0][1])
        self.assertLess(layers[2]['cx'][0][0],layers[1]['cx'][0][0])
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

    def test_portrait_over_the_original_backdrop_preserves_the_animation(self):
        head = pb._places(self.out, ICON_ONE)[0]
        self.assertEqual(head['matrix'][4:], (-100, 0))
        self.assertEqual(head['cx'], SHOWN)
        self.assertGreater(head['matrix'][0], 65536 * pa.EMBLEM_GROW)
        self.assertEqual(head['matrix'][0],head['matrix'][1])
        layers = pb._places(self.out, head['char'])
        self.assertEqual(layers[0]['char'], HEAD)
        self.assertTrue(all(pa.shape_tag(self.out, layer['char']) for layer in layers[1:]))
        # A circular rim with no points, followed by the hood and its dark opening.
        _, start, end = pa.shape_tag(self.out, layers[2]['char'])
        for x,y in pa.shape_polygon(self.out[start:end]):
            self.assertAlmostEqual(math.hypot(x,y)*pa.EMBLEM_GROW/20, pa.EMBLEM_RADIUS, delta=0.05)
        self.assertGreater(min(layers[5]['cx'][0][:3]),210)
        self.assertLess(max(layers[7]['cx'][0][:3]),30)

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
            self.assertTrue(4 < pa.MINIMAP_CENTRE[0] + x * pa.RADAR_SCALE < 1276 and 4 < pa.MINIMAP_CENTRE[1] + y * pa.RADAR_SCALE < 716, (x, y))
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
        inner = [at(x,y)[3] for x,y in pa.radar_window(0.8)]
        self.assertTrue(0 < max(inner) < 45)
        self.assertGreater(at(0, 120)[3], 5)  # stem casts onto the clear area below
        self.assertLess(max(at(0, 120)[:3]), 40)
        for x, y in pa.radar_window(pa.CLIP + 0.012):
            r, g, b, a = at(x, y)
            self.assertTrue(a > 200 and max(r, g, b) < 70, (x, y, r, g, b, a))
        for x, y in pa.radar_edge():
            self.assertTrue(4 < pa.MINIMAP_CENTRE[0] + x * pa.RADAR_SCALE < 1280)
            self.assertTrue(4 < pa.MINIMAP_CENTRE[1] + y * pa.RADAR_SCALE < 716)
        for x, y in pa.RADAR_TIPS:
            self.assertIn((x, y), pa.radar_edge())
            self.assertGreater(max(at(x+dx, y+dy)[3] for dx in range(-4,5) for dy in range(-4,5)), 120)
        xs, ys = zip(*pa.radar_window())
        self.assertAlmostEqual((max(ys)-min(ys))/(max(xs)-min(xs)), 0.93, delta=0.1)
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

    def test_the_map_is_white_streets_on_dark_see_through_blocks(self):
        from PIL import Image
        game = Image.new('RGBA', (96, 96), (0, 0, 0, 0))                 # water
        game.paste((0, 0, 0, 255), (8, 8, 88, 88))                       # the island: black blocks
        game.paste((140, 140, 140, 255), (8, 40, 88, 52))                # a street across it, 12 high
        made = pa._map(game)(game)
        street, block, water = made.getpixel((48, 46)), made.getpixel((48, 20)), made.getpixel((2, 2))
        self.assertTrue(street[3] == 177 and min(street[:3]) > 215, street)
        self.assertTrue(block[3] == pa.MAP_ALPHA[0] and max(block[:3]) < 70, block)
        self.assertEqual(water[3], pa.MAP_ALPHA[1])
        self.assertLess(pa.MAP_ALPHA[1], pa.MAP_ALPHA[0])
        # the street a pixel thinner on each side than the game draws it
        column = [made.getpixel((48, y)) for y in range(34, 58)]
        white = [y for y, p in zip(range(34, 58), column) if min(p[:3]) > 200]
        self.assertEqual((white[0], white[-1]), (42, 49), white)

    def test_portrait_has_a_soft_shadow_without_the_radar_points(self):
        from PIL import Image
        game = Image.new('RGBA', (128,128), (250,50,5,255))
        made = pa._emblem(game)(game)
        self.assertEqual(made.size, game.size)
        r,g,b,a = made.getpixel((64,64))
        self.assertLess(max(r,g,b),60)
        self.assertTrue(a > made.getpixel((104,64))[3] > made.getpixel((114,64))[3] > 0)
        self.assertGreater(made.getpixel((64,104))[3],made.getpixel((64,24))[3])
        self.assertEqual(made.getpixel((1,1))[3],0)

    def test_the_alphas_pictures(self):
        self.assertEqual(set(pa.ALPHA_PICTURES), {'protohud__I1D0.dds',
                                                  'protohud__IF3.dds', 'protohud__IF8.dds'})
        self.assertEqual(set(pa.ALPHA_FILTERS), {'protohud__I1C7.dds', 'protohud__IF0.dds', 'protohud__I54.dds',
                                                 *(f'protohud__{n}.dds' for n in ('I9', 'IB', 'ID', 'IF', 'I11', 'I13', 'I15', 'I17', 'I19', 'I21')),
                                                 *(n for n in pa.ALPHA_FILTERS if pa.ALPHA_FILTERS[n] is pa._meter_icon)})
        for name in ('protohud__IF3.dds', 'protohud__IF8.dds'):
            self.assertEqual(pa.ALPHA_PICTURES[name]((64, 64), (0, 0, 64, 64)).getchannel('A').getextrema(), (0, 0))
        self.assertGreater(min(pa.MAP_STREET), 220)             # white streets
        self.assertLess(max(pa.MAP_BLOCK), 70)                  # on dark
        self.assertEqual(set(pa.PERMANENT_PICTURES), {f'hud_minimap_{n}_diffuse.dds' for n in pb.MINIMAP_AREAS})
        # the engine's zooms: three, each well under the game's own (220, 160, 75)
        self.assertEqual(len(pa.ALPHA_ZOOM), 3)
        for mine, game in zip(pa.ALPHA_ZOOM, (220, 160, 75)):
            self.assertTrue(20 <= mine < game, (mine, game))


def frames_of(data, sprite_id=None):
    """The places of a sprite's timeline (or the main one's), frame by frame: [[fields]]."""
    def walk(lo, hi):
        out = [[]]
        for code, _, body, end in pm.tags(data, lo, hi):
            if code in (26, 70):
                out[-1].append(pb._parse_place(data, body, code, end))
            elif code == 1:
                out.append([])
        return out
    if sprite_id is None:
        return walk(pm.movie_start(data), len(data))
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 39 and struct.unpack_from('<H', data, body)[0] == sprite_id:
            return walk(body + 4, end)
    return None


def scale_of(f):
    return round(f['matrix'][0] / 65536 * pa.WHEEL_UNIT, 1)


def wheel_movie(ring_free=True):
    """The power wheel and the quick select as the game lays them out: a node with three states
    (the figure alone; orange lines and outline; a dark red disc and a glow), its orange wedge in
    the wheel; a slot whose wedge flashes white and fades through red under an outline."""
    S = 65536
    one = (S, S, 0, 0, 0, 0)
    label = lambda name: pm.tag(43, name + b'\0')
    ORANGE, D_DISC, D_GLOW, D_WEDGE, D_FLASH, D_LINE = (255, 164, 72, 0), 110, 111, 112, 113, 114
    FIGS, CHOSEN, SCAN_S, WEDGE, NODE, WHEEL, LINE_S, WRAP, SLOT, QUICK, POWERS = 120, 121, 122, 123, 124, 125, 126, 127, 128, 129, 130
    node = pm.tag(39, struct.pack('<HH', NODE, 3) + label(b'IDLE')
                  + placed(5, FIGS, one, name=b'icon', cx=((256, 256, 256, 192), None))
                  + placed(7, CHOSEN, one, name=b'mcSelectedIcon', cx=((256, 256, 256, 0), None)) + SHOW
                  + label(b'ACTIVATED') + placed(3, SCAN_S, one, cx=((0, 0, 0, 218), ORANGE))
                  + placed(7, None, None, cx=((0, 0, 0, 192), ORANGE), move=1) + SHOW
                  + label(b'SELECTED') + placed(1, D_DISC, (1.1 * S, 1.1 * S, 0, 0, 0, 0), cx=((0, 0, 0, 256), (150, 0, 0, 0)))
                  + placed(2, D_GLOW, (S, S, 0, 0, 0, -24), cx=((0, 0, 0, 159), (255, 0, 0, 0)))
                  + placed(3, None, None, cx=((0, 0, 0, 31), (255, 51, 0, 0)), move=1)
                  + placed(5, None, None, cx=((0, 0, 0, 230), (255, 204, 153, 0)), move=1) + SHOW + END)
    slot = pm.tag(39, struct.pack('<HH', SLOT, 3)
                  + placed(4, WRAP, (S, S, 0, 0, 0, -80), name=b'iconWrapper', cx=((256, 256, 256, 0), (255, 220, 168, 0)))
                  + placed(1, D_FLASH, (S, S, 0, 0, 1280, 640), cx=((0, 0, 0, 0), None))
                  + placed(2, LINE_S, one, cx=((256, 256, 256, 0), None)) + SHOW
                  + placed(1, None, None, cx=((0, 0, 0, 192), (255, 255, 235, 0)), move=1)
                  + placed(2, None, None, cx=((0, 0, 0, 256), (255, 255, 255, 0)), move=1) + SHOW
                  + placed(1, None, None, cx=((0, 0, 0, 230), (200, 0, 0, 0)), move=1)
                  + placed(2, None, None, cx=((256, 256, 256, 230), (255, 204, 153, 0)), move=1) + SHOW + END)
    head = b'GFX\x08' + b'\0\0\0\0' + b'\x08\0' + struct.pack('<HH', 0x1e00, 1)
    body = (b''.join(image(100 + i, 'protohud__%s.dds' % n) for i, n in enumerate(('I50', 'I52', 'I31', 'I25', 'I27')))
            + shape(FLAT) + shape(D_DISC, 100) + shape(D_GLOW, 101) + shape(D_WEDGE, 102) + shape(D_FLASH, 103) + shape(D_LINE, 104)
            + sprite(FIGS, place(1, FLAT)) + sprite(CHOSEN, place(1, FLAT)) + sprite(SCAN_S, place(1, FLAT))
            + sprite(WEDGE, place(1, D_WEDGE)) + node
            + sprite(WHEEL, *([] if ring_free else [place(2, FLAT)]),
                     place(4, WEDGE, (-60, -3940), name=b'selectWedge0', cx=((0, 0, 0, 256), ORANGE)),
                     place(26, NODE, (-60, -3940), name=b'Node0'))
            + sprite(LINE_S, place(1, D_LINE)) + sprite(WRAP, place(1, FIGS, name=b'icons')) + slot
            + sprite(QUICK, place(16, SLOT, (0, -1600), name=b'slot0'))
            + sprite(POWERS, place(1, QUICK, name=b'quickSelect'), place(26, WHEEL, (0, 138), name=b'powerring', scale=52429))
            + place(200, POWERS, (12800, 7116), name=b'powersHUD'))
    return pm.with_length(head + body + SHOW + END), dict(node=NODE, wheel=WHEEL, wedge=WEDGE, slot=SLOT, line=LINE_S)


def tint_of(f):
    """The colour a place gives a white shape, and its alpha."""
    mul, add = f['cx']
    return tuple(round(v * 255 / 256) for v in mul[:3]), mul[3]


class WheelTests(unittest.TestCase):
    """The power wheel and the quick select on the HUD's plates (patch_powers)."""

    def setUp(self):
        self.game, self.ids = wheel_movie()
        self.made = pa.patch_powers(self.game)
        self.plate = max(pb._char_ids(self.game)) + 1

    def test_eleven_sectors_keep_the_original_selection_positions(self):
        game = self.game
        for n in range(1, 11):
            a = math.tau * n / 11 - math.pi / 2
            game = pb.add_place(game, self.ids['wheel'], {
                'move': 0, 'depth': 26 + n * 10, 'char': self.ids['node'],
                'name': f'Node{n}'.encode(),
                'matrix': pa._scaled(1, 197 * math.cos(a), 197 * math.sin(a))})
        made = pa.patch_powers(game)
        wheel = frames_of(made, self.ids['wheel'])[0]
        nodes = [f['matrix'] for f in wheel if (f.get('name') or b'').startswith(b'Node')]
        self.assertEqual(len(nodes), 11)
        before = frames_of(game, self.ids['wheel'])[0]
        self.assertEqual(nodes, [f['matrix'] for f in before if (f.get('name') or b'').startswith(b'Node')])
        target = next(f for f in wheel if f.get('name') == b'selectWedge0')
        self.assertEqual(target['matrix'][4:], nodes[0][4:])
        rim = next(f for f in wheel if f['depth'] == 2)
        pieces = frames_of(made, rim['char'])[0]
        self.assertEqual(len(pieces), 3*len(nodes)+2)
        self.assertTrue(all(0 < layer['cx'][0][3] < 256 for layer in pieces))

    def test_wheel_sectors_follow_uneven_gaps(self):
        angles = [-2.9, -1.6, -0.5, 0.3, 1.4, 2.7]
        nodes = [(197*math.cos(a),197*math.sin(a)) for a in angles]
        bands = list(pa._wheel_bands(nodes))
        for i,angle in enumerate(angles):
            points, _ = bands[i*3]
            for x,y in points[:19]:
                self.assertAlmostEqual(math.hypot(x,y)/20,239)
            for x,y in points[19:]:
                self.assertAlmostEqual(math.hypot(x,y)/20,154)
            start, end = [math.remainder(math.atan2(y,x)-angle, math.tau) for x,y in (points[0],points[18])]
            self.assertLess(start, 0)
            self.assertGreater(end, 0)
            self.assertAlmostEqual(end, (angles[(i+1)%len(angles)]-angle) % math.tau/2 - 0.010)

    def test_the_plate_has_four_points_to_the_corners_and_hollow_sides(self):
        points = [(x / 20, y / 20) for x, y in pa._plate_points(50.0)]
        far = max(math.hypot(x, y) for x, y in points)
        self.assertAlmostEqual(far, 50.0, places=3)
        corners = [p for p in points if math.hypot(*p) > 49.99]
        self.assertEqual(len(corners), 4)
        for x, y in corners:
            self.assertAlmostEqual(abs(x), abs(y), places=3)              # toward the corners
        side = min(math.hypot(x, y) for x, y in points)
        self.assertTrue(0.55 * far < side < 0.65 * far, side)              # hollow: a square's would be 0.71
        ring = [(x / 20, y / 20) for x, y in pa._ring_points(197.0, 1.6)]
        self.assertTrue(all(196.1 < math.hypot(x, y) < 197.9 for x, y in ring))

    def test_every_power_has_a_translucent_rim_from_the_first_frame(self):
        self.assertTrue(pa.has_wheel(self.made))
        self.assertFalse(pa.has_wheel(self.game))
        rest, used, pointed = frames_of(self.made, self.ids['node'])[:3]
        edge = next(f for f in rest if f['depth'] == 1)
        body = next(f for f in rest if f['depth'] == 2)
        self.assertEqual((edge['char'], body['char'], edge['move'], body['move']), (self.plate, self.plate, 0, 0))
        self.assertEqual((scale_of(edge), scale_of(body)), (pa.WHEEL_EDGE, pa.WHEEL_BODY))
        self.assertEqual(tint_of(edge), (pa.LINE,100))
        self.assertEqual(tint_of(body), (pa.MARK_DARK, pa.WHEEL_PLATE_ALPHA))
        tag = pa.shape_tag(self.made, self.plate)                          # one outline, drawn large
        outline = pa.shape_polygon(self.made[tag[1]:tag[2]])
        self.assertEqual(len(outline), 96)
        self.assertAlmostEqual(max(math.hypot(x, y) for x, y in outline) / 20, pa.WHEEL_UNIT, delta=0.05)
        # in use: no scan lines, the edge and the outline cool grey
        self.assertEqual(next(f for f in used if f['depth'] == 3)['cx'][0][3], 0)
        self.assertEqual(tint_of(next(f for f in used if f['depth'] == 1 and f['move']))[0], pa.WHEEL_ACTIVE)
        self.assertEqual(next(f for f in used if f['depth'] == 7)['cx'][1][:3], pa.WHEEL_ACTIVE)
        # pointed at: the game's disc and glow only change the plate (no second thing at their depths), the edge white
        white, dark = (next(f for f in pointed if f['depth'] == d) for d in (1, 2))
        self.assertTrue(white['move'] and dark['move'] and 'char' not in white and 'char' not in dark and 'matrix' not in white)
        self.assertEqual(tint_of(white), (pa.WHEEL_WHITE, 112))
        self.assertEqual(tint_of(dark), (pa.MARK_DARK, pa.WHEEL_PLATE_ALPHA))
        self.assertEqual(next(f for f in pointed if f['depth'] == 3)['cx'][0][3], 0)
        self.assertEqual(next(f for f in pointed if f['depth'] == 5)['cx'][1][:3], pa.WHEEL_WHITE)

    def test_selection_is_a_hollow_outline(self):
        wedge = frames_of(self.made, self.ids['wedge'])[0][0]
        self.assertEqual((wedge['char'], scale_of(wedge)), (self.plate + 1, pa.WHEEL_CHOSEN))
        self.assertGreater(pa.WHEEL_CHOSEN, pa.WHEEL_EDGE)
        wheel = frames_of(self.made, self.ids['wheel'])[0]
        self.assertEqual(next(f for f in wheel if f.get('name') == b'selectWedge0')['cx'], ((0, 0, 0, 256), pa.WHEEL_WHITE + (0,)))
        tag = pa.shape_tag(self.made, wedge['char'])
        outline = pa.shape_polygon(self.made[tag[1]:tag[2]])
        self.assertAlmostEqual(max(math.hypot(x, y) for x, y in outline) / 20, pa.WHEEL_RING[0] + pa.WHEEL_RING[1] / 2, delta=0.1)

    def test_the_four_slots_are_the_same_plates_and_flash_white_not_red(self):
        rest, flash, fade = frames_of(self.made, self.ids['slot'])[:3]
        under = next(f for f in rest if f['depth'] == 1)
        self.assertEqual((under['char'], scale_of(under), under['matrix'][4:]), (self.plate, pa.WHEEL_EDGE, (0, -80)))   # about the figure
        inner = frames_of(self.made, self.ids['line'])[0][0]
        self.assertEqual((inner['char'], scale_of(inner), inner['matrix'][4:]), (self.plate, pa.WHEEL_BODY, (0, -80)))
        first = next(f for f in flash if f['depth'] == 1)['cx']
        self.assertEqual(first[0], (0, 0, 0, 192))                         # as much there as the game's flash was
        self.assertTrue(all(abs(a - b) <= 8 for a, b in zip(first[1][:3], pa.WHEEL_WHITE)), first)
        later = next(f for f in fade if f['depth'] == 1)['cx']
        self.assertEqual((later[0][3], later[1][:3]), (230, tuple(round(w + (c - w) * (1 - 0 / 255)) for w, c in zip(pa.WHEEL_WHITE, pa.LINE))))
        for frame in (flash, fade):                                        # the outline: the dark plate, never lighter
            cx = next(f for f in frame if f['depth'] == 2)['cx']
            self.assertEqual((cx[0][:3], cx[1][:3]), ((0, 0, 0), pa.MARK_DARK))
            self.assertLessEqual(cx[0][3], pa.WHEEL_PLATE_ALPHA)
        for frame in (rest, flash, fade):
            for f in frame:
                self.assertFalse(f.get('cx') and f['cx'][1] and f['cx'][1][0] > 150 and f['cx'][1][1] < 60, f)   # no red left

    def test_a_wheel_laid_out_otherwise_stays(self):
        other, _ = wheel_movie(ring_free=False)
        self.assertEqual(pa.patch_powers(other), other)
        self.assertEqual(pa.patch_powers(movie()), movie())                # a HUD without a wheel
        self.assertEqual(pa.patch_powers(self.made), self.made)            # done once

    def test_the_figures_are_bone_without_their_glow(self):
        from PIL import Image
        game = Image.new('RGBA', (4, 1))
        for x, c in enumerate(((0, 0, 0, 255), (20, 20, 20, 200), (230, 220, 200, 120), (0, 0, 0, 0))):
            game.putpixel((x, 0), c)
        made = pa._bone_figure(game)(game.copy())
        self.assertEqual(made.getpixel((0, 0)), pa.LINE + (255,))          # the black figure: bone
        self.assertEqual(made.getpixel((1, 0)), pa.LINE + (200,))
        self.assertEqual(made.getpixel((2, 0))[3], 0)                      # its pale glow: gone
        self.assertEqual(made.getpixel((3, 0))[3], 0)
        for name in ('I9', 'IB', 'ID', 'IF', 'I11', 'I13', 'I15', 'I17', 'I19', 'I21'):
            self.assertIs(pa.ALPHA_FILTERS[f'protohud__{name}.dds'], pa._bone_figure)
        ring = Image.new('RGBA', (1, 1), (220, 30, 20, 180))
        r, g, b, a = pa._active_ring(ring)(ring.copy()).getpixel((0, 0))
        self.assertTrue(a == 180 and (r,g,b) == tuple(220*c//255 for c in pa.WHEEL_ACTIVE), (r, g, b, a))


HEAD_MENU = b'GFX\x08' + b'\0\0\0\0' + b'\x08\0' + struct.pack('<HH', 0x1e00, 1)


def main_menu(free=True):
    """The main menu's main timeline as the game's: the logo and its glow shown and gone, a
    column, the bracket (mcMenu), the column's second copy, the buttons down the left."""
    S = 65536
    head = b'GFX\x08' + b'\0\0\0\0' + b'\x08\0' + struct.pack('<HH', 0x1e00, 1)
    body = shape(FLAT) + sprite(60, place(1, FLAT))
    clear, shown = ((256, 256, 256, 0), None), ((256, 256, 256, 256), None)
    body += placed(17, 60, (1.16 * S, S, 0, 0, 12802, 7204), cx=shown) + placed(19, 60, (1.16 * S, 1.13 * S, 0, 0, 12692, 7394), cx=shown)
    body += placed(21, 60, (S, S, 0, 0, 6089, 7114), cx=shown) + placed(23, 60, (S, S, 0, 0, 3246, 7088), name=b'mcMenu')
    body += placed(25, 60, (S, S, 0, 0, 3382, 7134), cx=shown)
    for i, name in enumerate((b'mcBtnDev', b'mcBtnQuit', b'mcBtnSwitchProfile', b'mcBtnExtra', b'mcBtnOptions', b'mcBtnContinue', b'mcBtnNew')):
        body += placed(27 + i, 60, (S, S, 0, 0, 5517, 7795 - 582 * max(0, i - (1 if i > 1 else 0))), name=name)
    if not free:
        body += placed(26, 60, (S, S, 0, 0, 0, 0))
    a = pm.Asm()
    a.push('title', pa.MAIN_TITLE); a.op('SetVariable')
    body += pm.tag(12, a.bytes() + b'\0')
    body += SHOW + placed(17, None, None, cx=clear, move=1) + placed(19, None, None, cx=clear, move=1) + SHOW
    return pm.with_length(head + body + END)


class Clip(dict):
    """A movie clip for run_as: its members, and the frames it was sent to."""
    def __init__(self, **members):
        super().__init__(members)
        self.sent = []


def run_as(code, this):
    """Runs a DoAction's ActionScript 2 (the ops the main menu's scripts use) with `this` as the
    clip it is in (its '_parent' a Clip of the others, its variables its own)."""
    steps = pm.actions(code, 0, len(code), [])
    at = {offset: i for i, (offset, *_) in enumerate(steps)}
    stack, i = [], 0
    while i < len(steps):
        offset, op, body, length, values = steps[i]
        i += 1
        if op == 0:
            break
        elif op == 0x96:
            stack += values
        elif op == 0x17:
            stack.pop()
        elif op == 0x1C:
            name = stack.pop()
            stack.append(this if name == 'this' else this.get(name, pm.UNDEF))
        elif op == 0x1D:
            v = stack.pop(); this[stack.pop()] = v
        elif op == 0x4E:
            name = stack.pop(); stack.append(stack.pop().get(name, pm.UNDEF))
        elif op == 0x4F:
            v = stack.pop(); name = stack.pop(); stack.pop()[name] = v
        elif op == 0x49:
            b, a = stack.pop(), stack.pop(); stack.append(a == b and type(a) is type(b) or (a is b))
        elif op == 0x12:
            stack.append(not stack.pop())
        elif op == 0x0B:
            b, a = stack.pop(), stack.pop(); stack.append(a - b)
        elif op == 0x0C:
            b, a = stack.pop(), stack.pop(); stack.append(a * b)
        elif op == 0x47:
            b, a = stack.pop(), stack.pop(); stack.append(a + b)
        elif op == 0x52:
            name, obj, n = stack.pop(), stack.pop(), stack.pop()
            args = [stack.pop() for _ in range(int(n))]
            obj.sent.append((name, *args)); stack.append(pm.UNDEF)
        elif op in (0x99, 0x9D):
            jump = struct.unpack('<h', code[body:body + 2])[0]
            if op == 0x99 or stack.pop():
                i = at[body + 2 + jump]
        else:
            raise AssertionError(f'op {op:#x} not run here')
    return this


def settled(frames):
    """{depth: fields} of a timeline's places taken together to its end (a move's fields over the place's)."""
    out = {}
    for frame in frames:
        for f in frame:
            out[f['depth']] = {**out.get(f['depth'], {}), **f} if f.get('move') else dict(f)
    return out


class MainMenuTests(unittest.TestCase):
    """The main menu in the alpha's layout (patch_main_menu)."""

    def setUp(self):
        self.game = main_menu()
        self.made = pa.patch_main_menu(self.game)
        self.frames = frames_of(self.made)

    def at(self, name=None, depth=None, frame=0):
        return next(f for f in self.frames[frame] if (name and f.get('name') == name) or (depth is not None and f['depth'] == depth))

    def test_the_list_is_on_the_left_one_row_under_the_other(self):
        left, top, step = pa.MAIN_LIST
        dx, dy = pb.MAIN_TEXT
        for row, names in enumerate(pa.MAIN_ROWS):
            for name in names:
                f = self.at(name.encode())
                self.assertAlmostEqual(f['matrix'][4] / 20 + dx, left, delta=0.06, msg=name)        # its text's left edge
                self.assertAlmostEqual(f['matrix'][5] / 20 + dy, top + row * step, delta=0.06, msg=name)
                self.assertEqual(f['matrix'][:2], (65536, 65536))
        self.assertTrue(80 < left < 300 and 250 < top < 400)

    def test_the_logo_stays_over_the_list_and_the_bracket_and_the_columns_are_not_shown(self):
        logo = self.at(depth=17)
        self.assertAlmostEqual(logo['matrix'][4] / 20, pa.MAIN_LOGO[0], delta=0.06)
        self.assertAlmostEqual(logo['matrix'][5] / 20, pa.MAIN_LOGO[1], delta=0.06)
        self.assertAlmostEqual(logo['matrix'][1] / 65536, pa.MAIN_LOGO[2], places=3)
        self.assertEqual(self.at(depth=17, frame=1)['cx'], ((256, 256, 256, 256), None))            # at rest: there (the game's: gone)
        self.assertLess(pa.MAIN_LOGO[1] + 40 * pa.MAIN_LOGO[2], pa.MAIN_LIST[1] + pa.MAIN_PICK[2])  # above the list
        glow = self.at(depth=19)                                                                    # the glow goes with it
        self.assertAlmostEqual(glow['matrix'][4] / 20 - logo['matrix'][4] / 20, (12692 - 12802) / 20 * pa.MAIN_LOGO[2] / 1.16, delta=0.1)
        for depth in (21, 23, 25):
            self.assertEqual(self.at(depth=depth)['cx'][0][3], 0, depth)

    def test_return_without_main_intro_still_shows_the_logo(self):
        # The retail movie first places the logo during MAIN_INTRO.
        logo = (image(34, 'protomainmenu__I22.dds') + shape(35, 34) +
                sprite(36, place(1, 35)) + place(17, 36, (6000, 3680)))
        fade = placed(17, None, None, cx=SHOWN, move=1)
        late = pm.with_length(HEAD_MENU + SHOW + logo + SHOW + fade + SHOW + END)
        early = pa._logo_on_first_frame(late)
        self.assertEqual(early, pm.with_length(HEAD_MENU + logo + SHOW + SHOW + fade + SHOW + END))
        self.assertEqual(pa._logo_on_first_frame(early), early)
        other = late.replace(b'__I22.dds', b'__I25.dds')
        self.assertEqual(pa._logo_on_first_frame(other), other)

    def test_the_title_is_not_shown(self):
        self.assertIn(pa.MAIN_TITLE.encode(), self.game)
        self.assertNotIn(pa.MAIN_TITLE.encode(), self.made)

    def test_the_chosen_rows_plate_follows_the_lit_button_under_the_buttons(self):
        pick = self.at(name=b'mcAlphaPick')
        self.assertEqual(pick['depth'], pa.MAIN_FREE[0])
        self.assertTrue(23 < pick['depth'] < 27)                                                    # over the bracket, under the buttons
        self.assertEqual(pick['matrix'][4:], (0, 0))
        frames = frames_of(self.made, pick['char'])
        self.assertEqual(len(frames), 3)                                                            # two shown (and the end)
        plate = frames[0][0]['char']
        x0, x1, y0, y1 = pa.shape_bounds(self.made, plate)
        dx, dy = pb.MAIN_TEXT
        self.assertEqual((x0, x1), pa.MAIN_PICK[:2])                                                # on the screen
        self.assertEqual((y0, y1), (pa.MAIN_PICK[2] + dy, pa.MAIN_PICK[3] + dy))                    # from the button's place
        self.assertTrue(x0 < pa.MAIN_LIST[0] < x1)
        # its script, every frame: the lit button found by its frame, the plate eased to it
        tag = [(c, b, e) for c, _, b, e in pm.tags(self.made, pm.movie_start(self.made), len(self.made)) if c == 39
               and struct.unpack_from('<H', self.made, b)[0] == pick['char']][0]
        code = [self.made[b:e] for c, _, b, e in pm.tags(self.made, tag[1] + 4, tag[2]) if c == 12]
        self.assertEqual(len(code), 2)
        for name in (n for row in pa.MAIN_ROWS for n in row):
            self.assertIn(name.encode() + b'\0', code[0])
        for word in (b'_currentframe', b'_parent', b'_visible', b'_y'):
            self.assertIn(word + b'\0', code[0])

    def test_the_island_with_the_virus_going_over_its_streets(self):
        import test_proto_alpha_screens as screens
        made = pa.patch_main_menu(self.game, screens.map_movie())
        island = next(f for f in frames_of(made)[0] if f['depth'] == pa.MAIN_FREE[1])
        self.assertEqual(island['matrix'][4:], tuple(round(v * 20) for v in pa.MAIN_CITY[:2]))
        self.assertLess(island['depth'], 17)                                                        # under the logo and the list
        first = settled(frames_of(made, island['char']))                                       # as it stands once come in
        n = len(pa.MAIN_SPREAD) + 1
        city = first[n + 2]                                                                         # over the spreads and the scan
        self.assertEqual(city['cx'], (pa.MAIN_CITY_TINT, None))
        self.assertFalse(any('clip' in f for f in first.values()))                                  # no mask: the game's menus showed nothing under one
        self.assertEqual(city['matrix'][:2], (round(pa.MAIN_CITY[2] * 65536),) * 2)
        x0, x1, y0, y1 = pa.shape_bounds(made, city['char'])
        k = pa.MAIN_CITY[2]
        self.assertAlmostEqual(city['matrix'][4] / 20 + (x0 + x1) / 2 * k, 0, delta=0.1)          # the island's middle on the place's
        self.assertAlmostEqual(city['matrix'][5] / 20 + (y0 + y1) / 2 * k, 0, delta=0.1)
        for i, spread in enumerate(pa.MAIN_SPREAD + (pa.MAIN_ARMY,)):
            frames = frames_of(made, first[1 + i]['char'])
            self.assertEqual(len(frames) - 1, sum(spread[2:5]))                                     # grows, stays, fades, over again
            alphas = [f['cx'][0][3] for frame in frames[:-1] for f in frame]
            self.assertEqual(max(alphas), pa.MAIN_SPREAD_ALPHA)
            self.assertLess(min(alphas), 4)
        scan = frames_of(made, first[n + 1]['char'])
        self.assertEqual(len(scan) - 1, sum(pa.MAIN_SCAN[:2]))
        # the game's frame: its bars over the menu's top and bottom (to y 67 and from 641) clear
        gx0, gx1, gy0, gy1 = -299.1, 314.7, -500.7, 646.15
        half = (gy1 - gy0) / 2 * k + pa.MAIN_EDGE * 1.1
        self.assertTrue(pa.MAIN_CITY[1] - half > 67 and pa.MAIN_CITY[1] + half < 641)
        marks = [first[d] for d in sorted(first) if d > n + 2][:len(pa.MAIN_MARKS)]
        self.assertEqual(len(marks), len(pa.MAIN_MARKS))
        # without the map: the marks and the brackets alone
        alone = settled(frames_of(self.made, self.at(depth=pa.MAIN_FREE[1])['char']))
        self.assertEqual(len(alone), len(pa.MAIN_MARKS) + 2)                                        # and the scan of the coming in
        self.assertTrue(pa.has_main_menu(self.made))
        self.assertFalse(pa.has_main_menu(self.game))

    def test_a_lead_goes_from_the_chosen_row_to_its_place_on_the_island(self):
        lead = self.at(name=pa.MAIN_LEAD_NAME.encode())
        self.assertEqual(lead['depth'], pa.MAIN_FREE[2])
        self.assertTrue(pa.MAIN_FREE[1] < lead['depth'] < 27)                                      # over the island, under the buttons
        frames = frames_of(self.made, lead['char'])
        self.assertEqual(len(frames) - 1, 1 + len(pa.MAIN_ROWS))                                     # none, then a row each
        self.assertEqual(frames[0], [])
        leads = [frame[-1]['char'] for frame in frames[1:-1]]
        self.assertEqual(len(set(leads)), len(pa.MAIN_ROWS))                                        # each another: drawn again
        first, second, close, width, size = pa.MAIN_LEAD
        left, top, step = pa.MAIN_LIST
        for row, char in enumerate(leads):
            steps = frames_of(self.made, char)
            self.assertEqual(len(steps) - 1, first + second + close + 1)
            whole = {}
            for frame in steps[:-1]:
                for f in frame:
                    whole[f['depth']] = {**whole.get(f['depth'], {}), **f}
            y = top + row * step + (pa.MAIN_PICK[2] + pa.MAIN_PICK[3]) / 2
            out = whole[1]['matrix']
            self.assertEqual(out[4:], (round(pa.MAIN_PICK[1] * 20), round(y * 20)))                 # from the plate's edge
            self.assertAlmostEqual(out[0] / 65536, pa.MAIN_ELBOW - pa.MAIN_PICK[1], delta=0.01)      # to the elbow
            sight = whole[4]['matrix']
            site = pa.MAIN_SITES[min(row, len(pa.MAIN_SITES) - 1)]
            self.assertEqual(sight[4:], (round(site[0] * 20), round(site[1] * 20)))
            self.assertEqual(sight[:4], (65536, 65536, 0, 0))                                          # closed: as drawn, straight
            on = whole[2]['matrix']                                                                  # the second part: towards the place
            dx, dy = site[0] - pa.MAIN_ELBOW, site[1] - y
            end = (on[4] / 20 + on[0] / 65536, on[5] / 20 + on[2] / 65536)
            self.assertAlmostEqual(math.hypot(site[0] - end[0], site[1] - end[1]), size * 1.05, delta=0.05)
            tags = [(c, b, e) for c, _, b, e in pm.tags(self.made, pm.movie_start(self.made), len(self.made)) if c == 39
                    and struct.unpack_from('<H', self.made, b)[0] == char][0]
            self.assertIn(pm.tag(12, b'\x07\0'), self.made[tags[1]:tags[2]])                     # it stops when drawn
        # each place is one of the island's marks, as city_tags puts them with the game's map
        cx, cy, k = pa.MAIN_CITY
        ox, oy = -(-299.1 + 314.7) / 2 * k, -(-500.7 + 646.15) / 2 * k
        marks = {(round(cx + x * k + ox, 1), round(cy + y * k + oy, 1)) for (x, y), _ in pa.MAIN_MARKS}
        self.assertEqual(set(pa.MAIN_SITES), marks)
        # the plate's script goes to the row's frame
        pick = self.at(name=b'mcAlphaPick')
        self.assertIn(b'gotoAndStop\0', self.made)
        self.assertIn(pa.MAIN_LEAD_NAME.encode() + b'\0', self.made)

    def test_the_plates_script_follows_the_lit_button_and_sends_the_lead_to_its_row(self):
        pick = self.at(name=b'mcAlphaPick')
        tag = [(b, e) for c, _, b, e in pm.tags(self.made, pm.movie_start(self.made), len(self.made)) if c == 39
               and struct.unpack_from('<H', self.made, b)[0] == pick['char']][0]
        code = [self.made[b:e] for c, _, b, e in pm.tags(self.made, tag[0] + 4, tag[1]) if c == 12][0]
        names = [n for row in pa.MAIN_ROWS for n in row]
        buttons = {n: Clip(_currentframe=1, _y=100.0 + 40 * i) for i, n in enumerate(names)}
        lead = Clip()
        parent = Clip(**buttons, **{pa.MAIN_LEAD_NAME: lead})
        this = Clip(_parent=parent, _y=0.0, _visible=True)
        this['this'] = this
        run_as(code, this)                                                  # none lit: hidden, the lead empty
        self.assertFalse(this['_visible'])
        self.assertEqual(lead.sent, [('gotoAndStop', 1)])
        buttons['mcBtnOptions']['_currentframe'] = 2
        run_as(code, this)                                                  # lit: there at once, the lead to its row
        self.assertTrue(this['_visible'])
        self.assertEqual(this['_y'], buttons['mcBtnOptions']['_y'])
        self.assertEqual(lead.sent[-1], ('gotoAndStop', 2 + 2))
        run_as(code, this)
        self.assertEqual(len(lead.sent), 2)                                 # not sent again while it stays
        buttons['mcBtnOptions']['_currentframe'] = 1
        buttons['mcBtnSwitchProfile']['_currentframe'] = 2                  # the quit's row
        y0 = this['_y']
        run_as(code, this)                                                  # eased a part of the way
        target = buttons['mcBtnSwitchProfile']['_y']
        self.assertAlmostEqual(this['_y'], y0 + (target - y0) * pa.MAIN_PICK_EASE)
        self.assertEqual(lead.sent[-1], ('gotoAndStop', 4 + 2))
        for _ in range(60):
            run_as(code, this)
        self.assertAlmostEqual(this['_y'], target, places=3)

    def test_the_island_comes_in_and_stops(self):
        import test_proto_alpha_screens as screens
        made = pa.patch_main_menu(self.game, screens.map_movie())
        char = next(f for f in frames_of(made)[0] if f['depth'] == pa.MAIN_FREE[1])['char']
        frames = frames_of(made, char)
        total, start, sweep, close, pop = pa.MAIN_INTRO
        self.assertEqual(len(frames) - 1, total)
        n = len(pa.MAIN_SPREAD) + 1
        first = {f['depth']: f for f in frames[0]}
        self.assertEqual(first[n + 2]['cx'][0][3], 0)                                               # the streets: not yet
        self.assertTrue(all(first[d]['cx'][0][3] == 0 for d in range(1, n + 1)))                    # nor the virus
        self.assertNotIn(n + 1, first)                                                              # the scan's round: at the end
        self.assertIn(n + 1, {f['depth'] for f in frames[total - 1]})
        # the marks pop up one by one, from the top down as the scan reaches them
        comes = {}
        for i, frame in enumerate(frames):
            for f in frame:
                if 'char' in f and not f.get('move') and n + 2 < f['depth'] and f['depth'] not in comes:
                    comes[f['depth']] = i
        marks = sorted(comes)[:len(pa.MAIN_MARKS)]
        ys = [y for (_, y), _ in pa.MAIN_MARKS]
        order = [comes[d] for d in marks]
        self.assertEqual(sorted(range(len(ys)), key=lambda i: (order[i], ys[i])), sorted(range(len(ys)), key=lambda i: ys[i]))
        self.assertTrue(all(start <= c <= total - 1 - pop for c in order))
        last = settled(frames)
        for d in marks:
            self.assertEqual(last[d]['matrix'][:2], (65536, 65536))                                 # popped back to its size
        # the bright scan is gone, and the sprite stops on its last frame
        tag = [(b, e) for c, _, b, e in pm.tags(made, pm.movie_start(made), len(made)) if c == 39
               and struct.unpack_from('<H', made, b)[0] == char][0]
        body = made[tag[0]:tag[1]]
        self.assertIn(pm.tag(12, b'\x07\0'), body)
        removed = [struct.unpack_from('<H', made, b)[0] for c, _, b, e in pm.tags(made, tag[0] + 4, tag[1]) if c == 28]
        self.assertEqual(len(removed), 1)
        self.assertGreater(last[removed[0]]['matrix'][5], 0)                                       # it went down
        self.assertEqual(pa._pop(0), 0.2)
        self.assertAlmostEqual(pa._pop(0.55), 1.3)
        self.assertAlmostEqual(pa._pop(1.0), 1.0)

    def test_a_spread_grows_and_fades_from_where_it_starts(self):
        spread = ((0, 0), 10.0, 10, 5, 4, 0)
        steps = pa._cycle(spread)
        self.assertEqual(len(steps), 19)
        self.assertAlmostEqual(steps[0][0], 0.15)
        self.assertTrue(all(a <= b for (a, _), (b, _) in zip(steps[:10], steps[1:11])))
        self.assertEqual(steps[12], (1.0, 256))
        self.assertLess(steps[-1][1], 256 // 4)
        self.assertEqual(pa._cycle(spread[:5] + (7,)), steps[7:] + steps[:7])

    def test_a_styled_shape_has_its_fills_and_bounds(self):
        body = pa.styled_shape(7, [(1, 2, 3, 4), (5, 6, 7, 8)], [(1.5, (9, 9, 9, 9))],
                               [([(0, 0), (200, 0), (200, 100), (0, 100)], 1, 0, 1), ([(20, 20), (40, 20), (40, 40)], 0, 1, 0)])
        data = pm.with_length(HEAD_MENU + pm.tag(32, body) + END)
        self.assertEqual(pa.shape_bounds(data, 7), (0, 10, 0, 5))
        self.assertIn(b'\0\x01\x02\x03\x04\0\x05\x06\x07\x08', body)
        self.assertIn(struct.pack('<H', 30) + bytes((9, 9, 9, 9)), body)

    def test_a_menu_laid_out_otherwise_is_left(self):
        with self.assertRaises(ValueError):
            pa.patch_main_menu(main_menu(free=False))
        with self.assertRaises(ValueError):
            pa.patch_main_menu(self.made)                                                           # done once
        with self.assertRaises(ValueError):
            pa.patch_main_menu(movie())


class MarksTests(unittest.TestCase):
    """Check silhouettes at the size the game actually uses, after BC3 encoding."""

    @staticmethod
    def mark(kind, side=32):
        from PIL import Image
        blank = Image.new('RGBA', (side, side))
        texture = pa._map_filter(kind)(blank)(blank.copy())
        return Image.frombytes('RGBA', texture.size, pb._bc3_small(texture), 'bcn', 3)

    def test_both_maps_share_event_and_objective_art(self):
        names = {k[len('hud_minimap_'):-len('_diffuse.dds')] for k in pa.MINIMAP_MARKS}
        self.assertEqual(names, set(pb.MINIMAP_ICONS) | {'enemystriketeam', 'enemyhelicopter',
                         'enemylarge', 'enemysmall', 'base', 'hive', 'base_upgrades', 'hive_upgrades'})
        self.assertEqual(set(pa.PERMANENT_FILTERS), set(pa.MINIMAP_MARKS) | set(pa.POPUP_PANELS))
        self.assertEqual(set(pa.PAUSE_MARKS), set(pb.MAP_ICONS) | {'I7'})
        self.assertEqual(set(pa.PAUSE_MARKS.values()) - names, {'radio'})
        self.assertEqual(pa.PAUSE_MARKS['I7'], 'objective_kill')
        self.assertEqual(pa.PAUSE_MARKS['I13'], 'objective_mission')
        self.assertEqual(pa.PAUSE_MARKS['I33'], 'event_kill')

    def test_one_and_two_chevrons_stay_separate_at_radar_scale(self):
        from PIL import Image
        import re
        for kind, count in (('enemysmall', 1), ('enemylarge', 2)):
            im = self.mark(kind)
            for size in (32, 14):
                reduced = im.resize((size, size), Image.LANCZOS)
                def column(x):
                    return ''.join('x' if r > 155 and a > 130 and r > 2 * b else '-'
                                   for r, _, b, a in (reduced.getpixel((x, y)) for y in range(size)))
                centre = column(size // 2)
                self.assertEqual(len(re.findall('x+', centre)), count)
                self.assertLess(column(size // 2 - size // 6).find('x'), centre.find('x'))
                self.assertIn('x', column(size // 2 - size // 6))

    def test_enemy_types_keep_four_distinct_silhouettes(self):
        shapes = set()
        for kind in ('enemylarge', 'enemysmall', 'enemyhelicopter', 'enemystriketeam'):
            im = self.mark(kind)
            mask = im.getchannel('A').point(lambda a: 255 if a >= 128 else 0)
            shapes.add(mask.tobytes())
            self.assertEqual(mask.getpixel((0, 0)), 0)
            pixels = (im.getpixel((x, y)) for x in range(32) for y in range(32))
            self.assertGreater(sum(1 for r, _, _, a in pixels if a > 200 and r < 50), 24)
        self.assertEqual(len(shapes), 4)

    def test_sites_keep_their_upgrade_tabs(self):
        for kind in ('hive', 'base'):
            self.assertLess(self.mark(kind).getpixel((29, 3))[3], 40)
            self.assertGreater(self.mark(kind + '_upgrades').getpixel((29, 3))[3], 210)

    def test_mission_and_event_reverse_the_ink(self):
        for side in (32, 128):
            star = self.mark('objective_mission', side)
            event = self.mark('event_goto', side)
            mid = side // 2
            self.assertLess(star.getpixel((mid, mid))[0], 60)
            self.assertGreater(event.getpixel((mid, mid))[0], 205)
            self.assertGreater(star.getpixel((int(side * .77), mid))[0], 205)
            self.assertLess(event.getpixel((int(side * .77), mid))[0], 60)
            for im in (event, star):
                self.assertEqual(im.getpixel((0, 0))[3], 0)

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


class GradeTests(unittest.TestCase):
    """Reference math for the alpha daylight shader."""

    ROOT = Path(__file__).resolve().parents[1] / 'gpu/shadps4/video_core'
    W = (0.2126, 0.7152, 0.0722)

    @classmethod
    def grade(cls, c, amount=1.0):
        step = lambda a, b, v: (lambda t: t * t * (3 - 2 * t))(min(1.0, max(0.0, (v - a) / (b - a))))
        mix = lambda p, q, t: [u + (v - u) * t for u, v in zip(p, q)]
        luma = lambda v: sum(a * b for a, b in zip(v, cls.W))
        k = [min(1.0, max(0.0, v)) for v in c]
        l = luma(k)
        sun = step(0.17,0.64,l)
        sky = step(0.30,0.68,l) * step(0.025,0.16,k[2]-k[0])
        y = l*(1.16-0.16*l) + 0.033*(1-l)
        light = mix((0.99,0.985,1.05),(1.13,1.025,0.855),sun)
        light = mix(light,(1.035,1.02,0.94),step(0.64,0.98,l))
        sat = 0.63 + 0.33 * step(0.27,0.74,max(k)-min(k))
        g = [(y+(v-l)*sat)*w for v,w in zip(k,light)]
        g = mix(g,[(0.50+0.50*y)*v for v in (1,0.985,0.926)], sky)
        g = mix(g,k,step(0.84,0.99,min(k)))
        return tuple(min(1.0, max(0.0, a + (b - a) * amount)) for a, b in zip(c, g))

    def test_the_shader_has_the_grade_done_here(self):
        frag = (self.ROOT / 'host_shaders/post_process.frag').read_text()
        block = frag[frag.index('if (pp.alpha > 0.0) {'):frag.index('if (pp.curve > 0.0) {')]
        for piece in ('smoothstep(0.17, 0.64, l)', 'mix(0.63, 0.96, pigment)',
                      'vec3(1.13, 1.025, 0.855)', 'vec3(1.0, 0.985, 0.926)', 'c = mix(c, g, pp.alpha)'):
            self.assertIn(piece, block)
        self.assertIn('(0.09 + 0.30 * diagonal) * pp.alpha', frag)
        presenter = (self.ROOT / 'renderer_vulkan/vk_presenter.cpp').read_text()
        self.assertIn('pp_settings.bloom = mix < 0.01f ? 0.0f : 0.58f * mix;', presenter)

    def test_neutral_shade_amber_sun_and_white_hud(self):
        for v in (0.06, 0.14, 0.95, 1.0):
            rgb = self.grade((v,) * 3)
            self.assertLess(max(rgb) - min(rgb), 0.025)
        for v in (0.45, 0.60):
            r, g, b = self.grade((v,) * 3)
            self.assertTrue(r > g > b and 0.065 < r - b < 0.22)
        self.assertLess(max(self.grade((0.0,) * 3)),0.035)

    def test_the_sky_is_a_pale_haze_and_things_still_read_as_themselves(self):
        hue = lambda c: __import__('colorsys').rgb_to_hsv(*c)[0] * 360
        sat = lambda c: __import__('colorsys').rgb_to_hsv(*c)[1]
        sky = self.grade((0.45, 0.60, 0.85))                                  # the sky: the footage's pale yellow haze, not blue
        self.assertTrue(sky[0] > sky[1] > sky[2] > 0.45 and 36 < hue(sky) < 60 and sat(sky) < 0.45, sky)
        car = self.grade((0.10, 0.20, 0.45))                                  # a blue car is still the bluest thing about
        self.assertTrue(car[2] > car[1] > car[0] and 195 < hue(car) < 235, car)
        sign = self.grade((0.15, 0.45, 0.20))                                 # a green sign green
        self.assertTrue(sign[1] > max(sign[0], sign[2]) + 0.14 and 90 < hue(sign) < 130, sign)
        taxi = self.grade((0.85, 0.70, 0.10))                                 # a taxi yellow
        self.assertTrue(40 < hue(taxi) < 55, taxi)
        blood = self.grade((0.55, 0.05, 0.05))                                # blood red
        self.assertTrue(hue(blood) < 10 or hue(blood) > 350, blood)
        # (b123 put all four within 25 degrees of orange.)

    def test_it_is_lighter_than_the_game_and_laid_on_by_the_amount(self):
        luma = lambda v: sum(a * b for a, b in zip(v, self.W))
        for grey, low, high in ((0.15, 0.18, 0.22), (0.30, 0.35, 0.41), (0.45, 0.50, 0.62)):
            self.assertTrue(low < luma(self.grade((grey, grey, grey))) < high, grey)   # the footage's lighter middle tones
        self.assertLess(luma(self.grade((0.04, 0.04, 0.04))), 0.081)          # shadow detail stays visible
        self.assertEqual(self.grade((0.3, 0.5, 0.7), 0.0), (0.3, 0.5, 0.7))   # none of it: the game's picture
        half, full, c = self.grade((0.45, 0.45, 0.45), 0.6), self.grade((0.45, 0.45, 0.45)), (0.45, 0.45, 0.45)
        for i in range(3):                                                    # the evening's 0.6: that far on the way
            self.assertAlmostEqual(half[i], c[i] + 0.6 * (full[i] - c[i]), places=6)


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
