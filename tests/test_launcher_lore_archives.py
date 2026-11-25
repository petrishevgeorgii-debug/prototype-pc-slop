#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The archive's texts, tips and films (scripts/launcher_lore.py) from both kinds of dump: loose
files (p1/art/hud, p1/movies/woi) and dumps that keep p1 in Radical's archives (p1/*.rcf). The
game files here are made up: a text bible, subtitle packages and Bink headers of our own."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import launcher_lore  # noqa: E402
import proto_archive  # noqa: E402
import proto_prompts  # noqa: E402


def pstr(s):
    b = s.encode('latin-1') + b'\0'
    return bytes([len(b)]) + b


def bible(name, strings):
    keys = list(strings)
    text, starts = b'', []
    for k in keys:
        starts.append(len(text))
        text += strings[k].encode('utf-8') + b'\0'
    data_body = pstr(name) + struct.pack('<II', 0, len(text)) + text
    data = struct.pack('<III', proto_prompts.TEXT_DATA, 12 + len(data_body), 12 + len(data_body)) + data_body
    body = pstr(name) + struct.pack('<II', 0, len(keys)) + b''.join(pstr(k) for k in keys) + struct.pack(f'<{len(keys)}I', *starts)
    return struct.pack('<III', proto_prompts.TEXT_BIBLE, 12 + len(body), 12 + len(body) + len(data)) + body + data


def package(*chunks):
    payload = b''.join(chunks)
    return b'P3D\xff' + struct.pack('<II', 12, 12 + len(payload)) + payload


def subtitles(key, lines, seconds):
    meta = b''.join(struct.pack('<I', len(f'{key}_{i + 1:03d}')) + f'{key}_{i + 1:03d}'.encode() + struct.pack('<ff', i * 2.0, i * 2.0 + 1.5)
                    for i in range(len(lines)))
    meta = b'META' + struct.pack('<I', len(lines)) + meta
    tail = struct.pack('<III', 0x7f00000, 12, 12 + len(meta)) + meta
    return package(bible('english', {f'{key}_{i + 1:03d}': t for i, t in enumerate(lines)}),
                   bible('french', {f'{key}_{i + 1:03d}': 'fr' for i in range(len(lines))}), tail)


def bink(seconds, size=4096):
    head = b'BIKi' + struct.pack('<IIIIIIII', size - 8, int(seconds * 30), 100, int(seconds * 30), 640, 360, 30, 1)
    return head + b'\0' * (size - len(head))


def rz(data):
    return b'RZ\0\0' + struct.pack('<III', 0, len(data), 0) + zlib.compress(data)


TEXT = {'YES': 'YES', 'loading_hint_2': 'Second tip', 'loading_hint_1': 'First tip', 'WOI_EC1': 'DAY 1',
        'WOI_EC_FINISHED_1': 'DAY 3:\nINFECTED 12%', 'WOI_NODE_1': 'Target One', 'WOI_NODE_3': 'Target Three',
        '1_2_MISSION_NAME': 'A MISSION', 'Unlock_P1_Name': 'Claws', 'Unlock_P1_Desc': 'Sharp.'}


def write_rcf(path, members):
    """An archive as the PS4 package has them: the magic, the directory's offset and length at
    0x24, entries of {hash, offset, length}; the members after it in the given order."""
    head = bytearray(0x800)
    head[:23] = proto_archive.proto_prompts.RCF_MAGIC
    body, entries, at = b'', [], 0x800 + 12 * len(members)
    for i, m in enumerate(members):
        entries.append(struct.pack('<III', 0x1000 + i, at + len(body), len(m)))
        body += m
    struct.pack_into('<II', head, 0x24, 0x800, 12 * len(members))
    path.write_bytes(bytes(head) + b''.join(entries) + body)


class LoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.game = self.root / 'game'
        self.out = self.root / 'out'

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, lore, film_kind):
        self.assertEqual(lore['hints'], ['First tip', 'Second tip'])
        self.assertEqual([n['name'] for n in lore['woi']], ['Target One', 'Target Three'])
        self.assertEqual(lore['woi'][0]['memory'], ['He ran', 'He hid'])
        self.assertEqual(lore['woi'][0]['memoryTimes'], [[0.0, 1.5], [2.0, 3.5]])
        self.assertEqual(lore['woi'][0]['video'], 'woi_node_001')
        self.assertEqual(lore['woi'][1]['video'], '')  # its film is missing
        self.assertEqual(lore['days'][0]['video'], 'woi_ec1')
        self.assertEqual(lore['days'][0]['story'], ['It began'])
        self.assertEqual(lore['powers'][0]['name'], 'Claws')
        self.assertTrue(lore['bestiary'])
        self.assertEqual(set(lore['films']), {'woi_node_001', 'woi_ec1'})
        self.assertTrue(all(film_kind(s) for s in lore['films'].values()))
        self.assertGreaterEqual(len(lore['wallFilms']), 2)
        self.assertEqual(lore['problems'], [])

    def test_loose_files(self):
        hud = self.game / 'p1' / 'art' / 'hud'
        woi = self.game / 'p1' / 'movies' / 'woi'
        hud.mkdir(parents=True)
        woi.mkdir(parents=True)
        (hud / 'textbible_english.p3d.rz').write_bytes(rz(package(bible('english', TEXT))))
        (woi / 'woi_node_001.p3d').write_bytes(subtitles('woi001', ['He ran', 'He hid'], 4))
        (woi / 'woi_node_001.bik').write_bytes(bink(5))
        (woi / 'woi_node_003.p3d').write_bytes(subtitles('woi003', ['Alone'], 2))
        (woi / 'woi_ec1.p3d').write_bytes(subtitles('woiec1', ['It began'], 2))
        (woi / 'woi_ec1.bik').write_bytes(bink(3))
        self.check(launcher_lore.generate(self.game, self.out, log=lambda *_: None), lambda s: Path(s).is_file())

    def test_front_end_text_bible_alone(self):
        hud = self.game / 'p1' / 'art' / 'hud'
        hud.mkdir(parents=True)
        (hud / 'fe_textbible.p3d.rz').write_bytes(rz(package(bible('english', TEXT), bible('french', dict(TEXT, YES='OUI')))))
        lore = launcher_lore.generate(self.game, self.out, log=lambda *_: None)
        self.assertEqual(lore['hints'], ['First tip', 'Second tip'])
        self.assertEqual(lore['source'], 'fe_textbible.p3d.rz')

    def test_archive_dump(self):
        p1 = self.game / 'p1'
        p1.mkdir(parents=True)
        # art.rcf: a French text bible first, then the front end's (every language, the dump's own first).
        write_rcf(p1 / 'art.rcf', [rz(package(bible('french', dict(TEXT, YES='OUI', loading_hint_1='Astuce')))),
                                   b'\0' * 64, rz(package(bible('english', TEXT), bible('french', dict(TEXT, YES='OUI'))))])
        # The films: each film next to its subtitles, in the names' order.
        write_rcf(p1 / '00woi_ep4_9.rcf', [bink(3), subtitles('woiec1', ['It began'], 2),
                                           bink(5), subtitles('woi001', ['He ran', 'He hid'], 4),
                                           subtitles('woi003', ['Alone'], 2), bink(60)])
        lore = launcher_lore.generate(self.game, self.out, log=lambda *_: None)
        self.check(lore, lambda s: s.count('|') == 2 and Path(s.split('|')[0]).is_file())
        self.assertTrue(lore['source'].startswith('art.rcf@'))
        path, offset, length = lore['films']['woi_node_001'].split('|')
        with open(path, 'rb') as f:
            f.seek(int(offset))
            self.assertEqual(f.read(int(length))[:4], b'BIKi')
        self.assertEqual(len(lore['wallFilms']), 3)

    def test_the_pictures_page_reads_an_archive_dump_too(self):
        import launcher_art
        p1 = self.game / 'p1'
        p1.mkdir(parents=True)
        write_rcf(p1 / 'art.rcf', [rz(package(bible('english', dict(TEXT, META_DISTRICT_1='Midtown'))))])
        art = launcher_art.generate(self.game, self.out, log=lambda *_: None)
        self.assertEqual(art['districts'], ['Midtown'])
        self.assertEqual(art['menu'], [])

    def test_a_broken_part_leaves_the_rest(self):
        hud = self.game / 'p1' / 'art' / 'hud'
        hud.mkdir(parents=True)
        (hud / 'textbible_english.p3d.rz').write_bytes(rz(package(bible('english', dict(TEXT, Unlock_P1_Name='')))))
        woi = self.game / 'p1' / 'movies' / 'woi'
        woi.mkdir(parents=True)
        (woi / 'woi_node_001.p3d').write_bytes(b'P3D\xff' + b'\xff' * 40)  # damaged
        lore = launcher_lore.generate(self.game, self.out, log=lambda *_: None)
        self.assertEqual(lore['hints'], ['First tip', 'Second tip'])
        self.assertEqual(lore['woi'][0]['memory'], [])

    def test_every_enemy_has_its_words_and_a_picture(self):
        import launcher_art
        lore = launcher_lore.generate(self.game, self.out, log=lambda *_: None)
        ids = [b['id'] for b in lore['bestiary']]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(ids), set(launcher_art.BEAST_PICTURES))
        for b in lore['bestiary']:
            for key in ('name', 'nameEn', 'note', 'noteEn', 'tactic', 'tacticEn', 'where', 'whereEn'):
                self.assertTrue(b[key], f'{b["id"]}: {key}')
            self.assertEqual(len(b['traits']), len(b['traitsEn']))
            self.assertTrue(1 <= b['danger'] <= 5)


