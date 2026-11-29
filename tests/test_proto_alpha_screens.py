#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The alpha mod's pause list, its map and its upgrades (scripts/proto_alpha.py: patch_pause,
patch_map, patch_shop). The movies here are made up: the parts placed and named as the game's."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import proto_alpha as pa  # noqa: E402
import proto_beta as pb  # noqa: E402
import proto_menu as pm  # noqa: E402
from test_proto_beta_health import END, RECT, SHOW, image, place, shape, sprite  # noqa: E402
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


# ---- the pause's map

STREETS, PARK, EDGE = (46, 41, 31), (34, 30, 24), (112, 101, 71)
MAP_SHAPE, ZONE_SHAPE, ZONE, DISTRICTS, MAP, PAUSE_MAP, OTHER_SHAPE = 20, 21, 22, 23, 24, 25, 26
NAME_1, NAME_2 = 30, 31
GLOW = bytes.fromhex('0102000000ff0000020000000200000121')      # the game's glow about a name: black, 2 wide, its strength 1


def shape4(char, sets):
    """A DefineShape4 of colours: `sets` are [(fills, lines)], each a list of colours; the first
    set's in the shape's head, every later one a new set of styles half way through. Each set
    draws a line or two, straight and curved, in its first fill and line."""
    def styles(fills, lines):
        return (bytes((len(fills),)) + b''.join(b'\0' + bytes(c) + b'\xff' for c in fills)
                + bytes((len(lines),)) + b''.join(struct.pack('<H', 40) + b'\0\0' + bytes(c) + b'\xff' for c in lines))
    body = struct.pack('<H', char) + RECT + RECT + b'\0'
    for n, (fills, lines) in enumerate(sets):
        w = pb._BitWriter()
        if n == 0:
            body += styles(fills, lines)
        w.u(2, 4), w.u(1, 4)                                    # two bits for a fill, one for a line
        w.u(0, 1), w.u(8 | 4 | 1, 5)                            # a move, a fill and a line
        w.u(11, 5), w.s(-300, 11), w.s(200, 11), w.u(1, 2), w.u(1, 1)
        w.u(1, 1), w.u(1, 1), w.u(9, 4), w.u(1, 1), w.s(400, 11), w.s(-20, 11)      # a line across and down
        w.u(1, 1), w.u(1, 1), w.u(9, 4), w.u(0, 1), w.u(1, 1), w.s(300, 11)         # one straight down
        w.u(1, 1), w.u(0, 1), w.u(8, 4), w.s(10, 10), w.s(20, 10), w.s(30, 10), w.s(-40, 10)   # a curve
        if n + 1 < len(sets):
            w.u(0, 1), w.u(16, 5)                               # new styles: they follow, from a whole byte
            body += w.bytes() + styles(*sets[n + 1])
        else:
            w.u(0, 1), w.u(0, 5)
            body += w.bytes()
    return pm.tag(83, body)


def placed3(depth, char, at, name=None, cx=None, flags3=0, rest=b''):
    f = {'move': 0, 'flags3': flags3, 'depth': depth, 'char': char, 'matrix': (65536, 65536, 0, 0, at[0], at[1]), 'rest': rest, 'actions': 0}
    if name:
        f['name'] = name
    if cx:
        f['cx'] = cx
    return pm.tag(70, pb._build_place(f))


