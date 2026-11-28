#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The 2008 mod's films in the main menu (scripts/proto_films.py): the list the runtime reads."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import proto_films  # noqa: E402


def game_folder(root, films=('woi_node_003.bik', 'WOI_node_001.bik', 'woi_node_010.bik'), ambient=True):
    movies = Path(root) / 'p1' / 'movies'
    (movies / 'woi').mkdir(parents=True)
    if ambient:
        (movies / 'fe_ambientMovie_1.bik').write_bytes(b'KB2i' + bytes(64))
    for name in films:
        (movies / 'woi' / name).write_bytes(b'BIKi' + bytes(proto_films.LEAST))
    (movies / 'woi' / 'woi_ec1.bik').write_bytes(b'BIKi' + bytes(proto_films.LEAST))     # an ending: not a memory
    (movies / 'woi' / 'woi_node_001.p3d').write_bytes(b'subtitles')
    (movies / 'woi' / 'woi_node_099.bik').write_bytes(b'BIKi')                            # a stub
    return Path(root)


class FilmsTests(unittest.TestCase):
    def test_the_list_names_the_memories_films_in_the_game_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            game = game_folder(Path(tmp) / 'game')
            out = Path(tmp) / 'films'
            notes = []
            root = proto_films.generate(game, out, log=notes.append)
            self.assertEqual(root, str(out))
            # where the runtime looks: the ambient film's path in lower case, .list
            target = out / 'p1' / 'movies' / 'fe_ambientmovie_1.bik.list'
            self.assertEqual(proto_films.list_path(out), target)
            lines = [line for line in target.read_text(encoding='utf-8').splitlines() if not line.startswith('#')]
            self.assertEqual(lines, ['/p1/movies/woi/WOI_node_001.bik', '/p1/movies/woi/woi_node_003.bik',
                                     '/p1/movies/woi/woi_node_010.bik'])
            for line in lines:      # each is a file of the game's, by its own name
                self.assertTrue((game / line.lstrip('/')).is_file())
            self.assertIn('3 of them', notes[-1])
            # nothing of the game's is copied: the list alone
            self.assertEqual([p.name for p in out.rglob('*') if p.is_file()], [target.name])
            self.assertLess(target.stat().st_size, 1000)
            # written again only when it changes
            stamp = target.stat().st_mtime_ns
            proto_films.generate(game, out, log=notes.append)
            self.assertEqual(target.stat().st_mtime_ns, stamp)

    def test_no_loose_films_no_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'films'
            for name, kwargs in (('none', dict(films=())), ('one', dict(films=('woi_node_001.bik',))),
                                 ('archive', dict(ambient=False))):
                game = game_folder(Path(tmp) / name, **kwargs)
                stale = proto_films.list_path(out)
                stale.parent.mkdir(parents=True, exist_ok=True)
                stale.write_text('/p1/movies/woi/old.bik\n', encoding='utf-8')
                self.assertIsNone(proto_films.generate(game, out, log=lambda m: None), name)
                self.assertFalse(stale.exists(), name)
            self.assertIsNone(proto_films.generate(Path(tmp) / 'nowhere', out, log=lambda m: None))


class RunTests(unittest.TestCase):
    """run.py: the films are an overrides folder of their own, and the runtime is told of lists."""

    def setUp(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        import run
        self.run = run

    def test_switched_on_the_list_joins_the_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            game = game_folder(Path(tmp) / 'game')
            out = Path(tmp) / 'out'
            menu = str(Path(tmp) / 'out' / 'menu')
            env = {'THEORDER_BETA_FILMS': '1', 'THEORDER_FILE_OVERRIDES': menu}
            derived = []
            self.run.prototype_films(env, game, out, derived)
            roots = env['THEORDER_FILE_OVERRIDES'].split(';')
            self.assertEqual(roots[0], menu)                       # the menus' files first, as before
            self.assertEqual(Path(roots[1]), (out / 'films').resolve())
            self.assertTrue(proto_films.list_path(roots[1]).is_file())
            self.assertEqual(env['THEORDER_FILE_LISTS'], '1')
            self.assertEqual(set(derived), {'THEORDER_FILE_OVERRIDES', 'THEORDER_FILE_LISTS'})

    def test_switched_off_or_no_films_nothing_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            game = game_folder(Path(tmp) / 'game')
            for env, folder in (({'THEORDER_BETA_FILMS': '0'}, game), ({}, game),
                                ({'THEORDER_BETA_FILMS': '1'}, Path(tmp) / 'nowhere')):
                before = dict(env)
                derived = []
                self.run.prototype_films(env, folder, Path(tmp) / 'out', derived)
                self.assertEqual(env, before)
                self.assertEqual(derived, [])


if __name__ == '__main__':
    unittest.main()