def sound_bank(name, extra=b''):
    n = name.encode() + b'\0'
    body = b'AudioFile\0' + struct.pack('<II', 2, len(n)) + n + extra + b'\0' * 64
    return b'P3D\xff' + struct.pack('<II', 12, 32 + len(body)) + struct.pack('<III', 0xFE000000, 0, 20 + len(body)) + b'\0' * 8 + body


class SoundTest(unittest.TestCase):
    def test_a_mixed_dump_has_its_music_from_the_archives(self):
        import launcher_audio
        with tempfile.TemporaryDirectory() as tmp:
            game = Path(tmp) / 'game'
            (game / 'p1' / 'audio').mkdir(parents=True)
            (game / 'p1' / 'audio' / 'boot_strap.p3d').write_bytes(sound_bank('air_brake', b'ui_fe_ht_tab'))  # loose, as some dumps keep it
            write_rcf(game / 'p1' / 'audio_play_go.rcf', [sound_bank('e01m02_combat'), sound_bank('air_brake'), sound_bank('front_end_surround'),
                                                           sound_bank('pause_menu_music'), sound_bank('e01m02_theme')])
            tracks = {t['id']: t['bank'] for t in launcher_audio.soundtrack(game)}
            self.assertEqual(tracks['front_end_surround'], 'rcf:front_end_sounds')
            self.assertEqual(tracks['pause_menu_music'], 'rcf:pause_menu_music')
            self.assertEqual(tracks['e01m02_combat'], 'rcf:e01m02_combat')
            self.assertIn('e01m02_theme', tracks)
            f = launcher_audio.bank_file(game, 'rcf:e01m02_combat', Path(tmp) / 'cache')
            self.assertEqual(f.read_bytes(), sound_bank('e01m02_combat'))
            self.assertNotIn('air_brake', launcher_audio.archive_banks(game))  # an air_brake bank without the menu sounds is not boot_strap


if __name__ == '__main__':
    unittest.main()
