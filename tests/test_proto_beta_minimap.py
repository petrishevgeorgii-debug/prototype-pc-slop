#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The 2008 minimap (scripts/proto_beta.py, patch_minimap): bigger and further left, the current
disguise's disc beside its ring, the other disc and the awareness eye hidden. The movie here is
made up: the HUD's elements, placed and named as the game's."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import proto_menu as pm  # noqa: E402
import proto_beta as pb  # noqa: E402

SHOW = struct.pack('<H', 1 << 6)
END = b'\0\0'


def place(depth, char, name, x, y, scale=65536, cx=None):
    f = {'move': 0, 'depth': depth, 'char': char, 'name': name, 'matrix': (scale, scale, 0, 0, x, y)}
    if cx:
        f['cx'] = cx
    return pm.tag(26, pb._build_place(f))


def sprite(char, *tags):
    return pm.tag(39, struct.pack('<HH', char, 1) + b''.join(tags) + SHOW + END)


def movie():
    head = b'GFX\x08' + b'\0\0\0\0' + b'\x08\0' + struct.pack('<HH', 0x1e00, 1)
    body = (sprite(10) + sprite(11, place(1, 10, b'mcAwareness', -503, -153)) +
            sprite(12, place(1, 10, b'mcDisguise1', 335, 753, 39321, ((256, 256, 256, 128), None)),
                   place(23, 10, b'mcDisguise0', 3011, 862, 49152)) +
            sprite(13, place(5, 10, b'map', 6, -4, cx=((256, 256, 256, 192), None)),
                   place(24, 10, b'player', 6, -4, 6554, ((256, 256, 256, 128), None))) +
            place(373, 13, b'minimapHUD', 3389, 11840, 65547) +
            place(398, 11, b'awarenessHUD', 5322, 10663) +
            place(400, 12, b'perceptionHUD', 2036, 9265))
    return pm.with_length(head + body + SHOW + END)


def named(data, sprite_id=None):
    if sprite_id is None:
        out = {}
        pb.edit_root_places(data, lambda f: out.__setitem__(f.get('name'), f) or False)
        return out
    return {f.get('name'): f for f in pb._places(data, sprite_id)}


class MinimapTests(unittest.TestCase):
    def test_the_2008_layout(self):
        out = pb.patch_minimap(movie())
        sx, sy, _, _, tx, ty = named(out)[b'minimapHUD']['matrix']
        self.assertAlmostEqual(sx / 65536, pb.MINIMAP_SCALE, places=2)
        self.assertAlmostEqual(pb.MINIMAP_SCALE, 1.12, places=2)        # the footage's calm ring: 172 across
        ring = (tx / 20 + pb.MINIMAP_SCALE * pb.MINIMAP_RING[0], ty / 20 + pb.MINIMAP_SCALE * pb.MINIMAP_RING[1])
        self.assertTrue(pb.has_minimap(out))
        self.assertFalse(pb.has_minimap(movie()))
        self.assertAlmostEqual(ring[0], pb.MINIMAP_CENTRE[0], delta=0.1)
        self.assertAlmostEqual(ring[1], pb.MINIMAP_CENTRE[1], delta=0.1)
        discs = named(out, 12)
        _, _, _, _, dx, dy = discs[b'mcDisguise0']['matrix']
        self.assertAlmostEqual(101.8 + dx / 20, pb.DISGUISE_CENTRE[0], delta=0.1)
        self.assertAlmostEqual(463.25 + dy / 20, pb.DISGUISE_CENTRE[1], delta=0.1)
        self.assertEqual(discs[b'mcDisguise1']['cx'][0][3], 0)
        self.assertEqual(named(out, 11)[b'mcAwareness']['cx'][0][3], 0)
        # the map denser under the ring, the player's mark red
        inside = named(out, 13)
        self.assertEqual(inside[b'map']['cx'][0][3], pb.MINIMAP_MAP_ALPHA)
        r, g, b, a = inside[b'player']['cx'][0]
        self.assertEqual((r > 180, g < 40, b < 40, a), (True, True, True, 256))
        self.assertEqual(struct.unpack_from('<I', out, 4)[0], len(out))

    def test_another_layout_stays(self):
        data = movie().replace(b'perceptionHUD', b'perceptionHUX')
        self.assertEqual(pb.patch_minimap(data), data)


class QuickSelectTests(unittest.TestCase):
    def test_the_slot_keeps_the_icon_gold_and_the_flash_red(self):
        head = b'GFX\x08' + b'\0\0\0\0' + b'\x08\0' + struct.pack('<HH', 0x1e00, 1)
        icon = pm.tag(26, pb._build_place({'move': 0, 'depth': 4, 'char': 10, 'name': b'iconWrapper',
                                           'cx': ((0, 0, 0, 256), (255, 255, 255, 0))}))
        glow = pm.tag(26, pb._build_place({'move': 0, 'depth': 1, 'char': 10,
                                           'cx': ((0, 0, 0, 192), (255, 255, 235, 0))}))
        slot = pm.tag(39, struct.pack('<HH', 20, 1) + icon + glow + SHOW + END)
        hud = pm.tag(39, struct.pack('<HH', 21, 1) + place(1, 20, b'slot0', 0, 0) + SHOW + END)
        data = pm.with_length(head + sprite(10) + slot + hud + SHOW + END)
        out = pb.patch_quick_select(data)
        rows = {f['depth']: f['cx'] for f in pb._places(out, 20)}
        self.assertEqual(rows[4], ((256, 256, 256, 256), None))
        self.assertEqual(rows[1], ((0, 0, 0, 192), (255, 255, 235, 0)))   # (its picture is not the flash's here)


if __name__ == '__main__':
    unittest.main()
