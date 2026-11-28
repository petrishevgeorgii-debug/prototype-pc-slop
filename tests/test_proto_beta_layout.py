#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The 2008 mod's main menu (scripts/proto_beta.py, patch_main_menu): a straight column on the right
of a standing strand of barbed wire, a dark box behind it. The movie here is made up, its places
named and set as the game's."""
from pathlib import Path
import math
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import proto_menu as pm  # noqa: E402
import proto_beta as pb  # noqa: E402

SHOW = struct.pack('<H', 1 << 6)
END = b'\0\0'
RECT = b'\x08\0'


def movie(*tags):
    head = b'GFX\x08' + b'\0\0\0\0' + b'\x08\0' + struct.pack('<HH', 0x1e00, 1)
    return pm.with_length(head + b''.join(tags) + SHOW + END)


def shape(char):
    return pm.tag(2, struct.pack('<H', char) + RECT + b'\0\0\0\0')


def place(depth, char=None, at=None, name=None, cx=None, move=False):
    f = {'move': move, 'depth': depth}
    if char is not None:
        f['char'] = char
    if at is not None:
        f['matrix'] = (65536, 65536, 0, 0, at[0], at[1])
    if name is not None:
        f['name'] = name
    if cx is not None:
        f['cx'] = cx
    return pm.tag(26, pb._build_place(f))


def root_places(data):
    out = []
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code in (26, 70):
            out.append(pb._parse_place(data, body, code, end))
    return out


def text_corner(m):
    """Where a protoButton's text box's top left lands under a place's matrix, px."""
    a, b, c, d, tx, ty = pb._from_swf(m)
    dx, dy = pb.MAIN_TEXT
    return a * dx + c * dy + tx, b * dx + d * dy + ty


CLEAR = ((256, 256, 256, 0), None)


def main_menu():
    # the buttons slide in (a keyframe 100 px left of their rest), the logo flickers in and ends
    # clear, the column stands, the wire's copy of it and the second copy end clear
    return movie(shape(1),
                 place(17, 1, (12802, 7204)), place(19, 1, (12692, 7194), cx=CLEAR),
                 place(21, 1, (6089, 7114)), place(23, 1, (3246, 7088), name=b'mcMenu'),
                 place(25, 1, (3382, 6866), cx=CLEAR),
                 place(33, 1, (5517 - 2000, 4885), name=b'mcBtnNew'),
                 place(32, 1, (5517 - 2000, 5467), name=b'mcBtnContinue'),
                 place(31, 1, (5517, 6049), name=b'mcBtnOptions'),
                 place(35, 1, (2200, 1328), name=b'mcProfileName'),
                 SHOW,
                 place(33, at=(5517, 4885), move=True), place(32, at=(5517, 5467), move=True),
                 place(17, cx=CLEAR, move=True), place(21, cx=CLEAR, move=True),
                 place(25, at=(3362, 6950), cx=((256, 256, 256, 205), None), move=True), SHOW,
                 place(25, at=(3382, 7134), cx=CLEAR, move=True))


