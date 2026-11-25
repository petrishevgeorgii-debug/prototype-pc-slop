#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The 2008 mod's menu layouts (scripts/proto_beta.py): the main menu torn across its barbed wire
(patch_main_menu) and the pause list's buttons turned as tags (_pause_tilt). The movies here are
made up, their places named and set as the game's."""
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
    # clear, the column stands, the wire's copy of it ends clear
    return movie(shape(1),
                 place(17, 1, (12802, 7204)), place(19, 1, (12692, 7194), cx=CLEAR),
                 place(21, 1, (6089, 7114)), place(23, 1, (3246, 7088), name=b'mcMenu'),
                 place(33, 1, (5517 - 2000, 4885), name=b'mcBtnNew'),
                 place(32, 1, (5517 - 2000, 5467), name=b'mcBtnContinue'),
                 place(31, 1, (5517, 6049), name=b'mcBtnOptions'),
                 place(35, 1, (2200, 1328), name=b'mcProfileName'),
                 SHOW,
                 place(33, at=(5517, 4885), move=True), place(32, at=(5517, 5467), move=True),
                 place(17, cx=CLEAR, move=True), place(21, cx=CLEAR, move=True))


class MainMenuTests(unittest.TestCase):
    def setUp(self):
        self.out = pb.patch_main_menu(main_menu())
        self.places = root_places(self.out)

    def last(self, depth, key='matrix'):
        return [f[key] for f in self.places if f['depth'] == depth and key in f][-1]

    def test_new_game_and_continue_are_big_over_the_wire(self):
        for depth, (name, top) in zip((33, 32), pb.MAIN_OVER):
            m = self.last(depth)
            a, b, c, d = pb._from_swf(m)[:4]
            self.assertAlmostEqual(math.hypot(a, b), pb.MAIN_BIG, places=3)
            self.assertAlmostEqual(math.degrees(math.atan2(b, a)), pb.MAIN_TILT, places=2)
            x, y = text_corner(m)
            self.assertAlmostEqual(x, pb.MAIN_LEFT, delta=0.2)
            self.assertAlmostEqual(y, pb._wire_y(pb.MAIN_LEFT) + top, delta=0.2)

    def test_the_rest_is_small_under_the_wire(self):
        m = self.last(31)
        a, b = pb._from_swf(m)[:2]
        self.assertAlmostEqual(math.hypot(a, b), pb.MAIN_SMALL, places=3)
        x, y = text_corner(m)
        self.assertAlmostEqual(y, pb._wire_y(pb.MAIN_LEFT) + pb.MAIN_UNDER_GAP, delta=0.2)

    def test_the_intro_moves_with_the_rest(self):
        # the slide in: 100 px left of the rest, now 100 px scaled and turned back along the tilt
        first = [f['matrix'] for f in self.places if f['depth'] == 33][0]
        rest = self.last(33)
        dx, dy = (first[4] - rest[4]) / 20, (first[5] - rest[5]) / 20
        t = math.radians(pb.MAIN_TILT)
        self.assertAlmostEqual(dx, -100 * pb.MAIN_BIG * math.cos(t), delta=0.2)
        self.assertAlmostEqual(dy, -100 * pb.MAIN_BIG * math.sin(t), delta=0.2)

    def test_the_wire_lies_across_the_screen(self):
        a, b, c, d, tx, ty = pb._from_swf(self.last(21))
        x0, y0, x1, y1 = pb.MAIN_WIRE
        self.assertAlmostEqual(tx, (x0 + x1) / 2, delta=0.1)
        self.assertAlmostEqual(c * 256 * 2, x1 - x0, delta=1)     # the picture's 512 along
        self.assertAlmostEqual(d * 256 * 2, y1 - y0, delta=1)
        self.assertEqual(self.last(21, 'cx'), ((256, 256, 256, 256), None))

    def test_the_logo_stays_and_the_column_goes(self):
        self.assertEqual(self.last(17, 'cx'), ((256, 256, 256, 256), None))
        a, b, c, d, tx, ty = pb._from_swf(self.last(17))
        self.assertEqual((round(tx), round(ty)), pb.MAIN_LOGO[:2])
        self.assertEqual(self.last(19, 'cx'), CLEAR)     # its glow ends clear as before
        self.assertEqual(self.last(23, 'cx'), CLEAR)
        self.assertEqual(struct.unpack_from('<I', self.out, 4)[0], len(self.out))

    def test_the_wire_picture(self):
        art = pb._wire_run((128, 512), (0, 0, 128, 512))
        self.assertEqual(art.size, (128, 512))
        alpha = art.getchannel('A')
        self.assertGreater(alpha.getextrema()[1], 200)
        self.assertGreater(max(alpha.getpixel((64, y)) for y in range(512)), 200)   # the wire down its middle


