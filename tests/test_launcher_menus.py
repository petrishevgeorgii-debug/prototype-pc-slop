#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The launcher's game-style menus: the profile, the settings they add and the soundtrack's list."""
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'launcher'))
sys.path.insert(0, str(ROOT / 'scripts'))
import prototype_launcher as L  # noqa: E402
import prototype_web as W  # noqa: E402
import launcher_audio  # noqa: E402
import proto_nis_alex  # noqa: E402


class MenusTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.patches = [mock.patch.object(L, 'PORT_DIR', root), mock.patch.object(L, 'LOG_FILE', root / 'last_run.log'),
                        mock.patch.object(L, 'CONFIG_DIR', root / 'cfg'), mock.patch.object(L, 'CONFIG_FILE', root / 'cfg' / 'l.json'),
                        mock.patch.object(threading.Thread, 'start', lambda self: None)]
        for p in self.patches:
            p.start()
        self.backend = W.Backend(L)
        self.root = root

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_the_state_has_the_player_and_the_new_settings(self):
        s = self.backend.state()
        self.assertEqual(s['profile']['name'], '')
        self.assertEqual(s['profile']['avatar'], '')
        for key in ('menu_track', 'music_volume', 'ui_sounds', 'player_name', 'splash'):
            self.assertIn(key, s['values'])
        self.assertTrue(s['values']['splash'])
        self.assertEqual(s['sounds'], '')

    def test_the_name_is_trimmed_to_sixteen_characters(self):
        self.backend.do_set('player_name', '  Алекс   Мерсер — Зевс и Blacklight  ')
        self.assertEqual(self.backend.state()['profile']['name'], 'Алекс Мерсер — З')
        self.backend.do_set('splash', False)
        self.assertFalse(self.backend.state()['values']['splash'])

    def test_a_picture_becomes_a_square_avatar(self):
        from PIL import Image
        art = self.backend.art_dir / 'p1'
        art.mkdir(parents=True)
        Image.new('RGB', (384, 216), (200, 20, 20)).save(art / 'e01m01.bmp')
        s = self.backend.do_avatar(picture='p1/e01m01.bmp')
        avatar = Path(s['profile']['avatar'])
        self.assertTrue(avatar.is_file())
        with Image.open(avatar) as image:
            self.assertEqual(image.size, (256, 256))
        outside = self.root / 'elsewhere.bmp'
        Image.new('RGB', (10, 10)).save(outside)
        with self.assertRaises(ValueError):
            self.backend.do_avatar(picture='../../elsewhere.bmp')
        # A file the player chose replaces it (one avatar at a time).
        s = self.backend.do_avatar(path=str(outside))
        self.assertEqual(len(list((self.root / 'user' / 'profile').glob('avatar_*.bmp'))), 1)

    def test_the_soundtrack_is_named_after_the_missions(self):
        game = self.root / 'game'
        files = game / 'p1' / 'audio' / 'english' / 'AudioFile'
        files.mkdir(parents=True)
        (game / 'p1' / 'audio' / 'front_end_sounds.p3d').write_bytes(b'P3D')
        for name in ('e01m01_ambient', 'e01m01_combat2', 'e02m03_fr_suspense_intro', 'e05m01_scripted_03', 'notmusic'):
            (files / f'{name}.p3d').write_bytes(b'P3D')
        tracks = launcher_audio.soundtrack(game, {'e01m01': 'ПАМЯТЬ В СМЕРТИ'})
        by_id = {t['id']: t for t in tracks}
        self.assertEqual(tracks[0]['id'], 'front_end_surround')
        self.assertEqual(by_id['e01m01_ambient']['title'], 'ПАМЯТЬ В СМЕРТИ — спокойствие')
        self.assertEqual(by_id['e01m01_combat2']['group'], 'combat')
        self.assertEqual(by_id['e01m01_combat2']['title'], 'ПАМЯТЬ В СМЕРТИ — бой 2')
        self.assertEqual(by_id['e02m03_fr_suspense_intro']['title'], 'E02M03 — напряжение, вступление, свободная игра')
        self.assertEqual(by_id['e05m01_scripted_03']['group'], 'story')
        self.assertNotIn('notmusic', by_id)


class NisAlexTest(unittest.TestCase):
    def test_face_joints_go_to_their_nearest_parent_in_play(self):
        nis = [('Root', 0), ('Head', 0), ('Jaw', 1), ('Bottom_Lip', 2), ('Cheek_R', 1), ('tongue_base', 2), ('tongue', 5)]
        play = [('Root', 0), ('Neck', 0), ('Head', 1), ('Jaw', 2)]
        m = proto_nis_alex.joint_map(nis, play)
        self.assertEqual(m, {0: 0, 1: 2, 2: 3, 3: 3, 4: 2, 5: 3, 6: 3})

    def test_strings_are_padded_to_four(self):
        self.assertEqual(proto_nis_alex.pstr('alex_headShape'), b'\x10alex_headShape\0\0')
        self.assertEqual(proto_nis_alex.pstr('Head_SG1'), b'\x08Head_SG1')
        data = b'\x08Head_SG1rest'
        new, delta = proto_nis_alex.replace_pstring(data, 0, 'nisx_head')
        self.assertEqual(new, b'\x0cnisx_head\0\0\0rest')
        self.assertEqual(delta, 4)


if __name__ == '__main__':
    unittest.main()
