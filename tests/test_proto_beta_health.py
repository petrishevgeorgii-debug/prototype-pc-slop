#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The 2008 health bar and the threads by the minimap's N in the HUD's movie (scripts/proto_beta.py:
patch_health, patch_minimap): the bar's strip shape copied for the fill, for the dark at the fill's
start and for the threads, each copy filled with its band of the one shared picture. The movie here
is made up: the HUD's parts, placed and named as the game's."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import proto_menu as pm  # noqa: E402
import proto_beta as pb  # noqa: E402

SHOW = struct.pack('<H', 1 << 6)
END = b'\0\0'
RECT = b'\x08\0'
SOLID = ((256, 256, 256, 230), None)

STRIP_PICTURE, ATLAS, BLANK = 1, 2, 3
STRIP, FLAT, LETTER = 20, 21, 22
FILL, HEALTH, HUD, NORTH, AWARE, LOOKS, MINIMAP = 30, 40, 50, 60, 61, 62, 70


def image(char, name):
    return pm.tag(1001, struct.pack('<H', char) + b'\0' * 7 + bytes([len(name)]) + name.encode())


def shape(char, bitmap=None):
    """A shape with one fill: a picture's (as the HUD's), or a flat colour."""
    fill = b'\x40' + struct.pack('<H', bitmap) + pb._matrix(20, 20, 0, 0) if bitmap else b'\0\xff\xff\xff'
    return pm.tag(2, struct.pack('<H', char) + RECT + b'\x01' + fill + b'\0' + b'\x10' + b'\0')


def place(depth, char, at=(0, 0), name=None, cx=None, clip=None, scale=65536):
    f = {'move': 0, 'depth': depth, 'char': char, 'matrix': (scale, scale, 0, 0, at[0], at[1])}
    if name:
        f['name'] = name
    if cx:
        f['cx'] = cx
    if clip:
        f['clip'] = clip
    return pm.tag(26, pb._build_place(f))


def sprite(char, *tags):
    return pm.tag(39, struct.pack('<HH', char, 1) + b''.join(tags) + SHOW + END)


def movie():
    head = b'GFX\x08' + b'\0\0\0\0' + b'\x08\0' + struct.pack('<HH', 0x1e00, 1)
    body = (image(STRIP_PICTURE, 'protohud__I109.dds') + image(BLANK, 'protohud__I1DC.dds')
            + shape(STRIP, STRIP_PICTURE) + shape(FLAT) + shape(LETTER)
            + image(ATLAS, pb.ATLAS)
            + sprite(FILL, place(1, FLAT), place(3, FLAT))
            + sprite(HEALTH, place(8, STRIP, (6100, -190), cx=SOLID),
                     place(34, FLAT, name=b'normHPMask', clip=42),
                     place(36, FILL, (6100, -200), cx=SOLID))
            + sprite(HUD, place(3, HEALTH, (-4760, pb.NORM_Y * 20), name=b'normHealth'))
            + sprite(NORTH, place(1, LETTER, (-306, -2072)))
            + sprite(AWARE, place(1, FLAT, name=b'mcAwareness'))
            + sprite(LOOKS, place(1, FLAT, name=b'mcDisguise1'), place(23, FLAT, name=b'mcDisguise0'))
            + sprite(MINIMAP, place(5, FLAT, name=b'map'), place(20, NORTH, (108, -52), name=b'north'),
                     place(24, FLAT, name=b'player'))
            + place(124, HUD, (1657, 945), name=b'healthHUD')
            + place(373, MINIMAP, (3389, 11840), name=b'minimapHUD')
            + place(398, AWARE, (5322, 10663), name=b'awarenessHUD')
            + place(400, LOOKS, (2036, 9265), name=b'perceptionHUD'))
    return pm.with_length(head + body + SHOW + END)


def rows(data, sprite_id):
    return {f['depth']: f for f in pb._places(data, sprite_id)}


