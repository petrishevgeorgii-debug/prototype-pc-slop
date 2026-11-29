#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The 2008 mod's font (scripts/proto_font.py): the game's text fonts with the port's outlines for
their letters, their button symbols kept. The font movie here is made up, shaped as the game's."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import proto_menu as pm  # noqa: E402
import proto_xbox as px  # noqa: E402
import proto_font as pf  # noqa: E402

SHOW = struct.pack('<H', 1 << 6)
END = b'\0\0'


def box(x0, y0, x1, y1):
    """A glyph: a rectangle (the font's units, y down)."""
    return px.encode_shape(1, 0, [['style', 3, 1, None, None, (x0, y0)], ['l', x1, y0], ['l', x1, y1],
                                  ['l', x0, y1], ['l', x0, y0]])


def font(char, name, codes, cap=14000, advance=9000, kerning=()):
    """A Flash font with layout: every glyph a narrow box as tall as the capitals."""
    n = len(codes)
    rest = struct.pack('<hhh', 20000, 5000, 4000) + struct.pack(f'<{n}h', *[advance] * n) + \
        px._encode_rect((0, 0, 0, 0)) * n + struct.pack('<H', len(kerning)) + \
        b''.join(struct.pack('<HHh', *k) for k in kerning)
    f = {'id': char, 'flags': 0x84, 'lang': 1, 'name': name.encode() + b'\0', 'n': n,
         'shapes': [box(1000, -cap, 8000, 0) if c != 0x20 else px.encode_shape(1, 0, []) for c in codes],
         'codes': list(codes), 'rest': rest}
    return pm.tag(px.DEFINE_FONT3, px.write_font(f))


CODES = [0x20, 0x41, 0x48, 0x6f, 0xa3, 0xab, 0xbb, 0x416, 0x436, 0x25ca]     # space A H o £ « » Ж ж ◊


def movie(*tags):
    head = b'GFX\x08' + b'\0\0\0\0' + b'\x08\0' + struct.pack('<HH', 0x1e00, 1)
    return pm.with_length(head + b''.join(tags) + SHOW + END)


def fonts(data):
    return {f['name'].rstrip(b'\0').decode(): f for _, _, _, f in px.fonts_in(data)}


def reach(f, code):
    recs = px.parse_shape(f['shapes'][f['codes'].index(code)])[2]
    return px.bbox(recs) if recs else None


class OutlinesTests(unittest.TestCase):
    def test_the_ports_outlines(self):
        new = pf.load()
        self.assertIn('Montserrat', new['name'])
        self.assertAlmostEqual(new['cap'] / new['upm'], 0.70, delta=0.01)
        for char in 'AHoЖжЁё0?№«»—':
            self.assertIn(ord(char), new['glyphs'], char)
        advance, contours = new['glyphs'][ord('O')]
        self.assertEqual(len(contours), 2)                           # the edge and the hole
        self.assertLess(pf._area(contours[0]) * pf._area(contours[1]), 0)    # turning opposite ways
        self.assertEqual(new['glyphs'][0x20][1], [])
        self.assertTrue((pf.OUTLINES.parent / 'OFL-Montserrat.txt').is_file())


class AlphaOutlinesTests(unittest.TestCase):
    def test_the_alphas_outlines(self):
        new = pf.load(pf.ALPHA_OUTLINES)
        self.assertIn('Roboto Condensed Bold', new['name'])
        for code in (*range(0x41, 0x5b), *range(0x61, 0x7b), *range(0x30, 0x3a), *range(0x410, 0x450), 0x401, 0x451):
            self.assertIn(code, new['glyphs'], hex(code))
        self.assertTrue((pf.ALPHA_OUTLINES.parent / 'OFL-Roboto.txt').is_file())
        self.assertEqual(set(pf.STYLES), {'beta', 'alpha'})
        # narrow: its capitals are much narrower for their height than the 2008 font's
        wide = pf.load()
        ratio = lambda f: sum(f['glyphs'][c][0] for c in range(0x41, 0x5b)) / f['cap']
        self.assertLess(ratio(new), 0.75 * ratio(wide))


