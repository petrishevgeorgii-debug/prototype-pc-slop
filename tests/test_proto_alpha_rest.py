#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The alpha mod's objective popup and the rest of its HUD (scripts/proto_alpha.py: patch_popup,
patch_rest, alpha_colour, the meters' icons and the popups' panels), and the BC1 pictures the
panels are kept as (scripts/proto_beta.py). The movies here are made up: the parts as the game's."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import proto_alpha as pa  # noqa: E402
import proto_beta as pb  # noqa: E402
import proto_menu as pm  # noqa: E402
from test_proto_beta_health import END, SHOW, place, shape, sprite  # noqa: E402
from test_proto_beta_popup import (ART, FLASH, FRAMES, MESSAGE, OUTRO, POPUP, TEXT_MESSAGE, TEXT_TITLE, TITLE,  # noqa: E402
                                   edit_text, movie, timeline)

POPUP_AT = (640.0, 590.0)       # where the made-up movie places its popup (12800, 11800 twips)
PIECE, FLAT_P, HEALTH_P = 20, 21, 40
TITLE_OUT, LAST = 20, FRAMES - 1        # the frame the game's title starts to leave at; the popup's last


def fade(depth, alpha, add=None):
    return pm.tag(26, pb._build_place({'move': 1, 'depth': depth, 'cx': ((256, 256, 256, alpha), add)}))


def popup_movie(texts=True, text_leaves=True):
    """The popup as the game's: scan lines (1) and a flash (28) that come in, a title (26) that
    flashes in and leaves early, a text (24) that stays and leaves in the outro."""
    frames = [[] for _ in range(FRAMES)]
    frames[0] = [place(1, ART, (9200, -360), cx=((256, 256, 256, 0), None)),
                 place(24, MESSAGE, (0, -100), name=b'mcMessage', cx=((256, 256, 256, 0), None)),
                 place(26, TITLE, (0, -100), name=b'mcTitle', cx=((256, 256, 256, 0), None))]
    frames[1] = [pm.tag(43, b'INTRO\0'), place(28, FLASH, (-4500, -562))]
    frames[2] = [fade(1, 128), fade(26, 128, (128, 117, 104, 0))]
    frames[3] = [fade(1, 256), fade(26, 256, (255, 234, 207, 0))]
    frames[4] = [fade(24, 256, (255, 234, 207, 0))]
    for i in range(4):                                  # the title leaves early (five and a half seconds in for the game)
        frames[TITLE_OUT + i].append(fade(26, 192 - 64 * i))
    frames[OUTRO].append(pm.tag(43, b'OUTRO\0'))
    if text_leaves:
        for i in range(4):
            frames[LAST - 3 + i] += [fade(1, 192 - 64 * i), fade(24, 192 - 64 * i)]
    body = b''.join(b''.join(tags) + SHOW for tags in frames)
    popup = pm.tag(39, struct.pack('<HH', POPUP, FRAMES) + body + END)
    head = b'GFX\x08' + b'\0\0\0\0' + b'\x08\0' + struct.pack('<HH', 0x1e00, 1)
    movie_body = (shape(FLAT_P)
                  + edit_text(TEXT_MESSAGE, (-2, 848.15, -2, 63.05))
                  + edit_text(TEXT_TITLE, (-2, 847.95, -2, 30.95), text=b'<p align="right">TITLE</p>')
                  + sprite(ART, place(1, FLAT_P)) + sprite(FLASH, place(1, FLAT_P))
                  + sprite(MESSAGE, place(1, TEXT_MESSAGE if texts else FLAT_P, (-6100, 302)))
                  + sprite(TITLE, place(1, TEXT_TITLE if texts else FLAT_P, (-6100, -338)))
                  + sprite(HEALTH_P, place(1, FLAT_P))
                  + popup
                  + place(100, HEALTH_P, (1657, 945), name=b'healthHUD')
                  + place(200, POPUP, (12800, 11800), name=b'popupHUD'))
    return pm.with_length(head + movie_body + SHOW + END)


