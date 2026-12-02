#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The alpha mod's other menus (scripts/proto_alpha.py): every control's chosen state on the main
menu's plate (patch_controls), the menus' button without brackets (_brackets_off), the main
menu's other screens without their bracket and with the chosen button's plate (unbracketed,
picked), the pause screens without their column of panels (unpanelled) and their header's
categories on plates (patch_header). The movies here are made up: the parts as the game's."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import proto_alpha as pa  # noqa: E402
import proto_beta as pb  # noqa: E402
import proto_menu as pm  # noqa: E402
from test_proto_alpha import placed, sized_shape  # noqa: E402
from test_proto_beta_health import END, SHOW  # noqa: E402

S = 65536
BAR, TEXT, SWELL, ROW, OTHER = 1, 2, 3, 10, 11
RED = ((0, 0, 0, 102), (200, 0, 0, 0))
GLOW = bytes.fromhex('0102af0000ff0000020000000200000121')


def head():
    return b'GFX\x08' + b'\0\0\0\0' + b'\x08\0' + struct.pack('<HH', 0x1e00, 1)


def label(name):
    return pm.tag(43, name.encode() + b'\0')


def glowing(depth):
    f = {'move': 1, 'flags3': 1, 'depth': depth, 'rest': GLOW}
    return pm.tag(70, pb._build_place(f))


def control_movie(wide=True):
    """A list's button as the game's: a soft bar (the picture's shape, -1 to 1) scaled to a row,
    its name; chosen, the bar tinted red, a swell over it and the name glowing."""
    sx = round((307 if wide else 40) * S)
    row = (pm.tag(39, struct.pack('<HH', ROW, 2)
                  + label('UnHighlight') + placed(1, BAR, (sx, 15 * S, 0, 0, 0, 0), cx=((256, 256, 256, 128), None))
                  + placed(4, TEXT, (S, S, 0, 0, -3400, -40), name=b'mcLabel') + SHOW
                  + label('Highlight') + placed(1, None, (sx, 15 * S, 0, 0, 0, 0), cx=RED, move=1)
                  + placed(2, SWELL, (S, S, 0, 0, 100, 0)) + glowing(4) + SHOW + END))
    body = (sized_shape(BAR, None, (-1, 1, -1, 1)) + sized_shape(20, None, (0, 50, 0, 20))
            + pm.tag(39, struct.pack('<HH', TEXT, 1) + placed(1, 20, (S, S, 0, 0, 0, 0)) + SHOW + END)
            + pm.tag(39, struct.pack('<HH', SWELL, 2) + placed(1, 20, (S, S, 0, 0, 0, 0), cx=RED) + SHOW + SHOW + END)
            + row + placed(1, ROW, (S, S, 0, 0, 6000, 4000), name=b'row'))
    return pm.with_length(head() + body + SHOW + END)


def frames(data, sprite):
    out, frame, state = [[]], 0, None
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 39 and struct.unpack_from('<H', data, body)[0] == sprite:
            for c2, _, b2, e2 in pm.tags(data, body + 4, end):
                if c2 == 1:
                    out.append([])
                elif c2 in (26, 70):
                    out[-1].append(pb._parse_place(data, b2, c2, e2))
    return out


class ControlsTests(unittest.TestCase):
    def setUp(self):
        self.game = control_movie()
        self.made = pa.patch_controls(self.game)

    def test_the_chosen_bar_is_a_dark_plate_between_two_pale_lines(self):
        self.assertTrue(pa.has_controls(self.made))
        self.assertFalse(pa.has_controls(self.game))
        chosen = frames(self.made, ROW)[1]
        bar = next(f for f in chosen if f['depth'] == 1)
        self.assertEqual(bar['matrix'], (S, S, 0, 0, 0, 0))
        found = pa.shape_tag(self.made, bar['char'])
        self.assertIsNotNone(found)
        self.assertEqual(pa.shape_bounds(self.made, bar['char']), (-307.0, 307.0, -15.0, 15.0))
        plate = self.made[found[1]:found[2]]
        self.assertIn(bytes(pa.PAUSE_DARK + (pa.ROW_PLATE,)), plate)
        self.assertIn(bytes(pa.LINE + (pa.ROW_LINE[1],)), plate)

    def test_not_chosen_it_is_the_games(self):
        plain = frames(self.made, ROW)[0]
        self.assertEqual(next(f for f in plain if f['depth'] == 1)['char'], BAR)

    def test_no_swell_and_no_glow(self):
        chosen = frames(self.made, ROW)[1]
        self.assertEqual(next(f for f in chosen if f['depth'] == 2)['cx'][0][3], 0)
        self.assertEqual(next(f for f in chosen if f['depth'] == 4)['rest'][5], 0)

    def test_what_is_not_a_row_stays(self):
        narrow = control_movie(wide=False)
        self.assertEqual(pa.patch_controls(narrow), narrow)


