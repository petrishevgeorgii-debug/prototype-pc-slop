#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The alpha mod's pause list (scripts/proto_alpha.py: patch_pause). The movie here is made up:
the parts placed and named as the game's."""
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
from test_proto_beta_popup import edit_text, exported  # noqa: E402
from test_proto_alpha_rest import text_colour  # noqa: E402

HEAD = b'GFX\x08' + b'\0\0\0\0' + b'\x08\0' + struct.pack('<HH', 0x1e00, 1)
FLAT = 5
BOX_PICTURE, GLOW_PICTURE, DASH_PICTURE, CHOSEN_PICTURE = 1, 2, 3, 4
BOX_SHAPE, GLOW_SHAPE, DASH_SHAPE, MASK, CHOSEN_SHAPE = 20, 21, 22, 23, 24
L_PLAIN, L_BLUR, L_CHOSEN, L_OFF = 30, 31, 32, 33
BLUR, HOLDER, PULSE, BOX, DASH, BUTTON, OVERLAY, BOX_PLAIN, BOX_CHOSEN = 40, 41, 42, 43, 44, 45, 46, 47, 48
GOLD = ((0, 0, 0, 64), (142, 122, 68, 0))


def label(name):
    return pm.tag(43, name + b'\0')


def moved(depth, matrix=None, cx=None):
    f = {'move': 1, 'depth': depth}
    if matrix is not None:
        f['matrix'] = matrix
    if cx is not None:
        f['cx'] = cx
    return pm.tag(26, pb._build_place(f))


def pause_movie(boxes=True, glow=True):
    """The pause list as the game's: a button of three states (its name plain, chosen and off, a
    blurred shadow, a clipping rectangle, a faint blob and, chosen, the blob swelling), a box of
    the same states behind it (a plain picture, tinted; a chosen one that fades through red),
    dashes under the group."""
    S = 65536
    pulse = pm.tag(39, struct.pack('<HH', PULSE, 3)
                   + place(1, HOLDER, (-20, 0), cx=((256, 256, 256, 0), None), scale=int(2.62 * S)) + SHOW
                   + moved(1, (int(3.34 * S), int(1.1 * S), 0, 0, -18, 0), ((256, 256, 256, 128), None)) + SHOW
                   + moved(1, (int(4.06 * S), int(1.2 * S), 0, 0, -20, 0), ((256, 256, 256, 200), None)) + SHOW + END)
    button = pm.tag(39, struct.pack('<HH', BUTTON, 3) + label(b'UnHighlight')
                    + place(1, L_PLAIN, (-1364, -288), name=b'txtLabel') + place(2, BLUR, (618, 60), name=b'mcTextBlur', cx=GOLD)
                    + place(4, MASK, (111, -4), clip=8) + place(6, HOLDER, (107, -13), cx=((0, 0, 0, 13), (153, 146, 107, 0))) + SHOW
                    + label(b'Highlight') + place(1, L_CHOSEN, (-1364, -288), name=b'txtLabel')
                    + moved(2, None, ((0, 0, 0, 256), (255, 204, 204, 0)))
                    + (place(6, PULSE, (144, -13), name=b'mcButtonGlow') if glow else b'') + SHOW
                    + label(b'Disabled') + place(1, L_OFF, (-1374, -288), name=b'txtLabel') + SHOW + END)
    box = pm.tag(39, struct.pack('<HH', BOX, 3) + label(b'UnHighlight')
                 + place(1, BOX_PLAIN, (-150, 48), name=b'mcButton', cx=((102, 102, 102, 256), None), scale=int(0.82 * S)) + SHOW
                 + label(b'Highlight') + place(1, BOX_CHOSEN if boxes else BOX_PLAIN, (-552, 48), name=b'mcButton')
                 + SHOW + moved(1, None, ((77, 77, 77, 256), (135, 0, 0, 0))) + label(b'Disabled') + SHOW + END)
    body = (image(BOX_PICTURE, pa.PAUSE_BOXES[0]) + image(CHOSEN_PICTURE, pa.PAUSE_BOXES[1]) + image(GLOW_PICTURE, pa.PAUSE_GLOW)
            + image(DASH_PICTURE, pa.PAUSE_DASH)
            + shape(BOX_SHAPE, BOX_PICTURE) + shape(CHOSEN_SHAPE, CHOSEN_PICTURE) + shape(GLOW_SHAPE, GLOW_PICTURE)
            + shape(DASH_SHAPE, DASH_PICTURE) + shape(MASK) + shape(FLAT)
            + edit_text(L_PLAIN, (-2, 151.15, -2, 29.4), align=0) + edit_text(L_BLUR, (-2, 149.75, -2, 29.35), align=0)
            + edit_text(L_CHOSEN, (-2, 151.15, -2, 30.35), align=0) + edit_text(L_OFF, (-2, 150.65, -2, 28.35), align=0)
            + sprite(BLUR, place(1, L_BLUR, (-1964, -348), name=b'txtLabel'))
            + sprite(HOLDER, place(1, GLOW_SHAPE)) + pulse
            + sprite(BOX_PLAIN, place(1, BOX_SHAPE), place(2, HOLDER, cx=((0, 0, 0, 26), (153, 146, 107, 0))))
            + sprite(BOX_CHOSEN, place(1, CHOSEN_SHAPE)) + box
            + sprite(DASH, place(1, DASH_SHAPE)) + button
            + sprite(OVERLAY, place(1, MASK, (640, 2096)), place(7, BOX, (526, -3218), name=b'mcBk0'),
                     place(25, BUTTON, (506, -3244), name=b'mcBtn0'), place(120, DASH, (606, 298), cx=((256, 256, 256, 154), None)))
            + exported((BUTTON, b'PauseButton'), (OVERLAY, b'PauseOverlay')))
    return pm.with_length(HEAD + body + SHOW + END)