class MainMenuTests(unittest.TestCase):
    def setUp(self):
        self.out = pb.patch_main_menu(main_menu())
        self.places = root_places(self.out)

    def last(self, depth, key='matrix'):
        return [f[key] for f in self.places if f['depth'] == depth and key in f][-1]

    def test_new_game_and_continue_are_big_at_the_top_of_a_straight_column(self):
        for depth, (name, top) in zip((33, 32), pb.MAIN_OVER):
            m = self.last(depth)
            a, b, c, d = pb._from_swf(m)[:4]
            self.assertAlmostEqual(a, pb.MAIN_BIG, places=3)
            self.assertEqual((round(b, 4), round(c, 4)), (0, 0))        # no slant (b50-b62 had one)
            x, y = text_corner(m)
            self.assertAlmostEqual(x, pb.MAIN_LEFT, delta=0.2)
            self.assertAlmostEqual(y, top, delta=0.2)

    def test_the_rest_is_small_under_them(self):
        m = self.last(31)
        a, b = pb._from_swf(m)[:2]
        self.assertAlmostEqual(a, pb.MAIN_SMALL, places=3)
        self.assertAlmostEqual(b, 0, places=4)
        x, y = text_corner(m)
        self.assertAlmostEqual(x, pb.MAIN_LEFT, delta=0.2)
        self.assertAlmostEqual(y, dict(pb.MAIN_UNDER)['mcBtnOptions'], delta=0.2)
        tops = [top for _, top in pb.MAIN_OVER + pb.MAIN_UNDER]
        self.assertEqual(tops, sorted(tops))
        self.assertGreater(pb.MAIN_UNDER[0][1] - pb.MAIN_OVER[-1][1], 46 * pb.MAIN_BIG)   # clear of the big rows

    def test_the_intro_moves_with_the_rest(self):
        # the slide in: 100 px left of the rest, now 100 px scaled
        first = [f['matrix'] for f in self.places if f['depth'] == 33][0]
        rest = self.last(33)
        dx, dy = (first[4] - rest[4]) / 20, (first[5] - rest[5]) / 20
        self.assertAlmostEqual(dx, -100 * pb.MAIN_BIG, delta=0.2)
        self.assertAlmostEqual(dy, 0, delta=0.2)

    def test_the_wire_stands_left_of_the_column(self):
        a, b, c, d, tx, ty = pb._from_swf(self.last(21))
        x0, y0, x1, y1 = pb.MAIN_WIRE
        self.assertEqual(x0, x1)
        self.assertLess(x0, pb.MAIN_LEFT)
        self.assertAlmostEqual(tx, x0, delta=0.1)
        self.assertAlmostEqual(ty, (y0 + y1) / 2, delta=0.1)
        self.assertAlmostEqual(abs(d) * 512, y1 - y0, delta=1)        # the picture's 512 down the screen
        self.assertAlmostEqual(abs(a) * 128, pb.MAIN_WIRE_THICK, delta=0.1)
        self.assertLessEqual(y0, 0)
        self.assertGreaterEqual(y1, 720)
        self.assertEqual(self.last(21, 'cx'), ((256, 256, 256, 256), None))

    def test_the_logo_stays_and_the_column_goes(self):
        self.assertEqual(self.last(17, 'cx'), ((256, 256, 256, 256), None))
        a, b, c, d, tx, ty = pb._from_swf(self.last(17))
        self.assertEqual((round(tx), round(ty)), pb.MAIN_LOGO[:2])
        self.assertGreater(tx, pb.MAIN_WIRE[0])
        self.assertEqual(self.last(19, 'cx'), CLEAR)     # its glow ends clear as before
        self.assertEqual(self.last(23, 'cx'), CLEAR)
        self.assertEqual(struct.unpack_from('<I', self.out, 4)[0], len(self.out))

    def test_a_dark_box_lies_behind_the_list(self):
        a, b, c, d, tx, ty = pb._from_swf(self.last(25))
        x0, y0, x1, y1 = pb.MAIN_PANEL
        self.assertAlmostEqual(tx - a * 64, x0, delta=0.5)
        self.assertAlmostEqual(tx + a * 64, x1, delta=0.5)
        self.assertAlmostEqual(ty - d * 128, y0, delta=0.5)
        self.assertAlmostEqual(ty + d * 128, y1, delta=0.5)
        self.assertEqual(self.last(25, 'cx'), ((256, 256, 256, 256), None))     # (its intro ended clear)
        # under every row of the list, and not over the logo
        self.assertLess(y0, pb.MAIN_OVER[0][1])
        self.assertGreater(y1, pb.MAIN_UNDER[-1][1] + 40)
        self.assertGreater(y0, pb.MAIN_LOGO[1] + 64 * pb.MAIN_LOGO[2])
        box = pb._dark_box((128, 256), (0, 0, 128, 256))
        alpha = box.getchannel('A')
        self.assertEqual(alpha.getpixel((0, 128)), 0)
        self.assertEqual(alpha.getpixel((64, 0)), 0)
        self.assertEqual(alpha.getpixel((64, 255)), 0)
        self.assertEqual(alpha.getpixel((80, 128)), pb.DARK_BOX)
        self.assertLess(max(box.getpixel((80, 128))[:3]), 20)

    def test_the_logo_gets_a_shadow_to_stand_over_a_film(self):
        from PIL import Image
        logo = Image.new('RGBA', (512, 128), (0, 0, 0, 0))
        logo.paste((235, 225, 220, 255), (100, 40, 400, 90))
        self.assertIs(pb.FRONT_FILTERS[pb.FRONT_LOGO], pb._logo_shadow)
        out = pb._logo_shadow(logo)(logo.copy())
        self.assertEqual(out.getpixel((250, 64)), (235, 225, 220, 255))      # the letters as they were
        r, g, b, a = out.getpixel((250, 36))                                 # just outside them: black, see-through
        self.assertLess(max(r, g, b), 10)
        self.assertGreater(a, 60)
        self.assertLessEqual(a, pb.LOGO_SHADOW)
        self.assertEqual(out.getpixel((20, 5))[3], 0)                        # far from them: clear

    def test_the_wire_picture(self):
        art = pb._wire_run((128, 512), (0, 0, 128, 512))
        self.assertEqual(art.size, (128, 512))
        alpha = art.getchannel('A')
        self.assertGreater(alpha.getextrema()[1], 200)
        self.assertGreater(max(alpha.getpixel((64, y)) for y in range(512)), 200)   # the wire down its middle


class StraightListsTests(unittest.TestCase):
    def test_the_pause_list_and_the_other_lists_are_not_turned(self):
        # b50-b62 turned every list to the main menu's slant: none is now
        for name in ('tilt_buttons', '_pause_tilt', 'MAIN_TILT', 'PAUSE_TILT'):
            self.assertFalse(hasattr(pb, name), name)


if __name__ == '__main__':
    unittest.main()
