#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The 2008 mod's menu pictures (scripts/proto_beta.py): the strand of barbed wire that takes the
place of the front end's columns of terminal art, and the title over the pause list. The
pictures here are made up."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'launcher'))
try:
    from PIL import Image
    import proto_beta as pb  # noqa: E402
except ImportError:  # no Pillow here: the pictures are not drawn
    Image = None


def inked(image):
    return image.getchannel('A').point(lambda a: 255 if a > 60 else 0).getbbox()


@unittest.skipIf(Image is None, 'Pillow is not installed')
class MenuPictureTests(unittest.TestCase):
    def test_the_wire_runs_beside_the_column_s_line(self):
        # a line down x = 72..74 with a kink to 82, numbers left of it
        art = Image.new('RGBA', (256, 512), (0, 0, 0, 0))
        art.paste((200, 0, 0, 255), (72, 0, 75, 300))
        art.paste((200, 0, 0, 255), (82, 300, 84, 512))
        art.paste((200, 0, 0, 255), (40, 100, 60, 110))
        wire = pb._wire_column(art)(art.copy())
        self.assertEqual(wire.size, art.size)
        left, top, right, bottom = inked(wire)
        self.assertLessEqual(right, 72)          # clear of the line, so of the menu's text
        self.assertGreaterEqual(left, 30)
        self.assertLess(top, 40)
        self.assertGreater(bottom, 470)          # down the whole picture
        self.assertEqual(wire.getpixel((200, 256))[3], 0)

    def test_the_column_carries_the_logo_right_of_the_wire(self):
        art = Image.new('RGBA', (256, 512), (0, 0, 0, 0))
        art.paste((200, 0, 0, 255), (72, 0, 75, 512))
        logo = Image.new('RGBA', (512, 128), (0, 0, 0, 0))
        logo.paste((230, 120, 90, 255), (8, 20, 500, 110))
        plain = pb._wire_column(art)(art.copy())
        titled = pb._wire_column(art, logo)(art.copy())
        wire_right = inked(plain)[2]
        self.assertEqual(titled.crop((0, 0, wire_right, 512)).tobytes(), plain.crop((0, 0, wire_right, 512)).tobytes())
        left, top, right, bottom = inked(titled.crop((wire_right, 0, 256, 512)))
        self.assertGreaterEqual(left, 4)                 # clear of the wire
        self.assertAlmostEqual(right - left, pb.LOGO_WIDTH, delta=3)   # its edges are soft
        self.assertLess(bottom, 70)                      # at the top: over the screen's title

    def test_the_title_is_the_logo_in_white_where_the_plate_was(self):
        logo = Image.new('RGBA', (512, 128), (0, 0, 0, 0))
        logo.paste((230, 120, 90, 255), (8, 20, 500, 110))
        title = pb._title(logo)((256, 64), (49, 11, 207, 52))
        left, top, right, bottom = inked(title)
        self.assertEqual(right - left, pb.TITLE_WIDTH)
        self.assertAlmostEqual((left + right) / 2, 128, delta=1.5)
        self.assertAlmostEqual((top + bottom) / 2, 31.5, delta=1.5)
        r, g, b, a = title.getpixel((128, 32))
        self.assertEqual((r, g, b), (r, r, r))
        self.assertEqual(a, 255)

    def test_the_row_s_bar_lies_in_the_glow_s_reach(self):
        bar = pb._row_bar((256, 32), (30, 0, 225, 32))
        left, top, right, bottom = inked(bar)
        self.assertGreaterEqual(left, 30)
        self.assertLessEqual(right, 225)
        r, g, b, a = bar.getpixel((128, 28))
        self.assertEqual(r, b)                   # red drawn as the mark's magenta (or the wire's black)

    def test_the_emblem_is_one_ink_with_its_ring_clear(self):
        mark = pb._emblem_mark((256, 256), (0, 0, 256, 256))
        self.assertEqual(mark.getpixel((128, 128)), (0, 0, 0, 255))      # the disc in the middle
        self.assertEqual(mark.getpixel((128, 128 - 62))[3], 0)           # the ring around it
        self.assertEqual(mark.getpixel((4, 4))[3], 0)

    def test_a_corner_bracket_is_heavier_and_in_the_mark(self):
        thin = Image.new('RGBA', (16, 16), (0, 0, 0, 0))
        thin.paste((110, 0, 0, 255), (0, 14, 16, 16))    # along the bottom
        thin.paste((110, 0, 0, 255), (0, 0, 2, 16))      # and up the left side
        corner = pb._red_corner(thin)(thin.copy())
        self.assertEqual(corner.getpixel((8, 13)), (255, 0, 255, 255))   # a pixel heavier
        self.assertEqual(corner.getpixel((2, 4)), (255, 0, 255, 255))
        self.assertEqual(corner.getpixel((9, 6))[3], 0)

    def test_a_map_icon_is_the_minimaps_mark_in_the_menus_red(self):
        def drawn(name):
            return pb.MAP_PICTURES[f'protomap__{name}.dds']((128, 128), (0, 0, 128, 128))
        skull = drawn('I33')
        self.assertEqual(skull.size, (128, 128))
        for at in ((2, 2), (125, 2), (2, 125), (125, 125), (6, 64)):
            self.assertEqual(skull.getpixel(at)[3], 0, at)             # no plate behind the sign (b22-b75)
        self.assertEqual(skull.getpixel((64, 28)), (255, 0, 255, 255))  # the skull's crown, in the mark
        solid = [px[:3] for px in (skull.getpixel((x, y)) for y in range(0, 128, 2) for x in range(0, 128, 2)) if px[3] > 250]
        self.assertGreater(sum(c == (255, 0, 255) for c in solid), sum(max(c) < 60 for c in solid))   # ink: a line
        self.assertTrue([c for c in solid if max(c) < 60])
        self.assertFalse([c for c in solid if min(c) > 180])            # no light edge
        for name, (_, objective) in pb.MAP_ICONS.items():
            icon = drawn(name)
            marks = [(x, y) for y in range(0, 128, 2) for x in range(0, 128, 2)
                     if icon.getpixel((x, y))[3] > 250 and icon.getpixel((x, y))[:3] == (255, 0, 255)]
            white = [(x, y) for y in range(0, 128, 2) for x in range(0, 128, 2)
                     if icon.getpixel((x, y))[3] > 250 and min(icon.getpixel((x, y))[:3]) > 200]
            self.assertEqual((bool(marks), bool(white)), (not objective, objective), name)   # an objective is white
            box = icon.getchannel('A').point(lambda v: 255 if v > 128 else 0).getbbox()
            self.assertAlmostEqual((box[0] + box[2]) / 2, 64, delta=3, msg=name)
            self.assertAlmostEqual((box[1] + box[3]) / 2, 64, delta=3, msg=name)
            self.assertGreater(max(box[2] - box[0], box[3] - box[1]), 94, name)     # the sign fills the icon
        self.assertEqual(set(pb.MAP_ICONS), {n.split('__')[1][:-4] for n in pb.MAP_PICTURES})
        self.assertEqual({n for n, (_, objective) in pb.MAP_ICONS.items() if objective}, {'I10', 'I13', 'I4C', 'IA', 'ID'})

    def test_a_minimap_icon_is_its_sign_alone_in_red_with_ink_about_it(self):
        def drawn(name):
            return pb.MINIMAP_PICTURES[f'hud_minimap_{name}_diffuse.dds']((32, 32), (0, 0, 32, 32))

        def kinds(icon):
            px = [icon.getpixel((x, y)) for y in range(32) for x in range(32)]
            solid = [p[:3] for p in px if p[3] > 250]
            return ({p[:3] for p in px if p[3] == 0},
                    sum(c[0] > 150 and c[1] < 70 for c in solid),      # red
                    sum(min(c) > 180 for c in solid),                  # white
                    sum(max(c) < 60 for c in solid))                   # ink
        arrow = drawn('event_goto')
        clear, red, white, ink = kinds(arrow)
        self.assertLess(max(max(c) for c in clear), 40)                # ink under the clear: no pale fringe
        self.assertGreater(red, 100)
        self.assertEqual(white, 0)
        self.assertGreater(ink, 20)                                    # the line about the sign
        self.assertLess(ink, red)                                      # ... a line, not a plate (b40-b71)
        for at in ((1, 1), (30, 1), (1, 30), (30, 30), (3, 16), (28, 5)):
            self.assertLess(arrow.getpixel(at)[3], 16, at)             # nothing behind the sign
        r, g, b, a = arrow.getpixel((16, 12))                          # the arrow's shaft
        self.assertTrue(r > 170 and g < 50 and a == 255, (r, g, b, a))
        box = arrow.getchannel('A').point(lambda v: 255 if v > 128 else 0).getbbox()
        self.assertGreater(box[3] - box[1], 24)                        # the sign fills the icon
        self.assertEqual(arrow.tobytes(), drawn('event_goto').tobytes())   # the hand's cut: the same each time
        # an objective is white, to stand out among the events
        clear, red, white, ink = kinds(drawn('objective_mission'))
        self.assertEqual(red, 0)
        self.assertLess(max(max(c) for c in clear), 40)
        self.assertGreater(white, 100)
        # every icon: two colours and the ink's alpha, the sign in the middle
        for name in pb.MINIMAP_ICONS:
            icon = drawn(name)
            clear, red, white, ink = kinds(icon)
            self.assertEqual(min(red, white), 0, name)
            box = icon.getchannel('A').point(lambda v: 255 if v > 128 else 0).getbbox()
            self.assertAlmostEqual((box[0] + box[2]) / 2, 16, delta=1.5, msg=name)
            self.assertAlmostEqual((box[1] + box[3]) / 2, 16, delta=1.5, msg=name)
        # the bases', the hives' and the enemies' are the game's own
        for kind in ('base', 'base_upgrades', 'hive', 'hive_upgrades', 'enemysmall'):
            self.assertNotIn(f'hud_minimap_{kind}_diffuse.dds', pb.PERMANENT_PICTURES)
        # the areas laid over the map (the zones' colour, the events' discs and rings): none in 2008
        self.assertEqual(len(pb.MINIMAP_PICTURES), len(pb.MINIMAP_ICONS) + len(pb.MINIMAP_AREAS))
        for name in pb.MINIMAP_AREAS:
            area = pb.MINIMAP_PICTURES[f'hud_minimap_{name}_diffuse.dds']((32, 32), (0, 0, 32, 32))
            self.assertEqual(area.getchannel('A').getextrema(), (0, 0), name)
        self.assertTrue(set(pb.MINIMAP_PICTURES) <= set(pb.PERMANENT_PICTURES))

    def test_a_small_picture_of_two_colours_keeps_them_when_compressed(self):
        import io
        import struct as st
        from PIL import Image
        red, ink = (0xC4, 0x16, 0x18), (0x10, 0x0E, 0x0E)
        picture = Image.new('RGBA', (32, 32), ink + (0,))
        for y in range(4, 28):
            for x in range(4, 28):
                picture.putpixel((x, y), (red if (x // 3 + y // 5) % 2 else ink) + (255,))
        blocks = pb._bc3_small(picture)
        self.assertEqual(len(blocks), 64 * 16)
        dds = st.pack('<4sIIIIIII44xIII20xI16x', b'DDS ', 124, 0x1007, 32, 32, 0, 0, 1, 32, 4,
                      st.unpack('<I', b'DXT5')[0], 0x1000) + blocks
        back = Image.open(io.BytesIO(dds)).convert('RGBA')
        for y in range(32):
            for x in range(32):
                want, got = picture.getpixel((x, y)), back.getpixel((x, y))
                self.assertEqual(got[3], want[3], (x, y))
                if want[3]:
                    self.assertLess(max(abs(u - v) for u, v in zip(want[:3], got[:3])), 9, (x, y, got))

    def test_the_health_fill_is_a_red_bar_bound_in_black_wire(self):
        atlas = pb._health_atlas((512, 256), (0, 0, 512, 256))
        row, rows = pb.ATLAS_FILL
        band = [atlas.getpixel((x, y)) for y in range(row + rows // 5, row + rows * 4 // 5) for x in range(0, 512, 2)]
        red = [p for p in band if p[3] > 250 and p[0] > 170 and p[1] < 60 and p[2] < 70]
        black = [p for p in band if p[3] > 250 and max(p[:3]) < 40]
        self.assertGreater(len(red), len(band) * 0.55)        # mostly bright, pure red ...
        self.assertGreater(len(black), len(band) * 0.08)      # ... bound in black wire
        self.assertFalse([p for p in band if p[3] > 250 and p[1] > 90])   # no orange, no cream
        # the wire runs along both edges and sticks out past the body here and there
        middle = row + rows // 2
        for edge in (row + int(rows * 0.17), row + int(rows * 0.83)):
            dark = [x for x in range(512) if any(atlas.getpixel((x, y))[3] > 200 and max(atlas.getpixel((x, y))[:3]) < 60
                                                 for y in range(edge - 3, edge + 4))]
            self.assertGreater(len(dark), 300)
        past = [x for x in range(512) if atlas.getpixel((x, row + 3))[3] > 200 or atlas.getpixel((x, row + rows - 4))[3] > 200]
        self.assertTrue(past)
        self.assertLess(len(past), 200)
        self.assertGreater(atlas.getpixel((256, middle))[3], 250)

    def test_the_atlas_has_the_dark_of_the_bars_start_and_the_threads_by_the_n(self):
        atlas = pb._health_atlas((512, 256), (0, 0, 512, 256))
        row, rows, cols = pb.ATLAS_SHADE
        self.assertGreater(pb.ATLAS_FILL[0] + pb.ATLAS_FILL[1] + 2, 0)
        self.assertGreaterEqual(row, pb.ATLAS_FILL[0] + pb.ATLAS_FILL[1] + 4)       # clear of the fill ...
        self.assertLessEqual(row + rows + 4, pb.ATLAS_WIRE[0])                    # ... and of the wire
        middle = row + rows // 2
        alphas = [atlas.getpixel((x, middle))[3] for x in range(cols + 8)]
        self.assertGreater(alphas[0], 220)                    # black at the emblem ...
        self.assertEqual(alphas[cols:], [0] * 8)              # ... clear at its end
        self.assertTrue(all(a >= b - 2 for a, b in zip(alphas, alphas[1:])))
        self.assertLess(max(atlas.getpixel((0, middle))[:3]), 30)
        for y in (middle - 2, middle + 1):                    # the four rows the shape takes: the same
            self.assertLess(abs(atlas.getpixel((10, y))[3] - alphas[10]), 3)
        row, rows = pb.ATLAS_THREADS
        self.assertGreaterEqual(row, pb.ATLAS_WIRE[0] + pb.ATLAS_WIRE[1] + 4)
        self.assertLessEqual(row + rows, 256)
        ink = [(x, y) for y in range(row, row + rows) for x in range(512) if atlas.getpixel((x, y))[3] > 200]
        self.assertGreater(len(ink), 1200)
        self.assertLess(max(max(atlas.getpixel(p)[:3]) for p in ink), 40)          # black
        # on both sides of the N, none over its letter, none at the picture's ends (it repeats)
        xs = [x for x, _ in ink]
        half = pb.NORTH_ARC[0]
        letter = [x for x in xs if abs(x - 256) < 512 * 4 / (2 * half)]
        self.assertFalse(letter)
        self.assertGreater(len([x for x in xs if x < 256]), 400)
        self.assertGreater(len([x for x in xs if x > 256]), 400)
        self.assertGreater(min(xs), 2)
        self.assertLess(max(xs), 509)
        for y in (row, row + rows - 1):
            self.assertEqual(max(atlas.getpixel((x, y))[3] for x in range(512)), 0)
        # further round the ring than the N's own picture reaches
        self.assertGreater(max(abs(x - 256) for x in xs) * 2 * half / 512, 16 * pb.NORTH_SCALE + 10)

    def test_the_emblem_is_a_black_ring_with_a_see_through_scored_band(self):
        emblem = pb._bullseye((128, 128), (21, 9, 106, 121))
        self.assertEqual(emblem.getpixel((64, 64))[3], 255)                       # the black middle
        self.assertLess(max(emblem.getpixel((64, 64))[:3]), 30)
        ring = emblem.getpixel((64, 64 - int(128 * 0.445 * 0.92)))
        self.assertGreater(ring[3], 240)
        self.assertLess(max(ring[:3]), 30)
        band = [emblem.getpixel((64, 64 - r)) for r in range(int(57 * 0.57), int(57 * 0.78))]
        self.assertGreater(min(min(p[:3]) for p in band), 200)                    # light ...
        self.assertLess(min(p[3] for p in band), 140)                             # ... see-through between its lines
        self.assertGreater(max(p[3] for p in band), min(p[3] for p in band) + 30)  # its fine circles
        self.assertEqual(emblem.getpixel((2, 2))[3], 0)

    def test_the_ring_is_thin_and_plain_and_the_n_sits_on_thorns(self):
        ring = pb._ring((256, 256), (0, 0, 256, 256))
        alpha = ring.getchannel('A')
        self.assertEqual(alpha.getpixel((128, 128)), 0)
        self.assertEqual(alpha.getpixel((128, 128 - int(128 * (pb.RING_INNER - 0.04)))), 0)   # thin
        self.assertGreater(alpha.getpixel((128, 6)), 200)
        r, g, b, _ = ring.getpixel((128, 9))
        self.assertGreater(min(r, g, b), 190)                 # light, no thorns of its own
        north = pb._north((64, 64), (17, 12, 47, 49))
        solid = [north.getpixel((x, y)) for y in range(64) for x in range(64)]
        self.assertTrue([p for p in solid if p[3] > 250 and min(p[:3]) > 230])    # the white letter
        self.assertGreater(len([p for p in solid if p[3] > 250 and max(p[:3]) < 40]), 200)   # on black

    def test_the_city_map_has_light_flat_streets_on_dark_see_through_blocks(self):
        city = Image.new('RGBA', (64, 64), (0, 0, 0, 0))
        city.paste((0, 0, 0, 255), (8, 8, 56, 56))            # a block ...
        city.paste((200, 200, 200, 255), (8, 28, 56, 36))     # ... cut by a street's outline
        city.paste((130, 130, 130, 255), (8, 30, 56, 34))     # and its fill
        out = pb._grey_map(city)(city.copy())
        self.assertGreater(min(out.getpixel((32, 32))[:3]), 170)                # the street, flat light grey
        self.assertLess(abs(out.getpixel((32, 29))[0] - out.getpixel((32, 32))[0]), 15)   # no outline (grain only)
        r, g, b, a = out.getpixel((20, 16))
        self.assertEqual((max(r, g, b) < 60, a), (True, pb.MAP_BLOCK_ALPHA))    # a dark block, see-through
        self.assertEqual(out.getpixel((2, 2))[3], 0)                             # the water stays clear

    def test_the_pause_pictures_without_the_front_end(self):
        pictures = pb.pause_pictures(None)
        self.assertIn(pb.PAUSE_BAR, pictures)
        self.assertIn(pb.PAUSE_TICKS, pictures)
        self.assertIn(pb.PAUSE_ROW, pictures)
        self.assertNotIn(pb.PAUSE_PLATE, pictures)


if __name__ == '__main__':
    unittest.main()