class RestyleTests(unittest.TestCase):
    def setUp(self):
        self.new = pf.load()
        self.data = movie(font(1, 'PrototypeBodyPS4', CODES, kerning=((0x41, 0x48, -300), (0xa3, 0x25ca, 50))),
                          font(2, 'PrototypeSubtitle', CODES), font(3, 'PrototypeDigital', CODES))
        self.out = pf.patch_fonts(self.data, self.new)
        self.before, self.after = fonts(self.data), fonts(self.out)

    def test_letters_change_and_buttons_stay(self):
        old, new = self.before['PrototypeBodyPS4'], self.after['PrototypeBodyPS4']
        for code in (0x41, 0x48, 0x6f, 0x416, 0x436):
            self.assertNotEqual(new['shapes'][CODES.index(code)], old['shapes'][CODES.index(code)], hex(code))
        for code in (0x20, 0xa3, 0xab, 0xbb, 0x25ca):       # the space and the buttons (» is one here)
            self.assertEqual(new['shapes'][CODES.index(code)], old['shapes'][CODES.index(code)], hex(code))
        self.assertEqual((new['name'], new['codes'], new['id']), (old['name'], old['codes'], old['id']))
        # the subtitles' font draws no buttons: its guillemets change too
        sub_old, sub_new = self.before['PrototypeSubtitle'], self.after['PrototypeSubtitle']
        self.assertNotEqual(sub_new['shapes'][CODES.index(0xbb)], sub_old['shapes'][CODES.index(0xbb)])
        self.assertEqual(sub_new['shapes'][CODES.index(0xa3)], sub_old['shapes'][CODES.index(0xa3)])
        # another font of the game's stays whole
        self.assertEqual(self.after['PrototypeDigital'], self.before['PrototypeDigital'])
        self.assertEqual(struct.unpack_from('<I', self.out, 4)[0], len(self.out))

    def test_the_new_letters_stand_on_the_line_a_little_smaller_and_narrower(self):
        new = self.after['PrototypeBodyPS4']
        x0, y0, x1, y1 = reach(new, 0x48)
        self.assertAlmostEqual(y1, 0, delta=40)                       # on the base line
        self.assertLessEqual(-y0, 14000)                              # no taller than the old capitals
        self.assertGreaterEqual(-y0, 14000 * pf.SMALLEST - 40)
        size, squeeze = pf.fit(self.before['PrototypeBodyPS4'], self.new)
        self.assertLessEqual(squeeze, 1.0)
        self.assertGreaterEqual(squeeze, pf.NARROWEST)
        # the line heights are the font's own
        self.assertEqual(struct.unpack_from('<hhh', new['rest'], 0), (20000, 5000, 4000))
        # the texts come out about as long as they were (the made-up font's letters are narrow)
        advances = pf._layout(new)[3]
        self.assertGreater(advances[CODES.index(0x48)], 0)
        self.assertEqual(advances[CODES.index(0xa3)], 9000)           # a button's own advance

    def test_the_old_letters_kerning_goes(self):
        kerning = pf._layout(self.after['PrototypeBodyPS4'])[5]
        self.assertEqual(kerning, [(0xa3, 0x25ca, 50)])               # the pair of two symbols stays

    def test_a_movie_without_the_games_fonts_stays(self):
        data = movie(font(1, 'Arial', CODES))
        self.assertIs(pf.patch_fonts(data, self.new), data)

    def test_real_proportions_keep_the_texts_length(self):
        # a font whose letters are as wide as the new ones at the capitals' height: full size
        k = 14000 / self.new['cap']
        wide = round(sum(self.new['glyphs'][c][0] for c in (0x41, 0x48, 0x6f, 0x416, 0x436)) / 5 * k)
        data = movie(font(1, 'PrototypeTitlePS4', CODES, advance=wide))
        size, squeeze = pf.fit(fonts(data)['PrototypeTitlePS4'], self.new)
        self.assertAlmostEqual(size, k, delta=k * 0.001)
        self.assertEqual(squeeze, 1.0)
        # ... and one with letters two thirds as wide: smaller and narrower, to the limits
        data = movie(font(1, 'PrototypeTitlePS4', CODES, advance=round(wide * 0.66)))
        size, squeeze = pf.fit(fonts(data)['PrototypeTitlePS4'], self.new)
        self.assertAlmostEqual(size, k * pf.SMALLEST, delta=k * 0.001)
        self.assertEqual(squeeze, pf.NARROWEST)