def seen(f):
    """How much of a place is seen, of 256."""
    mul = (f.get('cx') or (None, None))[0]
    return mul[3] if mul else 256


class PauseTests(unittest.TestCase):
    def setUp(self):
        self.game = pause_movie()
        self.out = pa.patch_pause(self.game)
        self.box = pa._timeline(self.out, BOX)

    def plate(self, char):
        return {f['depth']: f for f in pb._places(self.out, char)}

    def rect(self, f):
        sx, sy, _, _, tx, ty = f['matrix']
        return (tx / 20, ty / 20, tx / 20 + sx / 65536, ty / 20 + sy / 65536)

    def test_every_button_lies_on_a_dark_plate_with_a_pale_edge(self):
        self.assertTrue(pa.has_pause(self.out))
        self.assertFalse(pa.has_pause(self.game))
        plain = self.box[0][0]
        self.assertNotIn(plain['char'], pb._char_ids(self.game))                           # a sprite of the movie's own
        self.assertEqual(plain['matrix'], (65536, 65536, 0, 0, 0, 0))                       # about the box's own origin
        self.assertEqual(seen(plain), 256)                                                  # (the game's box was tinted to four tenths)
        self.assertEqual(plain.get('name'), b'mcButton')
        parts = self.plate(plain['char'])
        x0, y0, x1, y1 = pa.PAUSE_PLATE
        for got, want in zip(self.rect(parts[1]), (x0, y0, x1, y1)):
            self.assertAlmostEqual(got, want, delta=0.06)
        self.assertEqual(tuple(round(v * 255 / 256) for v in parts[1]['cx'][0][:3]), pa.PAUSE_DARK)
        edges = [self.rect(parts[d]) for d in (2, 3, 4, 5)]
        wide = pa.PAUSE_EDGE[0]
        self.assertAlmostEqual(edges[0][3] - edges[0][1], wide, delta=0.06)                # along the top and the bottom ...
        self.assertAlmostEqual(edges[1][3], y1, delta=0.06)
        self.assertAlmostEqual(edges[2][2] - edges[2][0], wide, delta=0.06)                # ... and down both sides
        self.assertAlmostEqual(edges[3][2], x1, delta=0.06)
        for d in (2, 3, 4, 5):
            self.assertEqual(tuple(round(v * 255 / 256) for v in parts[d]['cx'][0][:3]), pa.LINE)
            self.assertEqual(parts[d]['cx'][0][3], pa.PAUSE_EDGE[1])
        # a plate fills its row and leaves a gap to the next: the game's rows are 38.7 apart, its column -43 to 107
        # from the list's origin, and the boxes stand 26.3 from it
        self.assertTrue(30 < y1 - y0 < 38.7)
        self.assertAlmostEqual(26.3 + x0, -43.0, delta=0.06)
        self.assertAlmostEqual(26.3 + x1, 107.0, delta=0.06)
        self.assertEqual(self.box[2][-1]['char'] if 'char' in self.box[2][-1] else plain['char'], plain['char'])

    def test_the_chosen_button_lies_on_a_white_plate_that_is_still(self):
        chosen = self.box[1][0]
        self.assertNotEqual(chosen['char'], self.box[0][0]['char'])
        parts = self.plate(chosen['char'])
        self.assertEqual(len(parts), 1)
        for got, want in zip(self.rect(parts[1]), pa.PAUSE_PLATE):
            self.assertAlmostEqual(got, want, delta=0.06)
        self.assertEqual(tuple(round(v * 255 / 256) for v in parts[1]['cx'][0][:3]), pa.WHEEL_WHITE)
        self.assertEqual(parts[1]['cx'][0][3], 256)
        for frame in self.box:                                                              # no tint, no fade through red
            for f in frame:
                self.assertEqual(seen(f), 256)
                self.assertIsNone((f.get('cx') or (None, None))[1])
                if 'matrix' in f:
                    self.assertEqual(f['matrix'], (65536, 65536, 0, 0, 0, 0))

    def test_the_blob_the_shadow_and_the_dashes_are_not_shown(self):
        for frame in pa._timeline(self.out, PULSE):                                        # every step of the swelling
            for f in frame:
                self.assertEqual(seen(f), 0)
        faint = [f for f in pb._places(self.out, BUTTON) if f.get('char') == HOLDER]
        self.assertEqual([seen(f) for f in faint], [0])
        self.assertEqual([seen(f) for f in pb._places(self.out, BOX_PLAIN) if f.get('char') == HOLDER], [0])
        shadow = [f for frame in pa._timeline(self.out, BUTTON) for f in frame if f['depth'] == 2]
        self.assertEqual([seen(f) for f in shadow], [0, 0])
        dash = next(f for f in pb._places(self.out, OVERLAY) if f.get('char') == DASH)
        self.assertEqual(seen(dash), 0)
        glow = next(f for f in pb._places(self.out, BUTTON) if f.get('name') == b'mcButtonGlow')
        self.assertEqual(glow['char'], PULSE)                                               # (its place stays, for the game's script)

    def test_the_names_are_bone_dark_on_the_white_plate_and_dim(self):
        self.assertEqual(text_colour(self.out, L_PLAIN), pa.LINE)
        self.assertEqual(text_colour(self.out, L_CHOSEN), pa.PAUSE_DARK)
        self.assertEqual(text_colour(self.out, L_OFF), pa.PAUSE_NAMES['disabled'])
        self.assertEqual(pa.PAUSE_DARK, pa.MARK_DARK)
        names = [f for frame in pa._timeline(self.out, BUTTON) for f in frame if f.get('name') == b'txtLabel']
        self.assertEqual([f['matrix'][4] for f in names], [-1364 + 120, -1364 + 120, -1374 + 120])   # in from the plate's left edge
        self.assertEqual(pa.PAUSE_INSET, 6.0)
        # a name starts 8 in from the plate's left edge (the field's own gutter is 2), and the longest of the
        # Russian list ("ЦЕПЬ СОБЫТИЙ", 132 wide in the alpha's font on a frame of the game) ends inside it
        start = 25.3 - 68.2 + 2 + pa.PAUSE_INSET
        self.assertAlmostEqual(start - (26.3 + pa.PAUSE_PLATE[0]), 8.1, delta=0.2)
        self.assertLess(start + 132, 26.3 + pa.PAUSE_PLATE[2] - 4)
        self.assertEqual(struct.unpack_from('<I', self.out, 4)[0], len(self.out))

    def test_a_list_laid_out_otherwise_is_left_alone(self):
        for other in (pause_movie(boxes=False), self.out):
            self.assertEqual(pa.patch_pause(other), other)
        made = pa.patch_pause(pause_movie(glow=False))                                      # (a button without the swelling blob: the plates all the same)
        self.assertTrue(pa.has_pause(made))


if __name__ == '__main__':
    unittest.main()
