#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The alpha mod's HUD (scripts/proto_alpha.py): the minimap in the bottom left corner on its
plate (the map's mask redrawn as the plate's outline, a dark plate under the map, the map no
longer see-through), the health bar and the discs off the screen, the overlay's picture larger
for the thorns; and its pictures (the plate's rim and the line with four thorns, the plate, the
map as white streets on near black). The movie here is made up: the HUD's parts, placed and named
as the game's."""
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

RING_PICTURE, BEHIND_PICTURE = 1, 2
RING, FLAT, BEHIND, MASK = 20, 21, 22, 23
OVERLAY, LINES, MINIMAP, HEALTH, LOOKS, AWARE = 30, 31, 40, 50, 60, 61
RED_LIGHT = ((0, 0, 0, 102), (153, 0, 0, 0))     # the game's place of the lines behind its map


def sized_shape(char, bitmap, bounds):
    """A picture's shape with bounds (x0, x1, y0, y1 in the HUD's units), as the game's."""
    w = pb._BitWriter()
    values = [round(v * 20) for v in bounds]
    n = pb._nbits(*values)
    w.u(n, 5)
    for v in values:
        w.s(v, n)
    fill = b'\x40' + struct.pack('<H', bitmap) + pb._matrix(20, 20, 0, 0)
    return pm.tag(2, struct.pack('<H', char) + w.bytes() + b'\x01' + fill + b'\0' + b'\x10' + b'\0')


def movie(masks=1):
    head = b'GFX\x08' + b'\0\0\0\0' + b'\x08\0' + struct.pack('<HH', 0x1e00, 1)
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
            + sprite(HEALTH, place(1, FLAT)) + sprite(LOOKS, place(1, FLAT)) + sprite(AWARE, place(1, FLAT))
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
        self.assertLess(pa.MINIMAP_CENTRE[0] + max(xs), 180)
        self.assertGreater(pa.MINIMAP_CENTRE[1] + min(ys), 500)
        self.assertLess(pa.MINIMAP_CENTRE[1] + max(ys), 700)

    def test_the_health_bar_and_the_discs_are_off_the_screen(self):
        for name in pa.GONE:
            tx, ty = self.root[name]['matrix'][4:]
            self.assertLess(tx / 20, -2000, name)
            self.assertLess(ty / 20, -2000, name)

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


class OutlineTests(unittest.TestCase):
    def test_the_plate_is_taller_than_wide_with_straight_sides(self):
        points = pa.outline()
        xs, ys = zip(*points)
        self.assertAlmostEqual(max(xs) - min(xs), 114, delta=4)
        self.assertAlmostEqual(max(ys) - min(ys), 142, delta=4)
        self.assertAlmostEqual(max(abs(x) for x in xs), pa.PLATE_HALF, delta=1.5)
        # clockwise on the screen (y down), and convex: every turn the same way
        turns = []
        for i in range(len(points)):
            (x0, y0), (x1, y1), (x2, y2) = points[i - 1], points[i], points[(i + 1) % len(points)]
            turns.append((x1 - x0) * (y2 - y1) - (y1 - y0) * (x2 - x1))
        self.assertTrue(all(t >= -1e-6 for t in turns))
        self.assertEqual(pa.outline(0.5), [(x * 0.5, y * 0.5) for x, y in points])

    def test_a_shape_of_straight_edges_reads_back(self):
        points = [(-1234, -900), (800, -1500), (1700, 20), (40, 1999), (-1500, 300)]
        body = pa.polygon_shape(7, points)
        self.assertEqual(struct.unpack_from('<H', body)[0], 7)
        self.assertEqual(pa.shape_polygon(body), points)
        self.assertIsNone(pa.shape_polygon(struct.pack('<H', 7) + b'\x08\0' + b'\x01\0\xff\xff\xff\0\x10\0'))

    def test_the_line_keeps_close_to_the_plate_and_runs_out_into_four_thorns(self):
        line = pa.frame_line()
        plate = pa.outline()
        far = {}
        for x, y in line:
            far[round(math.degrees(math.atan2(y, x)))] = math.hypot(x, y)
        reach = max(math.hypot(x, y) for x, y in line)
        for at, tip, _ in pa.THORNS:
            a = math.radians(at)
            nearest = min(math.hypot(x - tip * math.cos(a), y - tip * math.sin(a)) for x, y in line)
            self.assertLess(nearest, 1.0, at)               # the tip itself is a point of the line (the other thorns add a trace)
            self.assertLessEqual(tip, reach + 1e-6)
            self.assertLess(reach, 118)
        for degrees in (-60, 65, 140, -155):               # between the thorns: by the plate
            gap = far[degrees] - pa.reach(plate, degrees)
            self.assertTrue(pa.GAP <= gap < pa.GAP + 9, (degrees, gap))


