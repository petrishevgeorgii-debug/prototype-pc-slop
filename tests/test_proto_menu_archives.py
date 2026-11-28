#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The 2008 mod in a game kept in archives (scripts/proto_menu.py: archive_view, archive_packages,
write_archive_patch): its picture packages are members of p1/*.rcf, found by a picture each
holds, read as the game will see them under another override's patch (the keyboard prompts'),
and replaced in a patch that leaves that override's copy of the same member out. The archive
here is made up."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import proto_menu as pm  # noqa: E402


def package(first, *pictures):
    """A package as far as archive_packages reads it: its first chunk a picture named `first`."""
    name = first.encode()
    body = b'P3D\xff' + b'\0' * 8 + struct.pack('<I', 0x19000) + b'\0' * 8 + bytes([len(name)]) + name
    return body + b'\0' * 64 + b'\0'.join(p.encode() for p in pictures) + b'\0' * 64


def rz(data):
    return b'RZ\0\0' + struct.pack('<III', 0, len(data), 0) + zlib.compress(data, 6)


def archive(path, members):
    data = bytearray()
    entries = []
    for i, member in enumerate(members):
        entries.append((0x100 + i, 0x1000 + len(data), len(member)))
        data += member + b'\0' * (-len(member) % 0x800)
    head = bytearray(pm.RCF_MAGIC.ljust(0x1000, b'\0'))
    table = b''.join(struct.pack('<III', *e) for e in entries)
    struct.pack_into('<II', head, 0x24, 0x1000 + len(data), len(table))
    path.write_bytes(bytes(head) + bytes(data) + table)
    return [0x1000 + len(data) + 12 * i for i in range(len(members))]     # the entries' offsets


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        self.hud = package('buttonhint__I1.dds', 'protohud__I109.dds', 'buttonhint__I16.dds')
        self.world = package('street_diffuse.dds', 'protohud__I109.dds')       # not a HUD package by its first picture
        self.permanent = package('hud_map_radio_diffuse.dds', 'hud_minimap_event_kill_diffuse.dds')
        self.path = self.root / 'art.rcf'
        self.at = archive(self.path, [rz(self.hud), rz(self.world), self.permanent, b'x' * 100])

    def tearDown(self):
        self.dir.cleanup()

    def test_the_packages_are_found_by_their_pictures(self):
        found = pm.archive_packages([self.path], {})
        self.assertEqual(set(found), {'fe_ingame', 'fe_permanent'})
        path, entry_at, data, packed = found['fe_ingame'][0]
        self.assertEqual((path, entry_at, data, packed), (self.path, self.at[0], self.hud, True))
        self.assertEqual(found['fe_permanent'][0][1:], (self.at[2], self.permanent, False))

    def test_a_member_another_override_replaced_is_read_from_its_patch(self):
        prompts = self.hud + b'the prompts\' buttons'
        base = self.root / 'prompts.patch'
        pm.write_archive_patch(self.path, base, None, [(self.at[0], rz(prompts)), (self.at[3], b'y' * 50)])
        found = pm.archive_packages([self.path], {'art.rcf': base})
        self.assertEqual(found['fe_ingame'][0][2], prompts)
        # ... and replaced again, that override's copy is left out: one entry, one copy
        mod = prompts + b' and the mod\'s pictures'
        target = self.root / 'menu.patch'
        pm.write_archive_patch(self.path, target, base, [(self.at[0], rz(mod))])
        regions, _ = pm.read_patch(target, self.path.stat().st_size)
        self.assertEqual(len(regions), 4)                                      # two members, an entry and its bytes each
        self.assertEqual(len([r for r in regions if r[0] == self.at[0] + 4]), 1)
        entries, read = pm.archive_view(self.path, target)
        by_entry = {at: (offset, length) for at, _, offset, length in entries}
        self.assertEqual(zlib.decompress(read(*by_entry[self.at[0]])[16:]), mod)
        self.assertEqual(read(*by_entry[self.at[3]]), b'y' * 50)                # the base's other member stays
        self.assertEqual(read(*by_entry[self.at[2]]), self.permanent)           # an untouched one from the archive
        self.assertNotIn(rz(prompts), target.read_bytes())

    def test_every_movie_is_listed_for_the_mods_marks(self):
        movie = b'GFX\x08' + struct.pack('<I', 64) + b'\0' * 56
        at = archive(self.path, [movie, b'x' * 100])
        self.assertEqual(pm.archive_movies([self.path]), {})
        self.assertEqual(pm.archive_movies([self.path], others=True), {f'@art.rcf:{at[0]}': [(self.path, at[0], movie, False)]})


if __name__ == '__main__':
    unittest.main()
