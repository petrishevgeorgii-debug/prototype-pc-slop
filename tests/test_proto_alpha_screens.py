#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The alpha mod's loading screen and pause list (scripts/proto_alpha.py: patch_loading,
patch_pause). The movies here are made up: the parts placed and named as the game's."""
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
FLAT, T_HINT, T_WORD = 5, 6, 7
FRAME, LOGO, SIGN, HINT = 10, 11, 12, 13
CREAM, RED = ((0, 0, 0, 256), (255, 204, 153, 0)), (153, 0, 0)


def red_text(char, bounds):
    """An edit text in the game's dark red (edit_text's is cream)."""
    return edit_text(char, bounds).replace(bytes((255, 234, 207, 255)), bytes(RED + (255,)), 1)


def loading_movie(hint=True, moving=False):
    body = (shape(FLAT) + edit_text(T_HINT, (-2, 997.95, -2, 109.05)) + red_text(T_WORD, (-2, 245.4, -2, 34.95))
            + sprite(FRAME, place(1, FLAT))
            + sprite(LOGO, place(1, FLAT, cx=CREAM))
            + sprite(SIGN, place(1, FLAT, scale=49152), place(5, FLAT, scale=49152), place(7, T_WORD, (-2434, 480)),
                     *([SHOW] if moving else []))
            + sprite(HINT, place(1, T_HINT, (-9960, -1070), name=b'txt'))
            + place(1, FRAME, (2, 10), name=b'mcFrame')
            + place(2, LOGO, (19442, 12240), name=b'mcLogo')
            + place(6, SIGN, (12800, 12230), name=b'mcLoadIcon', cx=((256, 256, 256, 128), None))
            + (place(18, HINT, (12800, 7200), name=b'mcHint') if hint else b''))
    return pm.with_length(HEAD + body + SHOW + END)


class LoadingTests(unittest.TestCase):
    def setUp(self):
        self.game = loading_movie()
        self.out = pa.patch_loading(self.game)
        self.root = {f['name']: f for f in pa._root_places(self.out)[0] if 'name' in f}

    def plate(self, sprite_id, at):
        """The plate's rectangle and its lines' heights on the screen, from a sprite's first three depths."""
        inside = {f['depth']: f for f in pb._places(self.out, sprite_id)}
        rects = []
        for depth in pa.LOAD_DEPTHS:
            sx, sy, _, _, tx, ty = inside[depth]['matrix']
            rects.append((at[0] + tx / 20, at[1] + ty / 20, at[0] + tx / 20 + sx / 65536, at[1] + ty / 20 + sy / 65536))
        return rects, inside

    def test_the_logo_is_at_the_top_in_the_middle(self):
        sx, sy, _, _, tx, ty = self.root[b'mcLogo']['matrix']
        self.assertEqual((tx / 20, ty / 20), pa.LOAD_LOGO[:2])
        self.assertAlmostEqual(sx / 65536, pa.LOAD_LOGO[2], places=3)
        self.assertAlmostEqual(sy / 65536, pa.LOAD_LOGO[2], places=3)
        self.assertEqual(pa.LOAD_LOGO, pa.MAIN_LOGO[:1] + (150.0,) + pa.MAIN_LOGO[2:])     # the main menu's, a little higher
        self.assertEqual(self.root[b'mcFrame']['matrix'][4:], (2, 10))                      # the ground where it was

    def test_the_hint_lies_on_a_plate_of_its_own_sprite(self):
        self.assertTrue(pa.has_loading(self.out))
        self.assertFalse(pa.has_loading(self.game))
        rects, inside = self.plate(HINT, (640.0, 360.0))
        x0, y0, x1, y1 = pa.LOAD_HINT
        for got, want in zip(rects[0], (x0, y0, x1, y1)):
            self.assertAlmostEqual(got, want, delta=0.06)
        for line, y in zip(rects[1:], (y0, y1)):                                            # a pale line along its top and its bottom
            self.assertAlmostEqual((line[1] + line[3]) / 2, y, delta=0.06)
            self.assertAlmostEqual(line[3] - line[1], pa.MAIN_LINE, delta=0.01)
            self.assertAlmostEqual(line[0], x0, delta=0.06)
        self.assertEqual(inside[1]['cx'][0][3], pa.LOAD_PLATE_ALPHA)
        text = next(f for f in inside.values() if f.get('name') == b'txt')
        self.assertGreater(text['depth'], max(pa.LOAD_DEPTHS))                              # the text over them
        self.assertEqual(text['matrix'][4:], (-9960, -1070))                                # ... where it was
        # the game's text field lies in the plate: 140 to 1140 across, 304 to 416 down
        self.assertTrue(x0 < 140 and x1 > 1140 and y0 < 304 and y1 > 416)
        self.assertEqual(self.root[b'mcHint']['matrix'][4:], (12800, 7200))

    def test_the_turning_sign_lies_on_a_plate_and_is_as_faint_as_it_was(self):
        rects, inside = self.plate(SIGN, (640.0, 611.5))
        for got, want in zip(rects[0], pa.LOAD_SIGN):
            self.assertAlmostEqual(got, want, delta=0.06)
        self.assertEqual(self.root[b'mcLoadIcon']['cx'][0][3], 256)                         # the plate whole ...
        self.assertEqual(inside[1]['cx'][0][3], pa.LOAD_PLATE_ALPHA)
        parts = [f for d, f in inside.items() if d > max(pa.LOAD_DEPTHS)]
        self.assertEqual(len(parts), 3)
        self.assertEqual([f['cx'][0][3] for f in parts], [128, 128, 128])                   # ... the sign and its word half seen, as the game's
        self.assertEqual(sorted(f['depth'] for f in parts), [4, 8, 10])                     # in their order, over the plate

    def test_the_colours_are_the_huds(self):
        self.assertEqual(text_colour(self.game, T_HINT), (255, 234, 207))
        self.assertEqual(text_colour(self.out, T_HINT), pa.WHEEL_WHITE)                     # cream: white
        self.assertEqual(text_colour(self.out, T_WORD), tuple(round(c * (153 / 255) ** 1.5) for c in pa.LINE))   # dark red: a dim bone
        logo = pb._places(self.out, LOGO)[0]
        self.assertEqual(logo['cx'], ((0, 0, 0, 256), pa.WHEEL_WHITE + (0,)))
        self.assertEqual(set(pa.LOADING_SIGNS), {'protoloading__I12.dds', 'protoloading__I15.dds'})

    def test_a_sign_of_the_games_in_bone(self):
        from PIL import Image, ImageDraw
        game = Image.new('RGBA', (64, 64), (0, 0, 0, 0))
        ImageDraw.Draw(game).ellipse((8, 8, 56, 56), fill=(200, 10, 10, 255))
        made = pa._bone_sign(game)(game.copy())
        r, g, b, a = made.getpixel((32, 32))
        self.assertEqual(a, 255)
        self.assertTrue(r > 150 and r - b < 40 and r >= g >= b)                             # bone, no red
        self.assertEqual(made.getpixel((1, 1))[3], 0)

    def test_a_screen_laid_out_otherwise_is_left_alone(self):
        for other in (loading_movie(hint=False), loading_movie(moving=True), self.out):
            with self.assertRaises(ValueError):
                pa.patch_loading(other)