class PopupTests(unittest.TestCase):
    def setUp(self):
        self.game = popup_movie()
        self.out = pa.patch_popup(self.game)
        self.frames = timeline(self.out, POPUP)

    def seen(self, depth):
        """The alpha of a depth's place, frame by frame."""
        out, now = [], None
        for frame in self.frames:
            for f in frame:
                if f['depth'] == depth and f.get('cx') and f['cx'][0]:
                    now = f['cx'][0][3]
            out.append(now)
        return out

    def test_a_dark_plate_between_two_pale_lines(self):
        self.assertTrue(pa.has_popup(self.out))
        self.assertFalse(pa.has_popup(self.game))
        first = {f['depth']: f for f in self.frames[0]}
        x0, y0, x1, y1 = pa.POPUP_BOX
        half = pa.POPUP_EDGE[0] / 2
        for depth, (top, low), colour in zip(pa.POPUP_DEPTHS, ((y0, y1), (y0 - half, y0 + half), (y1 - half, y1 + half)),
                                             (pa.PLATE_DARK[0], pa.LINE, pa.LINE)):
            part = first[depth]
            self.assertNotIn(part['char'], pb._char_ids(self.game))          # a new shape
            code, body, end = pa.shape_tag(self.out, part['char'])
            on_screen = [(x / 20 + POPUP_AT[0], y / 20 + POPUP_AT[1]) for x, y in pa.shape_polygon(self.out[body:end])]
            for got, want in zip(on_screen, [(x0, top), (x1, top), (x1, low), (x0, low)]):
                self.assertAlmostEqual(got[0], want[0], delta=0.06)
                self.assertAlmostEqual(got[1], want[1], delta=0.06)
            self.assertEqual(part['matrix'], (65536, 65536, 0, 0, 0, 0))
            self.assertEqual(part['cx'][0][3], 0)                              # nothing until the popup comes
            self.assertEqual(tuple(round(v * 255 / 256) for v in part['cx'][0][:3]), colour)
        self.assertLess(max(pa.POPUP_DEPTHS), min(f['depth'] for f in self.frames[0] if f.get('name') in pa.POPUP_TEXTS))
        # in the corner beside the map, clear of the screen's bottom, only as tall as two texts
        self.assertLess(y1, 716)
        self.assertLess(y1 - y0, 90)
        self.assertGreater(x0, pa.MINIMAP_CENTRE[0] + 115)

    def test_the_plate_comes_with_the_title_and_goes_with_the_text(self):
        plate, text, title = self.seen(pa.POPUP_DEPTHS[0]), self.seen(24), self.seen(26)
        intro = 1
        self.assertEqual(plate[intro], 0)
        self.assertEqual(plate[intro + pa.POPUP_FADE], pa.POPUP_DARK)
        self.assertEqual(plate[OUTRO], pa.POPUP_DARK)
        self.assertEqual(sorted(plate[intro:intro + pa.POPUP_FADE + 1]), plate[intro:intro + pa.POPUP_FADE + 1])
        for frame in range(LAST - 3, LAST + 1):                               # as much of the plate as of the text
            self.assertEqual(plate[frame], round(pa.POPUP_DARK * text[frame] / 256), frame)
            self.assertEqual(self.seen(pa.POPUP_DEPTHS[1])[frame], round(pa.POPUP_EDGE[1] * text[frame] / 256))
        self.assertEqual(plate[LAST], 0)
        self.assertEqual(len(self.frames), FRAMES)

    def test_the_title_stays_as_long_as_the_text(self):
        title, text = self.seen(26), self.seen(24)
        self.assertEqual(title[3], 256)                                        # in as the game's
        self.assertEqual(title[TITLE_OUT:LAST - 3], [256] * (LAST - 3 - TITLE_OUT))   # the game's early way out: not taken
        self.assertEqual(title[LAST - 3:], text[LAST - 3:])                   # out with the text
        self.assertEqual(title[LAST], 0)

    def test_the_games_lines_and_flash_are_never_seen(self):
        for frame in self.frames:
            for f in frame:
                if f['depth'] in (1, 28) and f.get('cx'):
                    self.assertEqual(f['cx'][0][3], 0)
        seen = [f for frame in self.frames for f in frame if f['depth'] in (1, 28)]
        self.assertGreaterEqual(len(seen), 4)                             # placed and moved as before
        self.assertTrue(all(f.get('cx') for f in seen))

    def test_the_title_and_the_text_are_set_from_the_left_in_the_plate(self):
        for name, sprite_id, text, line in ((b'mcTitle', TITLE, TEXT_TITLE, 0.0), (b'mcMessage', MESSAGE, TEXT_MESSAGE, pa.POPUP_LINE)):
            left, right, top, bottom, align = pb.text_field(self.out, text)
            self.assertEqual(align, 0)
            self.assertAlmostEqual(right - left, pa.POPUP_WIDE, delta=0.06)
            holder = next(f for f in self.frames[0] if f.get('name') == name)
            inner = next(f for f in pb._places(self.out, sprite_id) if f.get('char') == text)
            x = POPUP_AT[0] + holder['matrix'][4] / 20 + inner['matrix'][4] / 20 + left
            y = POPUP_AT[1] + holder['matrix'][5] / 20 + inner['matrix'][5] / 20 + top
            self.assertAlmostEqual(x, pa.POPUP_BOX[0] + pa.POPUP_PAD[0], delta=0.06)
            self.assertAlmostEqual(y, pa.POPUP_BOX[1] + pa.POPUP_PAD[1] + line, delta=0.06)
            self.assertLess(y + (50 if line else 28), pa.POPUP_BOX[3])         # a title's line, a text's two lines: in the plate
            for code, _, body, end in pm.tags(self.out, pm.movie_start(self.out), len(self.out)):
                if code == 37 and struct.unpack_from('<H', self.out, body)[0] == text:
                    at = pb._colour_at(self.out, body)
                    self.assertEqual(tuple(self.out[at:at + 3]), pa.POPUP_TEXTS[name])
        self.assertLess(pa.POPUP_BOX[0] + pa.POPUP_PAD[0] + pa.POPUP_WIDE, pa.POPUP_BOX[2])   # the text ends in the plate

    def test_a_popup_laid_out_otherwise_is_left_alone(self):
        for other in (popup_movie(texts=False), popup_movie(text_leaves=False), movie()):   # (the last: the 2008 tests' popup, whose text never leaves)
            self.assertEqual(pa.patch_popup(other), other)
        self.assertEqual(pa.patch_popup(self.out), self.out)              # and one already made


