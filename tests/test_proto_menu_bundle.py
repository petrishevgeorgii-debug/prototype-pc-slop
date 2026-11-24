#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""PROTOTYPE starts without the bundle's game menu (scripts/proto_menu.py, skip_bundle_menu): the
legal screen's first frame calls LauncherContinue() right after InitializeLauncher() and plays on.
The movie here is made up: one frame whose code ends as the game's does."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import proto_menu as pm  # noqa: E402


def movie(code):
    # header, a 1-bit frame rect, rate and count; then DoAction, ShowFrame, End
    head = b'GFX\x08' + b'\0\0\0\0' + b'\x08\0' + struct.pack('<HH', 0x1e00, 1)
    body = pm.tag(12, code) + struct.pack('<H', 1 << 6) + b'\0\0'
    return pm.with_length(head + body)


def frame_code(*calls, stop=True):
    code = b''
    for name in calls:
        # Push 0.0 (a double, as the game's compiler writes it), the name; CallFunction; Pop
        push = b'\x06' + b'\0' * 8 + b'\0' + name.encode() + b'\0'
        code += b'\x96' + struct.pack('<H', len(push)) + push + b'\x3d\x17'
    return code + (b'\x07' if stop else b'') + b'\0'


def calls(data):
    for code, _, body, end in pm.tags(data, pm.movie_start(data), len(data)):
        if code == 12:
            acts = pm.actions(data, body, end, [])
            return [a[4][1] for a in acts if a[1] == 0x96], [a[1] for a in acts if a[1] == 0x07]
    return None


class BundleMenuTest(unittest.TestCase):
    def test_the_menu_goes_on_to_prototype(self):
        data = movie(frame_code('InitializeLauncher'))
        self.assertEqual(pm.identify(data + b'LauncherContinue fe_LaunchP2'), pm.LEGAL)
        names, stops = calls(pm.skip_bundle_menu(data))
        self.assertEqual(names, ['InitializeLauncher', 'LauncherContinue'])
        self.assertEqual(stops, [])

    def test_another_build_stays(self):
        with self.assertRaises(ValueError):
            pm.skip_bundle_menu(movie(frame_code('InitializeLauncher', stop=False)))


if __name__ == '__main__':
    unittest.main()