class PauseTiltTests(unittest.TestCase):
    def test_the_buttons_and_their_boxes_turn_about_their_text(self):
        def p(depth, name, y):
            return place(depth, 1, (506, y), name=name)
        sprite = pm.tag(39, struct.pack('<HH', 4, 1) + p(1, b'mcBk0', -3219) + p(2, b'mcBtn0', -3243)
                        + p(3, b'mcHint1', 7490) + SHOW + END)
        exports = pm.tag(56, struct.pack('<HH', 1, 4) + b'PauseOverlay\0')
        out = pb._pause_tilt(movie(shape(1), sprite, exports))
        inner = []
        for code, _, body, end in pm.tags(out, pm.movie_start(out), len(out)):
            if code == 39:
                inner = [pb._parse_place(out, b2, c2, e2) for c2, _, b2, e2 in pm.tags(out, body + 4, end)
                         if c2 in (26, 70)]
        bk, btn, hint = (f['matrix'] for f in inner)
        self.assertEqual(hint, (65536, 65536, 0, 0, 506, 7490))
        a, b, c, d, tx, ty = pb._from_swf(btn)
        self.assertAlmostEqual(math.degrees(math.atan2(b, a)), pb.PAUSE_TILT, places=2)
        # the start of its text stays put
        x = 506 / 20 + pb.PAUSE_TEXT_X
        self.assertAlmostEqual(a * pb.PAUSE_TEXT_X + tx, x, delta=0.05)
        self.assertAlmostEqual(b * pb.PAUSE_TEXT_X + ty, -3243 / 20, delta=0.05)
        self.assertAlmostEqual(math.degrees(math.atan2(*pb._from_swf(bk)[1::-1])), pb.PAUSE_TILT, places=2)

    def test_no_overlay_no_tilt(self):
        with self.assertRaises(ValueError):
            pb._pause_tilt(movie(shape(1)))


class ButtonTiltTests(unittest.TestCase):
    def test_every_imported_button_turns_about_its_text(self):
        imp = pm.tag(57, b'protocontrols.swf\0' + struct.pack('<HH', 1, 5) + b'protoButton\0')
        inner = pm.tag(39, struct.pack('<HH', 6, 2) + place(1, 5, (1000, 2000), name=b'mcOptionBtn0')
                       + place(2, 1, (1000, 3000)) + SHOW
                       + place(1, at=(1200, 2000), move=True) + SHOW + END)
        out = pb.tilt_buttons(movie(shape(1), imp, inner, place(1, 6, (0, 0))))
        rows = []
        for code, _, body, end in pm.tags(out, pm.movie_start(out), len(out)):
            if code == 39:
                rows = [pb._parse_place(out, b2, c2, e2) for c2, _, b2, e2 in pm.tags(out, body + 4, end)
                        if c2 in (26, 70)]
        first, other, moved = rows
        self.assertEqual(other['matrix'], (65536, 65536, 0, 0, 1000, 3000))
        for m in (first['matrix'], moved['matrix']):
            a, b = pb._from_swf(m)[:2]
            self.assertAlmostEqual(math.degrees(math.atan2(b, a)), pb.MAIN_TILT, places=2)
        # the pivot (its text's start) stays where it was at the first keyframe
        a, b, c, d, tx, ty = pb._from_swf(first['matrix'])
        px, py = pb.BUTTON_PIVOT
        self.assertAlmostEqual(a * px + c * py + tx, 50 + px, delta=0.05)
        self.assertAlmostEqual(b * px + d * py + ty, 100 + py, delta=0.05)
        # the second keyframe keeps its 10 px slide, turned
        self.assertAlmostEqual(pb._from_swf(moved['matrix'])[4] - tx, 10 * math.cos(math.radians(pb.MAIN_TILT)), delta=0.05)

    def test_a_movie_without_buttons_stays(self):
        data = movie(shape(1), place(1, 1, (0, 0)))
        self.assertIs(pb.tilt_buttons(data), data)


if __name__ == '__main__':
    unittest.main()