class ColourTests(unittest.TestCase):
    def test_red_is_bone_the_darker_the_dimmer(self):
        self.assertEqual(pa.alpha_colour((255, 0, 0)), pa.LINE)
        self.assertEqual(pa.alpha_colour((255, 51, 0)), pa.LINE)
        dim = pa.alpha_colour((150, 0, 0))
        self.assertLess(max(dim), 120)
        self.assertGreater(min(dim), 60)
        self.assertEqual([round(c / dim[0], 1) for c in dim], [round(c / pa.LINE[0], 1) for c in pa.LINE])

    def test_cream_is_white_and_orange_gold(self):
        self.assertEqual(pa.alpha_colour((255, 234, 207)), pa.WHEEL_WHITE)
        self.assertEqual(pa.alpha_colour((255, 204, 153)), pa.WHEEL_WHITE)
        self.assertEqual(pa.alpha_colour((255, 102, 0)), pa.REST_GOLD)
        self.assertEqual(pa.alpha_colour((255, 200, 0)), pa.REST_GOLD)
        between = pa.alpha_colour((255, 140, 100))                         # a text on its way from cream to red
        for low, value, high in zip(pa.LINE, between, pa.WHEEL_WHITE):
            self.assertTrue(low <= value <= high)

    def test_what_is_not_warm_stays(self):
        for colour in ((0, 255, 0), (60, 120, 255), (128, 128, 128), (255, 255, 255), (0, 0, 0), (10, 4, 0), (40, 200, 160)):
            self.assertEqual(pa.alpha_colour(colour), colour)
        self.assertEqual(pa.alpha_colour((255, 0, 0, 77)), pa.LINE)        # an alpha with it: the colour alone


FLAT, TEXT_TIMER, TEXT_HINT, TEXT_HEALTH = 21, 25, 26, 27
SHARED, TIMER, HINT, HEALTH, MINIMAP, POPUP_PART, GLOW = 30, 31, 32, 40, 41, 42, 33
RED, CREAM, GREEN = ((0, 0, 0, 256), (255, 0, 0, 0)), ((0, 0, 0, 200), (255, 234, 207, 0)), ((0, 0, 0, 256), (0, 255, 0, 0))