BOX_PICTURE, GLOW_PICTURE, DASH_PICTURE = 1, 2, 3
BOX_SHAPE, GLOW_SHAPE, DASH_SHAPE, MASK = 20, 21, 22, 23
L_PLAIN, L_BLUR, L_CHOSEN, L_OFF = 30, 31, 32, 33
BLUR, HOLDER, PULSE, BOX, DASH, BUTTON, OVERLAY = 40, 41, 42, 43, 44, 45, 46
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


def pause_movie(glow=True, taken=False):
    """The pause list as the game's: a button of four states (its name plain, chosen and off, a
    clipping rectangle, a faint blob and, chosen, the blob swelling), a box behind it, dashes
    under the group."""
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
    body = (image(BOX_PICTURE, pa.PAUSE_BOXES[0]) + image(GLOW_PICTURE, pa.PAUSE_GLOW) + image(DASH_PICTURE, pa.PAUSE_DASH)
            + shape(BOX_SHAPE, BOX_PICTURE) + shape(GLOW_SHAPE, GLOW_PICTURE) + shape(DASH_SHAPE, DASH_PICTURE) + shape(MASK)
            + edit_text(L_PLAIN, (-2, 151.15, -2, 29.4), align=0) + edit_text(L_BLUR, (-2, 149.75, -2, 29.35), align=0)
            + edit_text(L_CHOSEN, (-2, 151.15, -2, 30.35), align=0) + edit_text(L_OFF, (-2, 150.65, -2, 28.35), align=0)
            + sprite(BLUR, place(1, L_BLUR, (-1964, -348), name=b'txtLabel'))
            + sprite(HOLDER, place(1, GLOW_SHAPE)) + pulse
            + sprite(BOX, place(1, BOX_SHAPE, name=b'mcButton'))
            + sprite(DASH, place(1, DASH_SHAPE)) + button
            + sprite(OVERLAY, place(1, MASK, (640, 2096)), place(7, BOX, (526, -3218), name=b'mcBk0'),
                     *([place(pa.PAUSE_LINES_DEPTH, MASK)] if taken else []),
                     place(25, BUTTON, (506, -3244), name=b'mcBtn0'), place(120, DASH, (606, 298), cx=((256, 256, 256, 154), None)))
            + exported((BUTTON, b'PauseButton'), (OVERLAY, b'PauseOverlay')))
    return pm.with_length(HEAD + body + SHOW + END)


def timeline(data, sprite_id):
    return pa._timeline(data, sprite_id)