def map_movie(layers=True, colours=(STREETS, PARK, EDGE)):
    """The pause's map as the game's: the island's streets one shape of colours (the park, the
    streets and, in a later set of styles, the bridges; a line along the streets), the two
    sides' grounds two places of one white shape that add their light, the districts' names
    with a glow."""
    streets, park, edge = colours
    body = (shape4(MAP_SHAPE, [([park, streets], [edge]), ([streets], [])]) + shape(ZONE_SHAPE) + shape(OTHER_SHAPE)
            + edit_text(NAME_1, (-2, 110, -2, 30), align=2) + edit_text(NAME_2, (-2, 90, -2, 30), align=2)
            + sprite(ZONE, place(1, ZONE_SHAPE))
            + sprite(DISTRICTS, placed3(1, NAME_1, (-4599, -1695), flags3=1, rest=GLOW), placed3(2, NAME_2, (1369, -2152), flags3=1, rest=GLOW))
            + sprite(MAP, place(1, OTHER_SHAPE, (-7367, -11241), name=b'mcGround', cx=((256, 256, 256, 179), None)),
                     place(14, MAP_SHAPE),
                     placed3(15, ZONE, (-9720, -12240), b'mcInfectedLayer' if layers else b'mcLayer', ((0, 0, 0, 256), (74, 0, 0, 0)), 2, b'\x08'),
                     placed3(17, ZONE, (-9720, -12240), b'mcMilitaryLayer', ((0, 0, 0, 256), (1, 20, 50, 0)), 2, b'\x08'),
                     place(19, DISTRICTS, (-1125, -6203), name=b'mcDistricts'))
            + sprite(PAUSE_MAP, place(1, MAP, name=b'mcMap')) + exported((PAUSE_MAP, b'Map'))
            + place(73, PAUSE_MAP, (12800, 7200), name=b'mcPauseMap'))
    return pm.with_length(HEAD + body + SHOW + END)