def rest_movie(kept=True):
    head = b'GFX\x08' + b'\0\0\0\0' + b'\x08\0' + struct.pack('<HH', 0x1e00, 1)
    body = (shape(FLAT)
            + edit_text(TEXT_TIMER, (-2, 200, -2, 30)) + edit_text(TEXT_HINT, (-2, 200, -2, 30)) + edit_text(TEXT_HEALTH, (-2, 200, -2, 30))
            + sprite(SHARED, place(1, FLAT, cx=RED))                                 # a part the health bar shows too
            + sprite(GLOW, place(1, FLAT, cx=RED), place(2, FLAT, cx=GREEN), place(3, FLAT))
            + sprite(TIMER, place(1, GLOW, cx=CREAM), place(2, TEXT_TIMER), place(3, SHARED))
            + sprite(HINT, place(1, TEXT_HINT, cx=((256, 256, 256, 256), None)))
            + sprite(HEALTH, place(1, FLAT, cx=RED), place(2, SHARED), place(3, TEXT_HEALTH))
            + sprite(MINIMAP, place(1, FLAT, cx=RED))
            + place(100, HEALTH if kept else HINT, (1657, 945), name=b'healthHUD' if kept else b'otherHUD')
            + place(110, MINIMAP if kept else HINT, (0, 0), name=b'minimapHUD' if kept else b'anotherHUD')
            + place(120, TIMER, (0, 0), name=b'timerHUD')
            + place(130, HINT, (0, 0), name=b'hintHUD'))
    return pm.with_length(head + body + SHOW + END)


def text_colour(data, char):
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 37 and struct.unpack_from('<H', data, body)[0] == char:
            at = pb._colour_at(data, body)
            return tuple(data[at:at + 3])
    return None


class RestTests(unittest.TestCase):
    def setUp(self):
        self.game = rest_movie()
        self.out = pa.patch_rest(self.game)

    def colours(self, sprite_id):
        return {f['depth']: f.get('cx') for f in pb._places(self.out, sprite_id)}

    def test_the_rests_colours_are_the_alphas(self):
        glow = self.colours(GLOW)
        self.assertEqual(glow[1], ((0, 0, 0, 256), pa.LINE + (0,)))                # red: bone
        self.assertEqual(glow[2], GREEN)                                           # green stays
        self.assertIsNone(glow[3])
        self.assertEqual(self.colours(TIMER)[1], ((0, 0, 0, 200), pa.WHEEL_WHITE + (0,)))   # cream: white, as see-through
        self.assertEqual(text_colour(self.out, TEXT_TIMER), pa.WHEEL_WHITE)        # the texts' own colour (the game's cream)
        self.assertEqual(text_colour(self.out, TEXT_HINT), pa.WHEEL_WHITE)

    def test_what_the_mod_made_already_is_left_alone(self):
        self.assertEqual(self.colours(HEALTH)[1], RED)
        self.assertEqual(self.colours(MINIMAP)[1], RED)
        self.assertEqual(self.colours(SHARED)[1], RED)                             # shared with the health bar
        self.assertEqual(text_colour(self.out, TEXT_HEALTH), (255, 234, 207))
        self.assertEqual(len(self.out), len(self.game))                            # colours alone: nothing added

    def test_a_movie_that_is_not_the_hud_is_left_alone(self):
        other = rest_movie(kept=False)
        self.assertEqual(pa.patch_rest(other), other)
        self.assertEqual(pa.patch_rest(self.out), self.out)                        # made already: nothing left to do