class PauseTests(unittest.TestCase):
    def setUp(self):
        self.game = pause_movie()
        self.out = pa.patch_pause(self.game)

    def test_the_boxes_the_faint_blob_and_the_dashes_are_gone(self):
        self.assertTrue(pa.has_pause(self.out))
        self.assertFalse(pa.has_pause(self.game))
        box = pb._places(self.out, BOX)[0]
        self.assertEqual(box['cx'][0][3], 0)
        faint = next(f for f in pb._places(self.out, BUTTON) if f.get('char') == HOLDER)
        self.assertEqual(faint['cx'][0][3], 0)
        dash = next(f for f in pb._places(self.out, OVERLAY) if f.get('char') == DASH)
        self.assertEqual(dash['cx'][0][3], 0)
        back = next(f for f in pb._places(self.out, OVERLAY) if f.get('name') == b'mcBk0')
        self.assertEqual(back['matrix'][4:], (526, -3218))                                  # (the boxes' sprites stay where they were)

    def test_the_chosen_button_lies_on_a_still_pale_plate(self):
        frames = timeline(self.out, PULSE)
        first = frames[0][0]
        self.assertNotIn(first['char'], pb._char_ids(self.game))                            # the plate: a sprite of the movie's own
        for frame in frames:                                                                # no swelling, no fading
            for f in frame:
                self.assertEqual(f['matrix'], (65536, 65536, 0, 0, 0, 0))
                self.assertEqual(f['cx'], ((256, 256, 256, 256), None))
        half, tall = pa.PAUSE_ROW
        plate = {f['depth']: f for f in pb._places(self.out, first['char'])}
        sx, sy, _, _, tx, ty = plate[1]['matrix']
        self.assertEqual((tx / 20, ty / 20, sx / 65536, sy / 65536), (-half, -tall, 2 * half, 2 * tall))
        self.assertEqual(plate[1]['cx'][0][3], pa.PAUSE_ROW_ALPHA)
        for depth, y in ((2, -tall), (3, tall)):                                            # a fine line along its top and its bottom
            line = plate[depth]['matrix']
            self.assertAlmostEqual(line[5] / 20 + line[1] / 65536 / 2, y, delta=0.06)
            self.assertEqual(tuple(round(v * 255 / 256) for v in plate[depth]['cx'][0][:3]), pa.LINE)
        # the game's button clips what lies under its name to -18.1 .. 17.7, and places the blob 0.7 above
        # its own middle: both lines are inside
        self.assertGreater(-0.7 - tall - pa.BAR_LINE / 2, -18.0)
        self.assertLess(-0.7 + tall + pa.BAR_LINE / 2, 17.6)
        glow = next(f for f in pb._places(self.out, BUTTON) if f.get('name') == b'mcButtonGlow')
        self.assertEqual(glow['char'], PULSE)                                               # the button's own place for it

    def test_each_group_lies_between_two_lines(self):
        lines = next(f for f in pb._places(self.out, OVERLAY) if f['depth'] == pa.PAUSE_LINES_DEPTH)
        self.assertEqual(lines['matrix'], (65536, 65536, 0, 0, 0, 0))
        inside = sorted(pb._places(self.out, lines['char']), key=lambda f: f['depth'])
        self.assertEqual(len(inside), 4)
        left, right = pa.PAUSE_COLUMN
        for f, y in zip(inside, pa.PAUSE_GROUPS):
            sx, sy, _, _, tx, ty = f['matrix']
            self.assertAlmostEqual(tx / 20, left, delta=0.06)
            self.assertAlmostEqual(sx / 65536, right - left, delta=0.01)
            self.assertAlmostEqual(ty / 20 + sy / 65536 / 2, y, delta=0.06)
        # the game's buttons stand at -162 to -7 and at 44 to 160, 39 apart: the lines clear of them
        top, low, top2, low2 = pa.PAUSE_GROUPS
        self.assertTrue(top < -162.2 - 18 and -7.3 + 18 < low < top2 < 43.9 - 18 and low2 > 159.9 + 18)
        depths = [f['depth'] for f in pb._places(self.out, OVERLAY)]
        self.assertTrue(7 < pa.PAUSE_LINES_DEPTH < 25 and depths.count(pa.PAUSE_LINES_DEPTH) == 1)   # over the boxes, under the buttons

    def test_the_names_are_bone_white_and_dim(self):
        self.assertEqual(text_colour(self.out, L_PLAIN), pa.LINE)
        self.assertEqual(text_colour(self.out, L_CHOSEN), pa.WHEEL_WHITE)
        self.assertEqual(text_colour(self.out, L_OFF), pa.PAUSE_NAMES['disabled'])
        blur = [f for frame in timeline(self.out, BUTTON) for f in frame if f['depth'] == 2]
        self.assertEqual(blur[0]['cx'][1][:3], pa.alpha_colour((142, 122, 68)))             # the dark gold of the name's shadow
        self.assertEqual(blur[1]['cx'][1][:3], pa.WHEEL_WHITE)
        self.assertEqual(struct.unpack_from('<I', self.out, 4)[0], len(self.out))

    def test_a_list_laid_out_otherwise_is_left_alone(self):
        for other in (pause_movie(glow=False), pause_movie(taken=True), self.out):
            self.assertEqual(pa.patch_pause(other), other)


if __name__ == '__main__':
    unittest.main()
