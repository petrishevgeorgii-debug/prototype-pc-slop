#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The 2008 mod's jacket (scripts/proto_beta.py, patch_alex): the emblem on the back of Alex's
jacket painted out and the 2008 print drawn across the yoke, every mip level written again.
The model here is made up: one texture chunk named as the game's, in the game's layout."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
try:
    from PIL import Image, ImageDraw
    import proto_beta as pb  # noqa: E402
except ImportError:  # no Pillow here
    Image = None


def chunk(cid, body, children=b''):
    return struct.pack('<III', cid, 12 + len(body), 12 + len(body) + len(children)) + body + children


def gnf(fmt, width, height, payload):
    header = 248
    words = [0, fmt << 20, (width - 1) | ((height - 1) << 14), 13 << 20, 0, 0, 0, 0]
    head = b'GNF ' + struct.pack('<I', header) + b'\0' * 8 + struct.pack('<8I', *words)
    return head + b'\0' * (header + 8 - len(head)) + payload


def model(picture):
    """A P3D with the jacket's texture (BC1, all its mip levels, as the game stores it)."""
    payload = pb._mip_payload(picture, 35, 11)
    name = bytes([len(pb.JACKET) + 1]) + pb.JACKET.encode() + b'\0'
    texture = chunk(0x19000, name, chunk(0x19001, b'', chunk(0x19002, b'\0' * 4, gnf(35, 1024, 1024, payload))))
    return b'P3D\xff' + struct.pack('<II', 12, 12 + len(texture)) + texture


@unittest.skipIf(Image is None, 'Pillow is not installed')
class JacketTests(unittest.TestCase):
    def test_the_emblem_grows_pink_and_the_rest_stays(self):
        jacket = Image.new('RGB', (1024, 1024), (14, 14, 16))
        ImageDraw.Draw(jacket).rectangle((90, 290, 190, 330), fill=(200, 10, 12))   # the emblem
        data = model(jacket)
        out, changed = pb.patch_alex(data)
        self.assertTrue(changed)
        self.assertEqual(len(out), len(data))
        g = out[out.index(b'GNF '):]
        fmt, w, h, _, header = __import__('proto_prompts').gnf_info(g)
        picture = pb._decode_level(g[header:], w, h, fmt).convert('RGB')
        x0, y0, x1, y1 = pb.YOKE
        printed = [(x, y) for y in range(y0, y1) for x in range(x0, x1)
                   if (lambda p: p[0] > 120 and p[1] > 60)(picture.getpixel((x, y)))]
        xs = [x for x, _ in printed]
        self.assertGreater(max(xs) - min(xs), 100 * 1.3)   # the emblem (100 wide), half as big again
        self.assertAlmostEqual((max(xs) + min(xs)) / 2, 140, delta=6)
        for x in range(x0, x1, 3):                         # no bright pure red left: pink only
            for y in range(y0, y1, 3):
                r, g_, b = picture.getpixel((x, y))
                self.assertFalse(r > 120 and g_ < 40, (x, y))
        g0 = data[data.index(b'GNF '):]
        before = pb._decode_level(g0[header:], w, h, fmt).convert('RGB')
        for box in ((0, 0, 830, 250), (0, 380, 740, 1024), (300, 250, 740, 380)):   # the rest stays,
            self.assertEqual(picture.crop(box).tobytes(), before.crop(box).tobytes())   # block for block

    def test_another_model_stays(self):
        data = b'P3D\xff' + struct.pack('<II', 12, 12)
        self.assertEqual(pb.patch_alex(data), (data, False))


if __name__ == '__main__':
    unittest.main()
