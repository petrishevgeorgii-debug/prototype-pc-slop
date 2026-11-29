#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The 2008 mod's objective popup (scripts/proto_beta.py, patch_popup): the game's scan lines and
flash not shown, a dark box between two brackets that comes and goes with the popup, the title and
the text centred in it; the bracket's picture, shown nowhere else; and the minimap's zoom that
goes with the 2008 minimap. The movie here is made up: the popup's parts as the game's."""
import json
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
from test_proto_alpha import sized_shape  # noqa: E402

PIECE_PICTURE, PIECE, FLAT = 1, 20, 21
TEXT_MESSAGE, TEXT_TITLE = 25, 26
ART, MESSAGE, TITLE, FLASH, HEALTH, POPUP = 30, 31, 32, 33, 40, 50
FRAMES, OUTRO = 60, 40


def edit_text(char, bounds, align=1, text=b'<p align="right"><font face="BodyFont">MESSAGE</font></p>'):
    """A DefineEditText as the game's: a font, a colour and a layout, HTML, with a first text."""
    w = pb._BitWriter()
    values = [round(v * 20) for v in bounds]
    n = pb._nbits(*values)
    w.u(n, 5)
    for v in values:
        w.s(v, n)
    body = (struct.pack('<H', char) + w.bytes() + bytes((0xed, 0x23)) + struct.pack('<HH', 136, 400)
            + bytes((255, 234, 207, 255)) + bytes((align,)) + struct.pack('<HHHh', 0, 0, 0, -140) + b'\0' + text + b'\0')
    return pm.tag(37, body)


def label(name):
    return pm.tag(43, name + b'\0')


def moved(depth, alpha):
    return pm.tag(26, pb._build_place({'move': 1, 'depth': depth, 'cx': ((256, 256, 256, alpha), None)}))


def popup_sprite():
    tags = [place(1, ART, (9200, -360), cx=((256, 256, 256, 0), None)),
            place(24, MESSAGE, (0, -100), name=b'mcMessage'), place(26, TITLE, (0, -100), name=b'mcTitle'), SHOW,
            label(b'INTRO'), place(28, FLASH, (-4500, -562)), SHOW, moved(1, 128), SHOW, moved(1, 256), SHOW]
    tags += [SHOW] * (OUTRO - 4)
    tags += [label(b'OUTRO')] + [SHOW] * (FRAMES - OUTRO)
    return pm.tag(39, struct.pack('<HH', POPUP, FRAMES) + b''.join(tags) + END)


def movie(texts=True):
    head = b'GFX\x08' + b'\0\0\0\0' + b'\x08\0' + struct.pack('<HH', 0x1e00, 1)
    body = (image(PIECE_PICTURE, pb.POPUP_PICTURE) + sized_shape(PIECE, PIECE_PICTURE, (0, 64, 0, 64)) + shape(FLAT)
            + edit_text(TEXT_MESSAGE, (-2, 848.15, -2, 63.05))
            + edit_text(TEXT_TITLE, (-2, 847.95, -2, 30.95), text=b'<p align="right">TITLE</p>')
            + sprite(ART, place(1, FLAT)) + sprite(FLASH, place(1, FLAT))
            + sprite(MESSAGE, place(1, TEXT_MESSAGE if texts else FLAT, (-6100, 302)))
            + sprite(TITLE, place(1, TEXT_TITLE if texts else FLAT, (-6100, -338)))
            + sprite(HEALTH, place(1, PIECE))
            + popup_sprite()
            + place(100, HEALTH, (1657, 945), name=b'healthHUD')
            + place(200, POPUP, (12800, 11800), name=b'popupHUD'))
    return pm.with_length(head + body + SHOW + END)


def timeline(data, sprite_id):
    """[[fields of the places of each frame]] of a sprite."""
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 39 and struct.unpack_from('<H', data, body)[0] == sprite_id:
            frames, now = [], []
            for c2, _, b2, e2 in pm.tags(data, body + 4, end):
                if c2 in (26, 70):
                    now.append(pb._parse_place(data, b2, c2, e2))
                elif c2 == 1:
                    frames.append(now)
                    now = []
            return frames
    return None