class GenerateTests(unittest.TestCase):
    def game(self, root):
        hud = Path(root) / pf.HUD
        hud.mkdir(parents=True)
        (hud / 'fonts_latin.gfx').write_bytes(movie(font(1, 'PrototypeBodyPS4', CODES)))
        (hud / 'gfxfontlib.gfx').write_bytes(movie(font(1, 'PrototypeTitlePS4', CODES)))
        return Path(root)

    def test_the_font_movies_are_written_once_and_the_game_is_only_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            game = self.game(Path(tmp) / 'game')
            before = {p.name: p.read_bytes() for p in (game / pf.HUD).iterdir()}
            out = Path(tmp) / 'font'
            notes = []
            self.assertEqual(pf.generate(game, out, log=notes.append), str(out))
            target = out / 'p1' / 'art' / 'hud'
            self.assertEqual(sorted(p.name for p in target.iterdir()), ['fonts_latin.gfx', 'gfxfontlib.gfx'])
            made = fonts((target / 'fonts_latin.gfx').read_bytes())['PrototypeBodyPS4']
            self.assertNotEqual(made['shapes'][CODES.index(0x48)], fonts(before['fonts_latin.gfx'])['PrototypeBodyPS4']['shapes'][CODES.index(0x48)])
            self.assertEqual({p.name: p.read_bytes() for p in (game / pf.HUD).iterdir()}, before)
            self.assertIn('2008 font', notes[-1])
            stamp = (target / 'fonts_latin.gfx').stat().st_mtime_ns
            self.assertEqual(pf.generate(game, out, log=notes.append), str(out))       # cached
            self.assertEqual((target / 'fonts_latin.gfx').stat().st_mtime_ns, stamp)

    def test_the_prompts_copy_of_a_font_movie_is_the_one_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            game = self.game(Path(tmp) / 'game')
            prompts = Path(tmp) / 'prompts' / 'p1' / 'art' / 'hud'
            prompts.mkdir(parents=True)
            marked = list(CODES)
            # (the prompts' copy: the pound's glyph is another button's, here a wider box)
            f = fonts((game / pf.HUD / 'fonts_latin.gfx').read_bytes())['PrototypeBodyPS4']
            f['shapes'][CODES.index(0xa3)] = box(0, -9000, 9000, 0)
            head = b'GFX\x08' + b'\0\0\0\0' + b'\x08\0' + struct.pack('<HH', 0x1e00, 1)
            (prompts / 'fonts_latin.gfx').write_bytes(pm.with_length(head + pm.tag(px.DEFINE_FONT3, px.write_font(f)) + SHOW + END))
            out = Path(tmp) / 'font'
            pf.generate(game, out, base_roots=[Path(tmp) / 'prompts'], log=lambda m: None)
            made = fonts((out / 'p1' / 'art' / 'hud' / 'fonts_latin.gfx').read_bytes())['PrototypeBodyPS4']
            self.assertEqual(made['shapes'][marked.index(0xa3)], box(0, -9000, 9000, 0))
            self.assertNotEqual(made['shapes'][marked.index(0x48)], f['shapes'][marked.index(0x48)])

    def test_the_alphas_font_is_another_and_takes_the_same_place(self):
        with tempfile.TemporaryDirectory() as tmp:
            game = self.game(Path(tmp) / 'game')
            out = Path(tmp) / 'font'
            notes = []
            pf.generate(game, out, log=notes.append)
            target = out / 'p1' / 'art' / 'hud' / 'fonts_latin.gfx'
            wide = fonts(target.read_bytes())['PrototypeBodyPS4']
            self.assertEqual(pf.generate(game, out, log=notes.append, style='alpha'), str(out))    # made again: other outlines
            narrow = fonts(target.read_bytes())['PrototypeBodyPS4']
            at = CODES.index(0x48)
            self.assertNotEqual(narrow['shapes'][at], wide['shapes'][at])
            self.assertLess(pf._layout(narrow)[3][at], pf._layout(wide)[3][at])                    # a narrow H for a wide one
            self.assertIn('Alpha: ', notes[-1])
            self.assertIn('Roboto Condensed Bold', notes[-1])

    def test_no_loose_font_movies_nothing_is_made(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'font'
            self.assertIsNone(pf.generate(Path(tmp) / 'nowhere', out, log=lambda m: None))
            self.assertFalse((out / 'font.json').exists())


class RunTests(unittest.TestCase):
    """run.py: the font's overrides come before the prompts', whose font movies they changed."""

    def test_the_fonts_folder_is_first_among_the_overrides(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        import run
        with tempfile.TemporaryDirectory() as tmp:
            game = GenerateTests().game(Path(tmp) / 'game')
            out = Path(tmp) / 'out'
            menu, prompts = str(Path(tmp) / 'out' / 'menu'), str(Path(tmp) / 'out' / 'prompts')
            env = {'THEORDER_BETA_FONT': '1', 'THEORDER_FILE_OVERRIDES': f'{menu};{prompts}'}
            derived = []
            run.prototype_font(env, game, out, derived)
            self.assertEqual(env['THEORDER_FILE_OVERRIDES'].split(';'), [str((out / 'font').resolve()), menu, prompts])
            self.assertEqual(derived, ['THEORDER_FILE_OVERRIDES'])
            # the alpha's font comes before the 2008 one
            notes = []
            import builtins
            env = {'THEORDER_BETA_FONT': '1', 'THEORDER_ALPHA_FONT': '1', 'THEORDER_FILE_OVERRIDES': menu}
            real = builtins.print
            builtins.print = lambda *a, **k: notes.append(' '.join(str(x) for x in a))
            try:
                run.prototype_font(env, game, out, [])
            finally:
                builtins.print = real
            self.assertTrue(any(n.startswith('Alpha: ') and 'Roboto' in n for n in notes), notes)
            for env in ({'THEORDER_BETA_FONT': '0', 'THEORDER_FILE_OVERRIDES': menu}, {'THEORDER_FILE_OVERRIDES': menu}):
                before = dict(env)
                run.prototype_font(env, game, Path(tmp) / 'other', [])
                self.assertEqual(env, before)


if __name__ == '__main__':
    unittest.main()