class PictureTests(unittest.TestCase):
    def test_a_meters_icon_is_pale_on_a_dark_plate(self):
        from PIL import Image, ImageDraw
        game = Image.new('RGBA', (64, 64), (0, 0, 0, 0))
        draw = ImageDraw.Draw(game)
        draw.ellipse((6, 6, 58, 58), fill=(230, 20, 10, 255))                       # the game's red glow ...
        draw.ellipse((22, 22, 42, 42), fill=(255, 234, 207, 255))                   # ... about a cream figure
        made = pa._meter_icon(game)(game.copy())
        self.assertEqual(made.getpixel((10, 32))[:3], pa.MARK_DARK)
        self.assertEqual(made.getpixel((10, 32))[3], 255)
        figure = made.getpixel((32, 32))
        self.assertGreater(min(figure[:3]), 225)
        self.assertEqual(made.getpixel((1, 1))[3], 0)                               # clear stays clear
        self.assertEqual(len([n for n in pa.ALPHA_FILTERS if pa.ALPHA_FILTERS[n] is pa._meter_icon]), 15)

    def test_a_popups_panel_is_dark(self):
        from PIL import Image
        game = Image.new('RGBA', (64, 64), (160, 0, 0, 255))
        for x in range(64):
            game.putpixel((x, 20), (255, 200, 200, 255))                            # a pale scan line across the red
            game.putpixel((x, 40), (0, 0, 0, 255))
        made = pa._dark_panel(game)(game.copy())
        self.assertLess(max(made.getpixel((5, 5))[:3]), 110)
        self.assertGreater(min(made.getpixel((5, 20))[:3]), min(made.getpixel((5, 5))[:3]))   # the line still lighter
        self.assertEqual(made.getpixel((5, 40))[:3], pa.MARK_DARK)
        r, g, b = made.getpixel((5, 5))[:3]
        self.assertLess(r - b, 30)                                                  # no red left
        self.assertEqual(made.getpixel((5, 5))[3], 255)
        self.assertEqual(set(pa.POPUP_PANELS), {'protonewpopup__I38.dds', 'protopopup__I24.dds', 'protopopup__I29.dds'})
        self.assertTrue(all(pa.PERMANENT_FILTERS[n] is pa._dark_panel for n in pa.POPUP_PANELS))


class Bc1Tests(unittest.TestCase):
    """The panels are kept without alpha (GNF format 35): eight bytes a block."""

    def decode(self, blocks, width, height):
        import io
        from PIL import Image
        dds = struct.pack('<4sIIIIIII44xIII20xI16x', b'DDS ', 124, 0x1007, height, width, 0, 0, 1, 32, 4,
                          struct.unpack('<I', b'DXT1')[0], 0x1000) + blocks
        with Image.open(io.BytesIO(dds)) as image:
            return image.convert('RGBA')

    def test_a_picture_comes_back_as_drawn_and_opaque(self):
        from PIL import Image
        image = Image.new('RGBA', (32, 32), (20, 19, 18, 255))
        for y in range(32):
            for x in range(16):
                image.putpixel((x, y), (60 + 4 * y, 58 + 4 * y, 50 + 4 * y, 255))
        image.putpixel((20, 5), (0, 0, 0, 0))                                        # a clear pixel has no place here
        blocks = pb._bc1_small(image)
        self.assertEqual(len(blocks), 8 * 8 * 8)
        back = self.decode(blocks, 32, 32)
        self.assertEqual(back.getchannel('A').getextrema(), (255, 255))             # four colours a block: none clear
        for x, y in ((3, 3), (10, 20), (24, 12), (30, 30), (15, 16), (16, 16)):
            want, got = image.getpixel((x, y)), back.getpixel((x, y))
            self.assertLess(max(abs(a - b) for a, b in zip(want[:3], got[:3])), 10)

    def test_each_blocks_first_colour_is_the_greater(self):
        from PIL import Image
        image = Image.new('RGBA', (8, 4), (10, 10, 10, 255))
        for y in range(4):
            image.putpixel((0, y), (250, 250, 250, 255))
            image.putpixel((7, y), (250, 250, 250, 255))
        blocks = pb._bc1_small(image)
        for at in range(0, len(blocks), 8):
            c0, c1 = struct.unpack_from('<HH', blocks, at)
            self.assertGreater(c0, c1)
        flat = pb._bc1_small(Image.new('RGBA', (4, 4), (90, 90, 90, 255)))
        self.assertEqual(struct.unpack_from('<HH', flat, 0)[0], struct.unpack_from('<HH', flat, 0)[1])
        self.assertEqual(flat[4:], b'\0\0\0\0')                                      # one colour: every pixel the first


if __name__ == '__main__':
    unittest.main()