class HealthTests(unittest.TestCase):
    def setUp(self):
        self.out = pb.patch_health(movie())

    def test_the_strip_the_fill_and_the_shade_share_the_atlas(self):
        braid, shade = rows(self.out, FILL)[pb.WIRE_DEPTH]['char'], rows(self.out, FILL)[pb.WIRE_DEPTH + 1]['char']
        self.assertEqual(pb._shapes_with(self.out, ATLAS), [STRIP, braid, shade])
        self.assertEqual(pb._shapes_with(self.out, STRIP_PICTURE), [])
        self.assertEqual(len({STRIP, braid, shade}), 3)
        self.assertEqual(struct.unpack_from('<I', self.out, 4)[0], len(self.out))

    def test_the_shade_lies_over_the_fills_start(self):
        f = rows(self.out, FILL)[pb.WIRE_DEPTH + 1]
        sx, sy, _, _, tx, ty = f['matrix']
        self.assertAlmostEqual(sx / 65536 * 600, pb.SHADE_UNITS, delta=0.05)     # the strip's 600 units long
        top, bottom = ty / 20 + 7 * sy / 65536, ty / 20 + 15 * sy / 65536        # its y 7..15
        self.assertEqual(tx, 0)
        self.assertAlmostEqual((top + bottom) / 2, 5, delta=0.1)                 # about the band's middle (0..10)
        self.assertAlmostEqual(bottom - top, 10 * pb.SHADE_BODY, delta=0.1)
        self.assertLess(bottom - top, 10)

    def test_the_bar_is_thick_and_comes_out_of_the_emblem(self):
        sx, sy, _, _, tx, ty = rows(self.out, HUD)[3]['matrix']
        self.assertAlmostEqual(sy / 65536, pb.BAR_SCALE, places=3)
        self.assertEqual(tx, -4760 + pb.BAR_SHIFT * 20)
        self.assertAlmostEqual(ty / 20 - 5 * pb.BAR_SCALE, 33, delta=0.1)        # its middle at the emblem's
        self.assertLess(pb.BAR_SHIFT, -8)


class NorthThreadsTests(unittest.TestCase):
    def test_the_threads_turn_with_the_n_about_the_ring(self):
        out = pb.patch_minimap(pb.patch_health(movie()))
        north = rows(out, NORTH)
        letter, threads = north[1], north[pb.NORTH_LAYER]
        self.assertAlmostEqual(letter['matrix'][0] / 65536, pb.NORTH_SCALE, places=3)
        self.assertIn(threads['char'], pb._shapes_with(out, ATLAS))
        self.assertNotIn(threads['char'], (STRIP, rows(out, FILL)[pb.WIRE_DEPTH]['char']))
        sx, sy, _, _, tx, ty = threads['matrix']
        half, top, tall = pb.NORTH_ARC
        self.assertAlmostEqual(tx / 20, -half, delta=0.05)                       # as far left as right of north
        self.assertAlmostEqual(sx / 65536 * 600, 2 * half, delta=0.05)
        self.assertAlmostEqual(ty / 20 + 7 * sy / 65536, top, delta=0.05)
        self.assertAlmostEqual(8 * sy / 65536, tall, delta=0.05)
        # the ring's middle runs through the picture
        self.assertLess(top, -pb.NORTH_RADIUS)
        self.assertGreater(top + tall, -pb.NORTH_RADIUS * 0.75)
        self.assertEqual(struct.unpack_from('<I', out, 4)[0], len(out))

    def test_no_health_bar_no_threads(self):
        out = pb.patch_minimap(movie())          # the strip still has its own picture
        self.assertNotIn(pb.NORTH_LAYER, rows(out, NORTH))
        self.assertAlmostEqual(rows(out, NORTH)[1]['matrix'][0] / 65536, pb.NORTH_SCALE, places=3)


if __name__ == '__main__':
    unittest.main()