class MapTests(unittest.TestCase):
    def setUp(self):
        self.game = map_movie()
        self.out = pa.patch_map(self.game)

    def test_a_shapes_colours_are_found_through_every_set_of_its_styles(self):
        fills, lines = pa.shape_styles(self.game, MAP_SHAPE)
        self.assertEqual([c for _, c in fills], [PARK + (255,), STREETS + (255,), STREETS + (255,)])
        self.assertEqual([c for _, c in lines], [EDGE + (255,)])
        for offset, colour in fills + lines:
            self.assertEqual(tuple(self.game[offset:offset + 4]), colour)
        self.assertIsNone(pa.shape_styles(self.game, ZONE_SHAPE))                            # (a shape of the older kinds)
        self.assertIsNone(pa.shape_styles(self.game, 999))
        cut = self.game[:pa.shape_tag(self.game, MAP_SHAPE)[2] - 3]
        self.assertIsNone(pa.shape_styles(cut + b'\xff' * 3, MAP_SHAPE))                     # (a shape that does not end)

    def test_the_streets_are_grey_with_a_pale_edge_the_park_dark(self):
        self.assertFalse(pa.has_map(self.game))
        self.assertTrue(pa.has_map(self.out))
        fills, lines = pa.shape_styles(self.out, MAP_SHAPE)
        self.assertEqual([c[:3] for _, c in fills], [pa.MAP_PARK, pa.MAP_STREETS, pa.MAP_STREETS])
        self.assertEqual([c[:3] for _, c in lines], [pa.LINE])
        self.assertEqual({c[3] for _, c in fills + lines}, {255})
        # grey, not the minimap's white: the pale marks and the white names are read on it
        self.assertLess(max(pa.MAP_STREETS), 150)
        self.assertGreater(min(pa.MAP_STREETS), 100)
        self.assertLess(max(pa.MAP_PARK), min(pa.MAP_STREETS) // 2)
        self.assertEqual(struct.unpack_from('<I', self.out, 4)[0], len(self.out))

    def test_the_two_grounds_are_films_in_colours_the_menus_leave_alone(self):
        layers = {f['name']: f for f in pb._places(self.out, MAP) if f.get('name') in pa.MAP_ZONES}
        self.assertEqual(set(layers), set(pa.MAP_ZONES))
        for name, (colour, alpha) in pa.MAP_ZONES.items():
            f = layers[name]
            self.assertEqual(f['cx'], ((0, 0, 0, alpha), (*colour, 0)))
            self.assertEqual((f['flags3'], f['rest']), (2, b'\x01'))                         # laid over the map, not added to it
            self.assertEqual(f['matrix'][4:], (-9720, -12240))
            self.assertTrue(100 < alpha < 200)
            # the menus' picture sets anew what is red or orange: red the largest and the hue under 44 degrees
            r, g, b = colour
            hue = 60.0 * (g - b) / (max(colour) - min(colour))
            self.assertTrue(r < max(colour) or hue > 46, (name, hue))
        infected, military = (pa.MAP_ZONES[n][0] for n in (b'mcInfectedLayer', b'mcMilitaryLayer'))
        self.assertGreater(infected[0], infected[2] * 2)                                     # a gold
        self.assertGreater(military[2], military[0])                                         # a steel blue

    def test_the_districts_names_are_white_with_a_dark_rim(self):
        for char in (NAME_1, NAME_2):
            self.assertEqual(text_colour(self.out, char), pa.MAP_NAMES)
        for f in pb._places(self.out, DISTRICTS):
            rest = f['rest']
            self.assertEqual((f['flags3'], len(rest), rest[:6]), (1, 17, b'\x01\x02\x00\x00\x00\xff'))
            self.assertEqual(struct.unpack_from('<ii', rest, 6), (round(pa.MAP_RIM[0] * 65536),) * 2)
            self.assertEqual(struct.unpack_from('<H', rest, 14)[0], round(pa.MAP_RIM[1] * 256))
            self.assertEqual(rest[16], GLOW[16])
        self.assertGreater(pa.MAP_RIM[1], 4)                                                 # (the game's is 1: a faint shadow)

    def test_a_map_laid_out_otherwise_is_left_alone(self):
        for other in (map_movie(layers=False), map_movie(colours=((1, 2, 3), (4, 5, 6), (7, 8, 9))), self.out, pause_movie()):
            self.assertEqual(pa.patch_map(other), other)
            self.assertEqual(pa.has_map(other), other is self.out)


# ---- the upgrades

BAR_SHAPE, BAR, SWELL, FRAME_SHAPE, FRAME, TAG, NEW, ROW, DECOR = 20, 21, 22, 23, 24, 25, 26, 27, 28
T_COST, T_NAME, T_COST_ON, T_NAME_ON, T_HEAD, T_COST_GOT, T_NAME_GOT, T_NEW_NAME, T_NEW_COST = 30, 31, 32, 33, 34, 35, 36, 37, 38
RED_GLOW = bytes.fromhex('0102af0000ff0000020000000200000121')
BAR_AT = (18677107, 979768, 0, 0, -5672, -320)          # the game's bar: a square of two units, 570 by 30
HEAD_AT = (19333004, 1131115, 0, 0, -6070, -334)


def bar_shape(char):
    """A square of two units with one fill (the game's: a white picture)."""
    w = pb._BitWriter()
    w.u(7, 5)
    for v in (0, 40, 0, 40):
        w.s(v, 7)
    return pm.tag(2, struct.pack('<H', char) + w.bytes() + b'\x01\0\xff\xff\xff\0\x10\0')


def put(depth, char, matrix, name=None, cx=None, rest=None):
    f = {'move': 0, 'depth': depth, 'char': char, 'matrix': matrix}
    if name:
        f['name'] = name
    if cx:
        f['cx'] = cx
    if rest:
        f.update(flags3=1, rest=rest, actions=0)
    return pm.tag(70 if rest else 26, pb._build_place(f))


def gone(depth):
    return pm.tag(28, struct.pack('<H', depth))


def shop_movie(header=True, bar=BAR):
    """The upgrades' row as the game's: a frame for each state, the bar at depth 1 all through."""
    at = lambda x, y: (65536, 65536, 0, 0, x, y)    # noqa: E731
    row = pm.tag(39, struct.pack('<HH', ROW, 8) + label(b'unhighlight')
                 + put(1, bar, BAR_AT, cx=((0, 0, 0, 90), None)) + put(3, T_COST, at(3400, -320), b'smallCostTxt')
                 + put(4, T_NAME, at(-5400, -320), b'upgradeTxt') + put(24, NEW, at(460, 20), b'mcNewText', ((256, 256, 256, 0), None))
                 + put(27, TAG, at(2115, -18), b'mcCoreUpgrade') + SHOW
                 + gone(3) + gone(4) + label(b'highlight') + moved(1, None, ((0, 0, 0, 102), (200, 0, 0, 0)))
                 + put(3, SWELL, at(130, -20)) + put(5, T_COST_ON, at(3400, -320), b'smallCostTxt', rest=RED_GLOW)
                 + put(6, T_NAME_ON, at(-5400, -320), b'upgradeTxt', rest=RED_GLOW) + SHOW
                 + gone(1) + gone(3) + gone(5) + gone(6) + label(b'unhighlightedEmpty') + moved(27, None, ((256, 256, 256, 0), None)) + SHOW
                 + (label(b'header') if header else b'') + put(1, bar, HEAD_AT, cx=((256, 256, 256, 192), None))
                 + put(3, FRAME, at(6135, -41), cx=((256, 256, 256, 128), None)) + put(5, DECOR, at(2200, -13))
                 + put(23, T_HEAD, at(-5850, -299), b'upgradeTxt') + SHOW
                 + gone(3) + gone(5) + gone(23) + label(b'purchased') + moved(1, BAR_AT, ((0, 0, 0, 90), None))
                 + put(3, T_COST_GOT, at(3400, -309), b'smallCostTxt', rest=RED_GLOW) + put(4, T_NAME_GOT, at(-5398, -309), b'upgradeTxt', rest=RED_GLOW)
                 + moved(27, None, (None, None)) + SHOW
                 + gone(3) + gone(4) + label(b'new') + moved(24, None, (None, None)) + SHOW
                 + moved(24, None, ((128, 128, 128, 256), None)) + SHOW + SHOW + END)
    texts = b''.join(edit_text(char, (-2, 111 if b'cost' in name else 420, -2, 33.65), align=1 if b'cost' in name else 0)
                     for char, name in ((T_COST, b'cost'), (T_NAME, b'name'), (T_COST_ON, b'cost'), (T_NAME_ON, b'name'), (T_HEAD, b'name'),
                                        (T_COST_GOT, b'cost'), (T_NAME_GOT, b'name'), (T_NEW_NAME, b'name'), (T_NEW_COST, b'cost')))
    body = (bar_shape(BAR_SHAPE) + shape(FLAT) + shape4(FRAME_SHAPE, [([], [(153, 0, 0)])]) + texts
            + sprite(BAR, place(1, BAR_SHAPE)) + sprite(DECOR, place(1, FLAT))
            + sprite(SWELL, put(1, BAR, (17759882, 963985, 0, 0, -5518, -298), cx=((0, 0, 0, 154), (200, 0, 0, 0))))
            + sprite(FRAME, place(1, FRAME_SHAPE)) + sprite(TAG, place(1, FLAT))
            + sprite(NEW, put(1, T_NEW_NAME, at(-5870, -346), b'upgradeTxt'), put(2, T_NEW_COST, at(2771, -338), b'costTxt'))
            + row + exported((ROW, pa.SHOP_ROW)))
    return pm.with_length(HEAD + body + SHOW + END)


class ShopTests(unittest.TestCase):
    def setUp(self):
        self.game = shop_movie()
        self.out = pa.patch_shop(self.game)
        self.frames = pa._timeline(self.out, ROW)
        self.labels = pb._sprite_frames(self.out, ROW)[1]

    def bar(self, state):
        return next(f for f in self.frames[self.labels[state]] if f['depth'] == 1)

    def parts(self, char):
        out = {}
        for f in pb._places(self.out, char):
            sx, sy, _, _, tx, ty = f['matrix']
            out[f['depth']] = ((tx / 20, ty / 20, tx / 20 + sx / 65536, ty / 20 + sy / 65536),
                               tuple(round(v * 255 / 256) for v in f['cx'][0][:3]), f['cx'][0][3])
        return out

    def test_a_row_lies_on_a_dark_plate_with_a_pale_edge(self):
        self.assertFalse(pa.has_shop(self.game))
        self.assertTrue(pa.has_shop(self.out))
        plain = self.bar('unhighlight')
        self.assertFalse(plain['move'])
        self.assertNotIn(plain['char'], pb._char_ids(self.game))
        self.assertEqual((plain['matrix'], plain['cx']), ((65536, 65536, 0, 0, 0, 0), ((256, 256, 256, 256), None)))
        parts = self.parts(plain['char'])
        box = (-283.6, -16.0, 286.4, 13.9)                                                   # where the game's bar lay
        for got, want in zip(parts[1][0], box):
            self.assertAlmostEqual(got, want, delta=0.06)
        self.assertEqual(parts[1][1:], (pa.PAUSE_DARK, 256))
        self.assertEqual(len(parts), 5)
        wide = pa.SHOP_EDGE[0]
        for depth, (rect, colour, alpha) in parts.items():
            if depth > 1:
                self.assertEqual((colour, alpha), (pa.LINE, pa.SHOP_EDGE[1]))
                self.assertAlmostEqual(min(rect[2] - rect[0], rect[3] - rect[1]), wide, delta=0.06)
                self.assertTrue(box[0] - 0.06 <= rect[0] and rect[2] <= box[2] + 0.06 and box[1] - 0.06 <= rect[1] and rect[3] <= box[3] + 0.06)
        # the rows are 40 apart: the plates do not touch
        self.assertLess(box[3] - box[1], 40 - 8)
        # a bought row and a new one lie on the same plate: put where the header's bar was
        bought = self.bar('purchased')
        self.assertEqual((bought['move'], bought['char'], bought['matrix'], bought['cx']), (1, plain['char'], plain['matrix'], plain['cx']))
        self.assertEqual([f for f in self.frames[self.labels['new']] if f['depth'] == 1], [])

    def test_the_chosen_row_lies_on_a_white_plate_that_is_still(self):
        chosen = self.bar('highlight')
        self.assertEqual((chosen['move'], chosen['matrix'], chosen['cx']), (1, (65536, 65536, 0, 0, 0, 0), ((256, 256, 256, 256), None)))
        self.assertNotEqual(chosen['char'], self.bar('unhighlight')['char'])
        parts = self.parts(chosen['char'])
        self.assertEqual(len(parts), 1)
        self.assertEqual(parts[1][1:], (pa.WHEEL_WHITE, 256))
        self.assertEqual(parts[1][0], self.parts(self.bar('unhighlight')['char'])[1][0])
        swelling = [f for f in self.frames[self.labels['highlight']] if f.get('char') == SWELL]
        self.assertEqual([seen(f) for f in swelling], [0])                                   # the game's red, swelling
        self.assertEqual(swelling[0]['matrix'], (65536, 65536, 0, 0, 130, -20))

    def test_a_header_lies_on_a_dark_plate_between_two_pale_lines(self):
        header = self.bar('header')
        self.assertFalse(header['move'])
        parts = self.parts(header['char'])
        box = (-303.5, -16.7, 286.5, 17.8)
        for got, want in zip(parts[1][0], box):
            self.assertAlmostEqual(got, want, delta=0.06)
        self.assertEqual(parts[1][1:], (pa.PAUSE_DARK, pa.SHOP_HEADER[0]))
        self.assertEqual(sorted(parts), [1, 2, 3])
        for depth, edge in ((2, box[1]), (3, box[3] - pa.SHOP_HEADER[1])):
            rect, colour, alpha = parts[depth]
            self.assertEqual((colour, alpha), (pa.LINE, pa.SHOP_HEADER[2]))
            self.assertAlmostEqual(rect[1], edge, delta=0.06)
            self.assertAlmostEqual(rect[3] - rect[1], pa.SHOP_HEADER[1], delta=0.06)
            self.assertAlmostEqual(rect[2] - rect[0], box[2] - box[0], delta=0.1)
        at = {f['char']: f for f in self.frames[self.labels['header']] if 'char' in f}
        self.assertEqual(seen(at[FRAME]), 0)                                                 # the game's red frame
        self.assertEqual(seen(at[DECOR]), 256)
        self.assertEqual(text_colour(self.out, T_HEAD), pa.WHEEL_WHITE)

    def test_the_names_are_bone_gold_when_bought_and_dark_on_the_white_plate(self):
        for chars, colour in (((T_COST, T_NAME, T_NEW_NAME, T_NEW_COST), pa.LINE), ((T_COST_ON, T_NAME_ON), pa.PAUSE_DARK),
                              ((T_COST_GOT, T_NAME_GOT), pa.REST_GOLD)):
            for char in chars:
                self.assertEqual(text_colour(self.out, char), colour, char)
        self.assertEqual(pa.alpha_colour(pa.REST_GOLD), pa.REST_GOLD)                       # the HUD's gold: a power in use
        glows = [f for frame in self.frames for f in frame if f.get('rest')]
        self.assertEqual(len(glows), 4)
        for f in glows:                                                                      # the red glow: there, and not seen
            self.assertEqual((f['flags3'], f['rest'][:6], f['rest'][6:]), (1, b'\x01\x02\xaf\x00\x00\x00', RED_GLOW[6:]))
        # the costs a little in from the plate's right edge; the names where they were
        costs = [f['matrix'][4] for frame in self.frames for f in frame if f.get('name') == b'smallCostTxt']
        self.assertEqual(costs, [3400 - 120] * 3)
        self.assertEqual([f['matrix'][4] for f in pb._places(self.out, NEW)], [-5870, 2771 - 120])
        self.assertEqual([f['matrix'][4] for frame in self.frames for f in frame if f.get('name') == b'upgradeTxt'], [-5400, -5400, -5850, -5398])
        right = 3400 / 20 - 6 + 111 - 2                                                      # a cost's right edge (the field's gutter is 2)
        self.assertAlmostEqual(286.4 - right, 13.4, delta=0.1)
        self.assertAlmostEqual(-5400 / 20 + 2 - -283.6, 15.6, delta=0.1)                     # a name's left edge from the plate's
        self.assertEqual(struct.unpack_from('<I', self.out, 4)[0], len(self.out))

    def test_a_shop_laid_out_otherwise_is_left_alone(self):
        for other in (shop_movie(header=False), shop_movie(bar=FLAT), self.out, pause_movie(), map_movie()):
            self.assertEqual(pa.patch_shop(other), other)
        self.assertFalse(pa.has_shop(map_movie()))


class MenuTests(unittest.TestCase):
    def test_the_alpha_takes_the_map_and_the_upgrades(self):
        movies = {pm.ALPHA_MAP: map_movie(), pm.ALPHA_SHOP: shop_movie()}
        self.assertEqual(pm.MARKERS[pm.ALPHA_MAP][:2], tuple(pa.MAP_ZONES))
        self.assertIn(pa.SHOP_ROW, pm.MARKERS[pm.ALPHA_SHOP])
        self.assertEqual((pm.ALPHA_MAP, pm.ALPHA_SHOP), (pa.MAP, pa.SHOP))
        for name in movies:                                                                 # told among an archive's unnamed members
            self.assertEqual(pm.identify(b''.join(pm.MARKERS[name])), name)


if __name__ == '__main__':
    unittest.main()