class PopupTests(unittest.TestCase):
    def setUp(self):
        self.out = pb.patch_popup(movie())
        self.frames = timeline(self.out, POPUP)

    def test_the_box_and_its_brackets_are_under_the_texts(self):
        self.assertTrue(pb.has_popup(self.out))
        self.assertFalse(pb.has_popup(movie()))
        first = {f['depth']: f for f in self.frames[0]}
        box, left, right = first[2], first[3], first[4]
        self.assertLess(max(2, 3, 4), 24)                               # under the title and the text
        self.assertNotIn(box['char'], pb._char_ids(movie()))            # a new shape: the box
        w, h = pb.POPUP_BOX
        code, body, end = pa.shape_tag(self.out, box['char'])
        self.assertEqual(pa.shape_polygon(self.out[body:end]),
                         [(-w * 10, -h * 10), (w * 10, -h * 10), (w * 10, h * 10), (-w * 10, h * 10)])
        self.assertEqual(box['matrix'][4:], (0, 200))                   # its middle a little below the popup's own
        self.assertEqual(box['cx'], ((0, 0, 0, 0), None))               # black, and nothing until the popup comes
        self.assertEqual(left['char'], PIECE)
        self.assertEqual(right['char'], PIECE)
        # the brackets at the box's two ends, as tall as it, the right one the left one's mirror
        self.assertAlmostEqual(left['matrix'][0] / 65536, pb.POPUP_BRACKET / 64, places=3)
        self.assertAlmostEqual(left['matrix'][1] / 65536, h / 64, places=3)
        self.assertEqual(right['matrix'][0], -left['matrix'][0])
        self.assertEqual(left['matrix'][4:], (-w * 10, 200 - h * 10))
        self.assertEqual(right['matrix'][4:], (w * 10, 200 - h * 10))
        self.assertEqual(struct.unpack_from('<I', self.out, 4)[0], len(self.out))
        self.assertEqual(pb.patch_popup(movie()), self.out)             # the same each time

    def test_the_box_comes_and_goes_with_the_popup(self):
        def alpha(frame, depth):
            found = [f['cx'][0][3] for f in self.frames[frame] if f['depth'] == depth and f['move'] and 'cx' in f]
            return found[-1] if found else None
        self.assertEqual(alpha(1, 2), 0)                                # INTRO: from nothing
        self.assertEqual(alpha(1 + pb.POPUP_FADE, 2), pb.POPUP_DARK)    # there, as dark as the footage's
        self.assertEqual(alpha(1 + pb.POPUP_FADE, 3), 256)
        self.assertTrue(0 < alpha(1 + pb.POPUP_FADE // 2, 2) < pb.POPUP_DARK)
        self.assertIsNone(alpha(OUTRO, 2))                              # stays while the popup stays
        self.assertEqual(alpha(OUTRO + 2 * pb.POPUP_FADE, 2), 0)        # gone before the popup's end
        self.assertEqual(alpha(OUTRO + 2 * pb.POPUP_FADE, 4), 0)
        self.assertEqual(len(self.frames), FRAMES)

    def test_the_games_scan_lines_and_flash_are_never_seen(self):
        for frame in self.frames:
            for f in frame:
                if f['depth'] in (1, 28):
                    self.assertEqual(f['cx'][0][3], 0, f)
        health = pb._places(self.out, HEALTH)                           # the piece by the health bar: not there
        self.assertEqual(health[0]['cx'], ((256, 256, 256, 0), None))

    def test_the_title_and_the_text_are_centred_in_white(self):
        for char, sprite_id, rise in ((TEXT_MESSAGE, MESSAGE, pb.POPUP_RISE[b'mcMessage']), (TEXT_TITLE, TITLE, pb.POPUP_RISE[b'mcTitle'])):
            x0, x1, y0, y1, align = pb.text_field(self.out, char)
            self.assertAlmostEqual(x1 - x0, pb.POPUP_TEXT, delta=0.11)
            self.assertEqual(align, 2)
            self.assertLess(pb.POPUP_TEXT, pb.POPUP_BOX[0] - 2 * pb.POPUP_BRACKET)   # between the brackets
            before = pb.text_field(movie(), char)
            self.assertEqual((y0, y1), before[2:4])                     # as tall as it was
            inner = pb._places(self.out, sprite_id)[0]
            self.assertAlmostEqual(inner['matrix'][4] / 20 + (x0 + x1) / 2, pb.POPUP_AT[0], delta=0.06)   # about the box's middle
            was = pb._places(movie(), sprite_id)[0]['matrix'][5]
            self.assertEqual(inner['matrix'][5], was - round(rise * 20))
            code, body, end = next(t for t in ((c, b, e) for c, _, b, e in pm.tags(self.out, pm.movie_start(self.out), len(self.out)))
                                   if t[0] == 37 and struct.unpack_from('<H', self.out, t[1])[0] == char)
            tag = self.out[body:end]
            self.assertIn(b'align="center"', tag)
            self.assertNotIn(b'align="right"', tag)
            self.assertIn(bytes((255, 255, 255, 255)), tag)             # white

    def test_a_popup_laid_out_otherwise_stays(self):
        other = movie(texts=False)
        self.assertEqual(pb.patch_popup(other), other)
        self.assertEqual(pb.patch_popup(b'GFX\x08' + struct.pack('<I', 21) + b'\x08\0' + struct.pack('<HH', 0x1e00, 1) + SHOW + END)[8:],
                         (b'\x08\0' + struct.pack('<HH', 0x1e00, 1) + SHOW + END))

    def test_the_bracket_is_a_heavy_white_line_down_and_two_arms(self):
        size = (128, 128)
        picture = pb._bracket(size, (0, 0, 128, 128))
        self.assertEqual(picture.size, size)
        self.assertIs(pb.BETA_PICTURES[pb.POPUP_PICTURE], pb._bracket)
        alpha = picture.getchannel('A')
        stroke_x = 9.0 / pb.POPUP_BRACKET * 128         # the line's width in the picture, each way
        stroke_y = 9.0 / pb.POPUP_BOX[1] * 128

        def cover(box):
            crop = alpha.crop(box)
            return sum(crop.tobytes()) / (255.0 * crop.width * crop.height)
        self.assertGreater(cover((2, 8, int(stroke_x) - 3, 120)), 0.80)                 # the line down its left side
        self.assertGreater(cover((int(stroke_x) + 4, 1, 124, int(stroke_y) - 1)), 0.70)     # the arm at the top
        self.assertGreater(cover((int(stroke_x) + 4, 128 - int(stroke_y) + 1, 124, 127)), 0.70)   # ... and at the bottom
        self.assertLess(cover((int(stroke_x) + 6, int(stroke_y) + 5, 126, 128 - int(stroke_y) - 5)), 0.01)   # open to the right
        r, g, b, _ = picture.getpixel((6, 64))
        self.assertGreater(min(r, g, b), 200)


def exported(*pairs):
    return pm.tag(56, struct.pack('<H', len(pairs)) + b''.join(struct.pack('<H', char) + name + b'\0' for char, name in pairs))


LABEL = b'<p align="left"><font face="BodyFont" size="20" color="#ffeacf" letterSpacing="%s" kerning="1">LABEL</font></p>'
BUTTON, BLUR, OVERLAY_, HINT = 60, 61, 62, 63
L_PLAIN, L_BLUR, L_CHOSEN, L_OFF = 70, 71, 72, 73


def pause_movie():
    head = b'GFX\x08' + b'\0\0\0\0' + b'\x08\0' + struct.pack('<HH', 0x1e00, 1)
    body = (shape(FLAT)
            + edit_text(L_PLAIN, (-2, 151.15, -2, 29.4), align=0, text=LABEL % b'2.000000')
            + edit_text(L_BLUR, (-2, 149.75, -2, 29.35), align=0, text=LABEL % b'2.000000')
            + edit_text(L_CHOSEN, (-2, 151.15, -2, 30.35), align=0, text=LABEL % b'2.000000')
            + edit_text(L_OFF, (-2, 150.65, -2, 28.35), align=0, text=LABEL % b'0.000000')
            + sprite(BLUR, place(1, L_BLUR, (-1964, -348), name=b'txtLabel'))
            + sprite(BUTTON, place(1, L_PLAIN, (-1364, -288), name=b'txtLabel'), place(2, BLUR, (618, 60), name=b'mcTextBlur'),
                     place(3, L_CHOSEN, (-1364, -288), name=b'txtLabel'), place(4, L_OFF, (-1374, -288), name=b'txtLabel'))
            + sprite(HINT, place(1, FLAT))
            + sprite(OVERLAY_, place(25, BUTTON, (506, -3244), name=b'mcBtn0'),
                     place(106, HINT, (-842, 6930), name=b'mcHint2'), place(107, HINT, (-842, 7490), name=b'mcHint1'))
            + exported((BUTTON, b'PauseButton'), (OVERLAY_, b'PauseOverlay')))
    return pm.with_length(head + body + SHOW + END)


class PauseFitTests(unittest.TestCase):
    """The pause list with the 2008 font: its texts fitted to their column (_pause_fit)."""

    def test_the_buttons_texts_are_smaller_and_closer_set(self):
        out = pb._pause_fit(pause_movie())
        for char in (L_PLAIN, L_BLUR, L_CHOSEN):
            self.assertEqual(pb.text_format(pause_movie(), char), (20.0, 2.0))
            self.assertEqual(pb.text_format(out, char), (float(pb.PAUSE_LABEL_SIZE), pb.PAUSE_LABEL_SPACING))
            self.assertEqual(pb.text_field(out, char), pb.text_field(pause_movie(), char))   # the fields as they were
        self.assertEqual(pb.text_format(out, L_OFF), (float(pb.PAUSE_LABEL_SIZE), 0.0))        # set closer already: stays
        tag = next(out[b:e] for c, _, b, e in pm.tags(out, pm.movie_start(out), len(out))
                   if c == 37 and struct.unpack_from('<H', out, b)[0] == L_PLAIN)
        self.assertIn(b'size="%d"' % pb.PAUSE_LABEL_SIZE, tag)
        self.assertNotIn(b'size="20"', tag)
        self.assertEqual(struct.unpack_from('<I', out, 4)[0], len(out))

    def test_the_hints_are_smaller_about_their_left_ends(self):
        out = pb._pause_fit(pause_movie())
        hints = {f['name']: f['matrix'] for f in pb._places(out, OVERLAY_) if f.get('name', b'').startswith(b'mcHint')}
        self.assertEqual(len(hints), 2)
        for name, at in ((b'mcHint2', (-842, 6930)), (b'mcHint1', (-842, 7490))):
            self.assertAlmostEqual(hints[name][0] / 65536, pb.PAUSE_HINTS, places=3)
            self.assertAlmostEqual(hints[name][1] / 65536, pb.PAUSE_HINTS, places=3)
            self.assertEqual(hints[name][4:], at)
        button = next(f for f in pb._places(out, OVERLAY_) if f.get('name') == b'mcBtn0')
        self.assertEqual(button['matrix'][:2], (65536, 65536))                              # the buttons where they were

    def test_the_longest_texts_fit_their_column(self):
        # Measured on a frame of the game with the 2008 font: 14.54 to the em at 20, 2.24 between
        # letters at 2; "ЦЕПЬ СОБЫТИЙ" is 8.97 em of ink and eleven gaps, "WEB OF INTRIGUE" 9.77 and fourteen.
        for ink, gaps in ((8.97, 11), (9.77, 14)):
            was = ink * 14.54 + 2.24 * gaps
            now = ink * 14.54 * pb.PAUSE_LABEL_SIZE / 20 + 2.24 * pb.PAUSE_LABEL_SPACING / 2 * gaps
            self.assertGreater(was, 149)            # the field is 153 wide with a gutter of 2 at each end
            self.assertLess(now, 147)
        # the hints: "ВЫБЕРИТЕ МЕНЮ" is 9.95 em at 17.2 to the em; after its sign it ends within the
        # dark edge of the map's frame (249 to 260), short of the map itself
        self.assertLess(93 + 30 * pb.PAUSE_HINTS + 9.95 * 17.2 * pb.PAUSE_HINTS, 258)
        self.assertGreater(93 + 30 + 9.95 * 17.2, 280)          # (as it was: well over the map)

    def test_without_the_list_nothing_changes(self):
        bare = b'GFX\x08' + struct.pack('<I', 21) + b'\x08\0' + struct.pack('<HH', 0x1e00, 1) + SHOW + END
        self.assertEqual(pb._pause_fit(bare), bare)
        self.assertEqual(pb.edit_text_format(pause_movie(), 999, size=10), pause_movie())


class ZoomTests(unittest.TestCase):
    def test_the_maps_zoom_goes_with_the_hud_that_was_made(self):
        with tempfile.TemporaryDirectory() as tmp:
            stamp = Path(tmp) / 'menu.json'
            self.assertIsNone(pm.minimap_zoom(tmp))
            stamp.write_text(json.dumps({'key': 'k', 'display': False, 'alpha': False, 'beta': False}))
            self.assertIsNone(pm.minimap_zoom(tmp))
            stamp.write_text(json.dumps({'key': 'k', 'display': False, 'alpha': False, 'beta': True}))
            self.assertEqual(pm.minimap_zoom(tmp), pb.BETA_ZOOM)
            stamp.write_text(json.dumps({'key': 'k', 'display': False, 'alpha': True, 'beta': False}))
            self.assertEqual(pm.minimap_zoom(tmp), pa.ALPHA_ZOOM)
        # three zooms the engine takes (game/p1/minimap.cpp: 20 to 400), each under the game's own
        for mine, game in zip(pb.BETA_ZOOM, (220, 160, 75)):
            self.assertTrue(20 <= mine < game, (mine, game))


if __name__ == '__main__':
    unittest.main()