def class_movie(pushes):
    """A movie with the menus' button's class (a DoInitAction naming protobutton) pushing these."""
    a = pm.Asm()
    a.push('protobutton'); a.op('Pop')
    for values in pushes:
        a.push(*values); a.op('Pop')
    code = a.bytes() + b'\0'
    return pm.with_length(head() + pm.tag(59, struct.pack('<H', 5) + code) + SHOW + END)


class BracketsTests(unittest.TestCase):
    def test_the_chosen_name_without_brackets(self):
        made = pa._brackets_off(class_movie([['text', '[', pm.Reg(1), 'mLabel'], [']']]))
        start = pm.movie_start(made)
        code, _, body, end = next(t for t in pm.tags(made, start, len(made)) if t[0] == 59)
        pushed = [a[4] for a in pm.actions(made, body + 2, end, []) if a[1] == 0x96]
        self.assertIn(['text', '', 1, 'mLabel'], pushed)
        self.assertIn([''], pushed)
        self.assertNotIn([']'], pushed)
        # the button is the register `this` is in (b120 pushed the number 1: "undefined" when chosen)
        label = next(v for v in pushed if v[0] == 'text')
        self.assertIsInstance(label[2], pm.Reg)

    def test_another_class_stays(self):
        game = class_movie([['text', 'x']])
        self.assertEqual(pa._brackets_off(game), game)


BUTTON, RAIL = 13, 30


def screen_movie(buttons=2, panels=False):
    """A screen of the main menu's: the bracket where every such screen has it, protoButtons (imported)."""
    sx, sy, x, y = pa.BRACKET
    body = pm.tag(57, b'protocontrols.swf\0' + struct.pack('<H', 1) + struct.pack('<H', BUTTON) + b'protoButton\0')
    body += sized_shape(RAIL, None, (-10, 10, -200, 200))
    body += placed(1, RAIL, (sx * S, sy * S, 0, 0, x * 20, y * 20))
    for i in range(buttons):
        body += placed(3 + i, BUTTON, (S, S, 0, 0, 5517, 4885 + 582 * i), name=f'mcBtn{i}'.encode())
    if panels:
        body += placed(20, RAIL, (S, S, 0, 0, 14000, 7000), name=b'mcPanels')
    return pm.with_length(head() + body + SHOW + END)


def root(data):
    return [pb._parse_place(data, body, code, end) for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data))
            if code in (26, 70)]


class FrontTests(unittest.TestCase):
    def test_the_bracket_is_not_shown(self):
        made = pa.unbracketed(screen_movie())
        rail = next(f for f in root(made) if f['depth'] == 1)
        self.assertEqual(rail['cx'][0][3], 0)
        self.assertTrue(all('cx' not in f for f in root(made) if f['depth'] != 1))

    def test_the_chosen_button_has_the_plate_under_the_list(self):
        made = pa.picked(screen_movie())
        self.assertTrue(pa.has_front_picker(made))
        pick = next(f for f in root(made) if f.get('name') == pa.PICK_NAME)
        self.assertLess(pick['depth'], 3)                       # under the buttons
        start = pm.movie_start(made)
        code = b''.join(made[b:e] for c, _, b, e in pm.tags(made, start, len(made)) if c == 39)
        for name in (b'mcBtn0', b'mcBtn1', b'_currentframe'):   # its script reads which button is lit
            self.assertIn(name, code)
        self.assertEqual(pa.picked(made), made)                 # (once)

    def test_one_button_is_no_list(self):
        game = screen_movie(buttons=1)
        self.assertEqual(pa.picked(game), game)

    def test_the_pause_screens_panels_are_not_shown(self):
        made = pa.unpanelled(screen_movie(panels=True))
        self.assertEqual(next(f for f in root(made) if f.get('name') == b'mcPanels')['cx'][0][3], 0)

    def test_the_screens_steps(self):
        made = pa.patch_front('protoextras.gfx', screen_movie(panels=True))
        self.assertTrue(pa.has_front_picker(made))
        self.assertNotIn('cx', next(f for f in root(made) if f.get('name') == b'mcPanels'))
        made = pa.patch_front('protoquit.gfx', screen_movie(panels=True))
        self.assertFalse(pa.has_front_picker(made))


