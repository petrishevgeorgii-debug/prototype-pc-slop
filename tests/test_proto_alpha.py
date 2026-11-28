#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The alpha mod's HUD (scripts/proto_alpha.py): the minimap small in the bottom left corner, the
health bar and the discs off the screen, the overlay's picture larger for the frame's points; the
overlay's picture itself (a dark plate's rim about the map's circle, a thin frame of four points).
The movie here is made up: the HUD's parts, placed and named as the game's."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import proto_alpha as pa  # noqa: E402
import proto_beta as pb  # noqa: E402
import proto_menu as pm  # noqa: E402
from test_proto_beta_health import END, SHOW, image, place, shape, sprite  # noqa: E402

RING_PICTURE, RING, FLAT, OVERLAY, MINIMAP, HEALTH, LOOKS, AWARE = 1, 20, 21, 30, 40, 50, 60, 61


def movie():
    head = b'GFX\x08' + b'\0\0\0\0' + b'\x08\0' + struct.pack('<HH', 0x1e00, 1)
    body = (image(RING_PICTURE, 'protohud__I1D0.dds') + shape(RING, RING_PICTURE) + shape(FLAT)
            + sprite(OVERLAY, place(1, FLAT, (-1280, -1280), name=b'mcStrikeTeam'), place(5, RING))
            + sprite(MINIMAP, place(5, FLAT, name=b'map'), place(12, OVERLAY, (100, -53), name=b'minimapOverlay'))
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

    def test_the_minimap_is_small_in_the_bottom_left_corner(self):
        sx, sy, _, _, tx, ty = self.root[b'minimapHUD']['matrix']
        self.assertAlmostEqual(sx / 65536, pa.MINIMAP_SCALE, places=3)
        self.assertAlmostEqual(sy / 65536, pa.MINIMAP_SCALE, places=3)
        # the ring's middle (MINIMAP_RING from the minimap's origin) comes to MINIMAP_CENTRE
        self.assertAlmostEqual(tx / 20 + pa.MINIMAP_SCALE * pa.MINIMAP_RING[0], pa.MINIMAP_CENTRE[0], delta=0.06)
        self.assertAlmostEqual(ty / 20 + pa.MINIMAP_SCALE * pa.MINIMAP_RING[1], pa.MINIMAP_CENTRE[1], delta=0.06)
        self.assertLess(pa.MINIMAP_CENTRE[0], 160)
        self.assertGreater(pa.MINIMAP_CENTRE[1], 560)
        # the frame's points stay on the screen (1280 x 720): the ring's radius is 81.75 in the HUD's units
        reach = 81.75 * pa.MINIMAP_SCALE * 1.72
        self.assertGreater(pa.MINIMAP_CENTRE[0] - reach, 0)
        self.assertLess(pa.MINIMAP_CENTRE[1] + reach, 720)

    def test_the_health_bar_and_the_discs_are_off_the_screen(self):
        for name in pa.GONE:
            tx, ty = self.root[name]['matrix'][4:]
            self.assertLess(tx / 20, -2000, name)
            self.assertLess(ty / 20, -2000, name)

    def test_the_overlays_picture_is_larger_about_the_minimaps_middle(self):
        rows = {f['depth']: f for f in pb._places(self.out, OVERLAY)}
        self.assertAlmostEqual(rows[5]['matrix'][0] / 65536, pa.OVERLAY_SCALE, places=3)
        self.assertEqual(rows[5]['matrix'][4:], (0, 0))
        self.assertEqual(rows[1]['matrix'][:2], (65536, 65536))         # the strike team's mark as it was
        self.assertEqual(struct.unpack_from('<I', self.out, 4)[0], len(self.out))
        self.assertEqual(pa.patch_hud(b'GFX\x08' + movie()[4:]), self.out)   # the same each time


class PictureTests(unittest.TestCase):
    def test_the_overlay_is_a_plates_rim_and_a_frame_of_four_points(self):
        size, box = (512, 512), (93, 93, 420, 420)             # the game's ring in its picture
        frame = pa._frame(size, box)
        self.assertEqual(frame.size, size)
        cx = cy = 256
        unit = (box[2] - box[0]) / 2 / pa.OVERLAY_SCALE
        self.assertEqual(frame.getpixel((cx, cy))[3], 0)                         # the map shows in the middle
        self.assertEqual(frame.getpixel((cx + round(unit * 0.7), cy))[3], 0)     # ... to eight tenths
        r, g, b, a = frame.getpixel((cx + round(unit * 0.86), cy + 4))           # then the plate's dark rim
        self.assertTrue(a > 200 and max(r, g, b) < 80, (r, g, b, a))
        # the game clips the map at 0.88 of the ring's radius: the rim covers it all round
        import math
        clip = (box[2] - box[0]) / 2 * 0.88 / pa.OVERLAY_SCALE
        for degrees in range(0, 360, 15):
            x, y = cx + clip * math.cos(math.radians(degrees)), cy + clip * math.sin(math.radians(degrees))
            self.assertGreater(frame.getpixel((round(x), round(y)))[3], 200, degrees)
        # the frame: pale, its points further out than its sides
        pale = [(x, y) for y in range(0, 512, 2) for x in range(0, 512, 2)
                if frame.getpixel((x, y))[3] > 240 and min(frame.getpixel((x, y))[:3]) > 170]
        far = max(math.hypot(x - cx, y - cy) for x, y in pale)
        self.assertAlmostEqual(far / unit, 1.72, delta=0.06)
        self.assertLess(far, 256)                                                # inside the picture
        between = math.radians(pa.TILT + 45)
        x, y = cx + unit * 1.72 * 0.75 * math.cos(between), cy + unit * 1.72 * 0.75 * math.sin(between)
        self.assertEqual(frame.getpixel((round(x), round(y)))[3], 0)             # drawn in between the points
        self.assertEqual(frame.getpixel((2, 2))[3], 0)

    def test_the_alphas_pictures(self):
        self.assertEqual(set(pa.ALPHA_PICTURES), {'protohud__I1D0.dds', 'protohud__I1D3.dds', 'protohud__I1C3.dds'})
        self.assertEqual(set(pa.ALPHA_FILTERS), {'protohud__I1C7.dds'})
        for name in ('protohud__I1D3.dds', 'protohud__I1C3.dds'):
            self.assertEqual(pa.ALPHA_PICTURES[name]((64, 64), (0, 0, 64, 64)).getchannel('A').getextrema(), (0, 0))
        self.assertGreater(min(pa.MAP_STREET), 220)             # white streets
        self.assertLess(max(pa.MAP_BLOCK), 40)                  # on near black


if __name__ == '__main__':
    unittest.main()
