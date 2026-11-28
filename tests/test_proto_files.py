#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The game's files, loose or in archives (scripts/proto_files.py): the archives' name hash, a
file read by its path from either kind of dump under the other overrides, the overrides written
for either; and the main menu's films for a game in archives (scripts/proto_films.py: Bink films
joined without their sound). The games and films here are made up."""
from pathlib import Path
import random
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import proto_files as pf  # noqa: E402
import proto_films  # noqa: E402
import proto_menu as pm  # noqa: E402


def archive(path, files, form=pf.FORMS[0]):
    """An archive of {path under p1: bytes}, its directory sorted by the names' hashes."""
    body, entries = bytearray(), []
    for name, data in files.items():
        entries.append((pf.name_hash(pf.spelled(name, form)), 0x800 + len(body), len(data)))
        body += data + b'\0' * (-len(data) % 0x800)
    entries.sort()
    head = bytearray(pm.RCF_MAGIC.ljust(0x800, b'\0'))
    head[0x20:0x24] = bytes((2, 1, 0, 1))
    table = b''.join(struct.pack('<III', *e) for e in entries)
    struct.pack_into('<II', head, 0x24, 0x800 + len(body), len(table))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(head) + bytes(body) + table)


def film(frames, tracks=2, width=1280, height=576, seed=1):
    """A Bink 1 film as far as its container goes: `frames` pictures of random bytes, each after
    a packet of each sound track; the first a key frame."""
    rnd = random.Random(seed)
    pictures = [bytes(rnd.randrange(256) for _ in range(rnd.randrange(8, 40) * 2)) for _ in range(frames)]
    packets = [[bytes(rnd.randrange(256) for _ in range(rnd.randrange(0, 6) * 2)) for _ in range(tracks)] for _ in range(frames)]   # (even: bit 0 of a place marks a key frame)
    bodies = [b''.join(struct.pack('<I', len(p)) + p for p in packets[i]) + pictures[i] for i in range(frames)]
    at = 44 + 12 * tracks + 4 * (frames + 1)
    table = []
    for i, body in enumerate(bodies):
        table.append(at | (i == 0))
        at += len(body)
    head = b'BIKi' + struct.pack('<10I', at - 8, frames, max(map(len, bodies)), frames, width, height, 2997, 100, 0, tracks)
    return head + b'\0' * (12 * tracks) + struct.pack(f'<{frames + 1}I', *table, at) + b''.join(bodies), pictures


FILES = {'art/hud/fe_ingame.p3d.rz': pf.rz(b'the HUD package'), 'art/hud/fe_pause.p3d.rz': pf.rz(b'the pause package'),
         'art/hud/protohud.gfx': b'GFX the HUD movie', 'art/alex/alex.p3d.rz': pf.rz(b'Alex'),
         'art/hud/Extra.gfx': b'GFX another'}


class NameTests(unittest.TestCase):
    def test_the_hash_is_the_games(self):
        self.assertEqual(pf.name_hash('a'), 0x61)
        self.assertEqual(pf.name_hash('A'), 0x61)                      # 0x20 added below 'a': capitals lowered
        self.assertEqual(pf.name_hash('\\a'), 0x61)                    # a leading backslash skipped
        self.assertEqual(pf.name_hash('ab'), 0x61 * 31 + 0x62)
        self.assertEqual(pf.name_hash('0'), 0x50)                      # ... and every other byte below 'a' moved too
        self.assertEqual(pf.name_hash('a\\b'), (0x61 * 31 + 0x7c) * 31 + 0x62)
        self.assertEqual(pf.name_hash('Art\\HUD\\x.GFX'), pf.name_hash('art\\hud\\x.gfx'))
        self.assertLess(pf.name_hash('z' * 40), 1 << 32)
        self.assertEqual(pf.spelled('art/hud/x.gfx', ('p1\\', '\\')), 'p1\\art\\hud\\x.gfx')


class GameTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)

    def tearDown(self):
        self.dir.cleanup()

    def loose_game(self):
        game = self.root / 'loose'
        for name, data in FILES.items():
            (game / 'p1' / name).parent.mkdir(parents=True, exist_ok=True)
            (game / 'p1' / name).write_bytes(data)
        return game

    def archive_game(self, form=pf.FORMS[0]):
        game = self.root / 'packed'
        archive(game / 'p1' / 'art.rcf', FILES, form)
        return game

    def test_a_file_reads_the_same_from_either_dump(self):
        for game in (pf.Game(self.loose_game()), pf.Game(self.archive_game()), pf.Game(self.archive_game(('p1/', '/')))):
            for name, data in FILES.items():
                self.assertEqual(game.read(name), data, name)
                self.assertEqual(game.read(name.upper()), data if game.archives else game.read(name.upper()))
            self.assertIsNone(game.read('art/hud/nothing.gfx'))
            self.assertEqual(game.read('art/hud/protohud.gfx', 3), b'GFX')
            self.assertEqual(game.numbered('art/hud/fe_%s.p3d.rz', ('ingame', 'none', 'pause')),
                             ['art/hud/fe_ingame.p3d.rz', 'art/hud/fe_pause.p3d.rz'])

    def test_the_archives_spelling_is_found_not_guessed(self):
        said = []
        game = pf.Game(self.archive_game(('p1\\', '\\')), log=said.append)
        self.assertEqual(game.name_form(), ('p1\\', '\\'))
        self.assertIn("'p1\\\\art\\\\hud\\\\name'", said[0])
        # names spelled in no known way: nothing is found by name, and that is said
        other = self.root / 'odd'
        archive(other / 'p1' / 'art.rcf', FILES, ('disc:\\', '\\'))
        said = []
        game = pf.Game(other, log=said.append)
        self.assertIsNone(game.name_form())
        self.assertEqual(game.archived('art/hud/protohud.gfx'), [])
        self.assertIn('could not be found by name', said[0])

    def test_overrides_are_files_for_a_loose_dump_and_a_patch_for_archives(self):
        for make in (self.loose_game, self.archive_game):
            game_dir = make()
            first = self.root / f'{game_dir.name}-first'
            game = pf.Game(game_dir)
            out = pf.Overrides(game, first)
            self.assertTrue(out.put('art/hud/protohud.gfx', b'GFX the first mod'))
            self.assertTrue(out.put('art/hud/Extra.gfx', b'GFX the first mod\'s other'))
            self.assertFalse(out.put('art/hud/nothing.gfx', b'x'))
            out.add('movies/a.list', b'a list of the port\'s')
            self.assertEqual(out.finish(), 3)
            self.assertEqual((first / 'p1' / 'movies' / 'a.list').read_bytes(), b'a list of the port\'s')
            self.assertEqual((first / 'p1' / 'art.rcf.patch').is_file(), bool(game.archives))
            # a second root, read first by the runtime: it sees the first's change, changes one
            # file again, and what the game then reads has both roots' changes
            second = self.root / f'{game_dir.name}-second'
            under = pf.Game(game_dir, [first])
            self.assertEqual(under.read('art/hud/protohud.gfx'), b'GFX the first mod')
            out = pf.Overrides(under, second)
            out.put('art/hud/protohud.gfx', under.read('art/hud/protohud.gfx') + b' and the second')
            out.finish()
            seen = pf.Game(game_dir, [second, first])
            self.assertEqual(seen.read('art/hud/protohud.gfx'), b'GFX the first mod and the second')
            self.assertEqual(seen.read('art/hud/Extra.gfx'), b'GFX the first mod\'s other')
            self.assertEqual(seen.read('art/alex/alex.p3d.rz'), FILES['art/alex/alex.p3d.rz'])
            if game.archives:       # one patch is read an archive: the second's has the first's other member
                regions, _ = pm.read_patch(second / 'p1' / 'art.rcf.patch', (game_dir / 'p1' / 'art.rcf').stat().st_size)
                self.assertEqual(len(regions), 4)
            # ... and a later run that makes less leaves nothing of the earlier one behind
            out = pf.Overrides(under, second)
            out.finish()
            self.assertFalse(list((second / 'p1').rglob('*.*')))


class FilmTests(unittest.TestCase):
    def test_films_join_into_one_without_their_sound(self):
        (a, a_pictures), (b, b_pictures) = film(5, seed=1), film(3, seed=2)
        joined = proto_films.join_silent([a, b])
        self.assertEqual(proto_films.bink(joined[:44]), (8, 1280, 576, (2997, 100), 0, 0))
        self.assertEqual(struct.unpack_from('<I', joined, 4)[0], len(joined) - 8)
        head, frames = proto_films.silent(joined)
        self.assertEqual([bytes(p) for _, p in frames], a_pictures + b_pictures)
        self.assertEqual([key for key, _ in frames], [1, 0, 0, 0, 0, 1, 0, 0])     # each film starts on a key frame
        self.assertEqual(struct.unpack_from('<I', joined, 12)[0], max(map(len, a_pictures + b_pictures)))
        with self.assertRaises(ValueError):
            proto_films.join_silent([a, film(3, height=720)[0]])
        with self.assertRaises(ValueError):
            proto_films.silent(b'KB2i' + a[4:])

    def test_a_game_in_archives_gets_the_films_as_a_patch_of_the_ambient_films_archive(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            memories = {f'movies/woi/woi_node_{n:03d}.bik': film(4, seed=n)[0] + b'\0' * (1 << 20) for n in (7, 12, 300)}
            ambient = film(6, tracks=0, height=720, seed=99)[0]
            archive(root / 'game' / 'p1' / 'art.rcf', FILES)
            archive(root / 'game' / 'p1' / 'movies.rcf', {'movies/fe_ambientMovie_1.bik': ambient})
            archive(root / 'game' / 'p1' / 'woi.rcf', memories)
            said = []
            out = proto_films.generate(root / 'game', root / 'films', log=said.append)
            self.assertEqual(out, str(root / 'films'))
            self.assertFalse(proto_films.list_path(out).is_file())
            self.assertIn('3 of 3 this start', said[-1])
            seen = pf.Game(root / 'game', [root / 'films']).read('movies/fe_ambientMovie_1.bik')
            self.assertEqual(proto_films.bink(seen[:44]), (12, 1280, 576, (2997, 100), 0, 0))
            self.assertEqual(pf.Game(root / 'game', [root / 'films']).read('art/hud/protohud.gfx'), FILES['art/hud/protohud.gfx'])
            # no memories: the game's own film stays, and an earlier patch goes
            (root / 'game' / 'p1' / 'woi.rcf').unlink()
            self.assertIsNone(proto_films.generate(root / 'game', root / 'films', log=said.append))
            self.assertFalse((root / 'films' / 'p1' / 'movies.rcf.patch').is_file())


if __name__ == '__main__':
    unittest.main()