TAB, HEADER, PICTURE, LABEL_TEXT, BLUR = 40, 41, 42, 43, 44


def header_movie():
    """The pause screens' header as the game's: a category on a picture, its name, its blur."""
    body = sized_shape(PICTURE, None, (-100, 100, -16, 16)) + sized_shape(45, None, (0, 50, 0, 20))
    body += pm.tag(39, struct.pack('<HH', LABEL_TEXT, 1) + placed(1, 45, (S, S, 0, 0, 0, 0)) + SHOW + END)
    body += pm.tag(39, struct.pack('<HH', BLUR, 1) + placed(1, 45, (S, S, 0, 0, 0, 0)) + SHOW + END)
    body += pm.tag(39, struct.pack('<HH', TAB, 2)
                   + label('highlight') + placed(1, PICTURE, (S, S, 0, 0, 0, 0))
                   + placed(3, LABEL_TEXT, (S, S, 0, 0, -2760, -318), name=b'txtLabel')
                   + placed(4, BLUR, (S, S, 0, 0, 0, 0), name=b'mcTextBlur', cx=((0, 0, 0, 256), (255, 204, 204, 0))) + SHOW
                   + label('unhighlight') + placed(1, None, (S, S, 0, 0, 20, 0), cx=((205, 205, 205, 256), (39, 0, 0, 0)), move=1)
                   + SHOW + END)
    body += pm.tag(39, struct.pack('<HH', HEADER, 1) + placed(13, TAB, (S, S, 0, 0, 0, 0), name=b'mcCategoryMid') + SHOW + END)
    body += pm.tag(56, struct.pack('<H', 1) + struct.pack('<H', HEADER) + b'protoheader\0')
    return pm.with_length(head() + body + SHOW + END)


class HeaderTests(unittest.TestCase):
    def test_the_categories_on_plates(self):
        game = header_movie()
        made = pa.patch_header(game)
        self.assertTrue(pa.has_header(made))
        self.assertFalse(pa.has_header(game))
        tab = [f for frame in frames(made, TAB) for f in frame]
        plate = [f for f in tab if f['depth'] == 1]
        self.assertTrue(all(f['matrix'] == (S, S, 0, 0, 0, 0) and f['cx'] == ((256, 256, 256, 256), None) for f in plate))
        x0, x1, y0, y1 = pa.shape_bounds(made, plate[0]['char'])
        self.assertEqual((x0, x1), (-97.0, 97.0))               # the picture's width, a little apart
        self.assertLess(y1 - y0, 32)
        self.assertEqual(next(f for f in tab if f['depth'] == 4)['cx'][0][3], 0)   # no blur

    def test_another_build_stays(self):
        game = control_movie()
        self.assertEqual(pa.patch_header(game), game)


class WiredTests(unittest.TestCase):
    def test_the_menus_make_them_with_the_alpha_hud(self):
        source = (Path(__file__).resolve().parents[1] / 'scripts' / 'proto_menu.py').read_text(encoding='utf-8')
        self.assertIn('proto_alpha.patch_control_movie', source)
        self.assertIn('proto_alpha.patch_header', source)
        self.assertIn('proto_alpha.patch_front', source)
        for name in pa.CONTROL_MOVIES + pa.FRONT_SCREENS + pa.PAUSE_PANELS:
            self.assertTrue(name in pm.ALPHA_MENUS or name in pm.MARKERS, name)
            self.assertIn(name, pm.MARKERS)


if __name__ == '__main__':
    unittest.main()
