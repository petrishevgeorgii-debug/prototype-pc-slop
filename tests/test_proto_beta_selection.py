#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The 2008 mod's chosen controls (scripts/proto_beta.py, patch_selection): what a menu control
shows in its chosen state takes the mark colour, which the menus' film pass shows as red. The
movies here are made up: controls shaped as the game's (a text button, a list row with a red bar,
a row with a red haze over its text)."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import proto_menu as pm  # noqa: E402
import proto_beta as pb  # noqa: E402

SHOW = struct.pack('<H', 1 << 6)
END = b'\0\0'
RECT = b'\x08\0'       # a 1-bit rectangle
GLOW = b'\x01\x02\xb0\x00\x00\xff' + struct.pack('<IIH', 5 << 16, 5 << 16, 0x100) + b'\x21'


def movie(*tags):
    head = b'GFX\x08' + b'\0\0\0\0' + b'\x08\0' + struct.pack('<HH', 0x1e00, 1)
    return pm.with_length(head + b''.join(tags) + SHOW + END)


def edit(char, colour):
    # read only, with a colour and a font: font 7 at 420 twips, no variable, no text
    return pm.tag(37, struct.pack('<H', char) + RECT + b'\x0d\x01' + struct.pack('<HH', 7, 420)
                  + colour.to_bytes(3, 'big') + b'\xff' + b'\0')


def shape(char):
    return pm.tag(2, struct.pack('<H', char) + RECT + b'\0\0\0\0')


def label(name):
    return pm.tag(43, name.encode() + b'\0')


def place(depth, char=None, cx=None, filters=None, move=False):
    f = {'move': move, 'depth': depth}
    if char is not None:
        f['char'] = char
    if cx is not None:
        f['cx'] = cx
    if filters is not None:
        f.update(flags3=1, rest=filters, actions=0)
    return pm.tag(70 if filters is not None else 26, pb._build_place(f))


def remove(depth):
    return pm.tag(28, struct.pack('<H', depth))


def sprite(char, *tags):
    return pm.tag(39, struct.pack('<HH', char, 2) + b''.join(tags) + END)


def places(data, sprite_id):
    out = []
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 39 and struct.unpack_from('<H', data, body)[0] == sprite_id:
            for c2, _, b2, e2 in pm.tags(data, body + 4, end):
                if c2 in (26, 70):
                    out.append(pb._parse_place(data, b2, c2, e2))
                elif c2 == 28:
                    out.append({'remove': struct.unpack_from('<H', data, b2)[0]})
    return out


def colour(data, char):
    for code, _, body, _ in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 37 and struct.unpack_from('<H', data, body)[0] == char:
            p = pb._colour_at(data, body)
            return int.from_bytes(data[p:p + 3], 'big')
    raise KeyError(char)


class SelectionTests(unittest.TestCase):
    def test_a_text_button_takes_the_mark_and_its_glow(self):
        # the main menu's button: another text, glowing, while chosen
        data = movie(edit(1, 0xc80000), edit(2, 0xffa448),
                     sprite(3, place(1, 2, filters=GLOW), SHOW),
                     sprite(4, label('UnHighlight'), place(1, 1), SHOW, remove(1),
                            label('Highlight'), place(1, 3), SHOW),
                     place(1, 4))
        out = pb.patch_selection(data)
        self.assertEqual(colour(out, 2), pb.MARK)
        self.assertEqual(colour(out, 1), 0xc80000)
        self.assertEqual(places(out, 3)[0]['rest'][2:5], b'\xb0\x00\xb0')
        self.assertEqual(struct.unpack_from('<I', out, 4)[0], len(out))

    def test_a_row_with_a_bar_keeps_its_text(self):
        # a list row: a flat red bar under the text while chosen
        red = ((256, 256, 256, 102), (200, 0, 0, 0))
        data = movie(edit(1, 0xffa448), edit(2, 0xffcc99), shape(5),
                     sprite(4, label('unhighlight'), place(3, 1), SHOW, remove(3),
                            label('highlight'), place(1, 5, cx=red), place(3, 2), SHOW),
                     place(1, 4))
        out = pb.patch_selection(data)
        self.assertEqual(colour(out, 2), 0xffcc99)
        bar = [f for f in places(out, 4) if f.get('char') == 5][0]
        self.assertEqual(bar['cx'], ((0, 0, 0, 102), (200, 0, 200, 0)))
        self.assertEqual(bar['depth'], 1)

    def test_a_haze_over_the_text_goes_under_it(self):
        haze = ((0, 0, 0, 102), (153, 0, 0, 0))
        data = movie(edit(1, 0xffcc99), shape(5),
                     sprite(4, label('highlight'), place(3, 1), place(8, 5, cx=haze), SHOW,
                            label('unhighlight'), remove(8), SHOW),
                     place(1, 4))
        out = pb.patch_selection(data)
        rows = places(out, 4)
        self.assertEqual([f['depth'] for f in rows if f.get('char') == 5], [2])
        self.assertIn({'remove': 2}, rows)
        self.assertEqual(colour(out, 1), 0xffcc99)

    def test_other_states_and_plain_sprites_stay(self):
        red = ((0, 0, 0, 256), (200, 0, 0, 0))
        data = movie(edit(1, 0xff0000), shape(5),
                     sprite(4, label('off'), place(1, 5, cx=red), SHOW, label('on'), place(3, 1), SHOW),
                     sprite(6, place(1, 5, cx=red), place(3, 1), SHOW),
                     place(1, 4), place(2, 6))
        self.assertIs(pb.patch_selection(data), data)

    def test_a_kept_sprite_stays(self):
        data = movie(edit(1, 0xc80000), edit(2, 0xffa448),
                     sprite(4, label('UnHighlight'), place(1, 1), SHOW, remove(1),
                            label('Highlight'), place(1, 2), SHOW),
                     place(1, 4))
        self.assertIs(pb.patch_selection(data, keep=(4,)), data)


if __name__ == '__main__':
    unittest.main()