class PictureTests(unittest.TestCase):
    def test_the_overlay_is_the_plates_rim_and_the_line_with_its_thorns(self):
        size = (512, 512)
        frame = pa._frame(size, (93, 93, 420, 420))
        self.assertEqual(frame.size, size)
        k = size[0] / (2 * pa.OVERLAY_HALF) / (pa.MINIMAP_SCALE * pa.OVERLAY_SCALE)   # pixels to a unit

        def at(x, y):
            return frame.getpixel((round(256 + x * k), round(256 + y * k)))
        self.assertEqual(at(0, 0)[3], 0)                                 # the map shows in the middle
        for x, y in pa.outline(0.80):                                    # ... and well toward the rim
            self.assertEqual(at(x, y)[3], 0)
        for x, y in pa.outline(pa.CLIP):                                 # the rim covers the mask's edge all round
            r, g, b, a = at(x, y)
            self.assertTrue(a > 215 and max(r, g, b) < 130, (x, y, r, g, b, a))
        for direction, tip, _ in pa.THORNS:                              # the thorns: pale, to their tips
            a = math.radians(direction)
            x, y = (tip - 6) * math.cos(a), (tip - 6) * math.sin(a)
            near = [at(x + dx, y + dy) for dx in (-1.5, 0, 1.5) for dy in (-1.5, 0, 1.5)]
            self.assertTrue(any(p[3] > 180 and min(p[:3]) > 150 for p in near), (direction, near))
            self.assertLess(abs(tip * math.cos(a)) * k, 254)             # inside the picture
            self.assertLess(abs(tip * math.sin(a)) * k, 254)
        self.assertEqual(frame.getpixel((2, 2))[3], 0)
        self.assertEqual(frame.getpixel((509, 2))[3], 0)

    def test_the_plate_is_dark_under_the_map_and_clear_about_it(self):
        size = (512, 256)
        plate = pa._plate(size, (0, 0, 512, 256))
        x0, x1, y0, y1 = pa.BEHIND_BOUNDS
        kx, ky = size[0] / (x1 - x0) / pa.MINIMAP_SCALE, size[1] / (y1 - y0) / pa.MINIMAP_SCALE

        def at(x, y):
            return plate.getpixel((round(256 + x * kx), round(128 + y * ky)))
        for x, y in [(0, 0)] + pa.outline(0.9):
            r, g, b, a = at(x, y)
            self.assertTrue(a > 235 and max(r, g, b) < 30, (x, y, r, g, b, a))
        for x, y in pa.outline(1.06):                                    # nothing past the rim's outer edge
            self.assertLess(at(x, y)[3], 12)
        for corner in ((0, 0), (511, 0), (0, 255), (511, 255)):
            self.assertEqual(plate.getpixel(corner)[3], 0)

    def test_the_map_is_white_streets_on_near_black_and_clear_water(self):
        from PIL import Image
        game = Image.new('RGBA', (96, 96), (0, 0, 0, 0))                 # water: clear
        game.paste((0, 0, 0, 255), (8, 8, 88, 88))                       # the island: black blocks
        game.paste((140, 140, 140, 255), (8, 40, 88, 52))                # a street across it
        for grow in (0, 1):                                              # (0: no rank filter at all)
            old, pa.MAP_GROW = pa.MAP_GROW, grow
            try:
                made = pa._map(game)(game)
            finally:
                pa.MAP_GROW = old
            street, block, water = made.getpixel((48, 46)), made.getpixel((48, 20)), made.getpixel((2, 2))
            self.assertTrue(street[3] == 255 and min(street[:3]) > 215, street)
            self.assertTrue(block[3] == 255 and max(block[:3]) < 40, block)
            self.assertEqual(water[3], 0)
            self.assertLess(max(made.getpixel((48, 56 + grow))[:3]), 60)     # the street no wider than asked

    def test_the_alphas_pictures(self):
        self.assertEqual(set(pa.ALPHA_PICTURES), {'protohud__I1D0.dds', 'protohud__I1D3.dds', 'protohud__I1C3.dds'})
        self.assertEqual(set(pa.ALPHA_FILTERS), {'protohud__I1C7.dds'})
        self.assertEqual(pa.ALPHA_PICTURES['protohud__I1D3.dds']((64, 64), (0, 0, 64, 64)).getchannel('A').getextrema(), (0, 0))
        self.assertGreater(min(pa.MAP_STREET), 220)             # white streets
        self.assertLess(max(pa.MAP_BLOCK), 40)                  # on near black
        self.assertEqual(set(pa.PERMANENT_PICTURES), {f'hud_minimap_{n}_diffuse.dds' for n in pb.MINIMAP_AREAS})
        # the engine's zooms: three, each well under the game's own (220, 160, 75)
        self.assertEqual(len(pa.ALPHA_ZOOM), 3)
        for mine, game in zip(pa.ALPHA_ZOOM, (220, 160, 75)):
            self.assertTrue(20 <= mine < game, (mine, game))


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
        for x, y in pa.frame_line()[::40]:                       # and the line round it is outside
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
        self.assertIs(pm.permanent_pictures(True, False), pb.PERMANENT_PICTURES)
        self.assertIs(pm.permanent_pictures(True, True), pb.PERMANENT_PICTURES)
        self.assertIs(pm.permanent_pictures(False, True), pa.PERMANENT_PICTURES)
        self.assertIsNone(pm.permanent_pictures(False, False))


if __name__ == '__main__':
    unittest.main()
