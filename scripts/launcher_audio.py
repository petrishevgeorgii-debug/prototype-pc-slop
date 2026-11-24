#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""PROTOTYPE's sounds for the launcher, from the player's own game files (nothing ships).

  * the menus' sounds (p1/audio/boot_strap.p3d: ui_fe_ht_tab when the tabs change, ui_fe_ht_nav
    moving between items, ui_fe_ht_select, ui_fe_ht_back, ui_fe_ht_slider, and the main menu's);
  * the soundtrack: the main menu's music (front_end_sounds.p3d), the pause menu's, the credits,
    each story mission's ambient, combat and suspense music and its themes
    (p1/audio/english/AudioFile/*.p3d), named after the missions in the game's language.

The tracks are MP3 inside the banks; theorder-probe --extract-audio (src/runtime_music.c) writes
them as WAVs into the launcher's cache, a track when it is first played.

Dumps straight from the PS4 package keep p1 in archives (p1/audio.rcf, audio_play_go.rcf...): a
bank there is known by its first sound's name (a bank of one track is named after it; boot_strap
starts with air_brake and holds ui_fe_ht_*, front_end_sounds starts with front_end_surround), and
is copied out of its archive into the launcher's cache when a track of it is wanted ("rcf:<name>").
"""
import os
from pathlib import Path
import re
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

UI_SOUNDS = ['ui_fe_ht_tab', 'ui_fe_ht_nav', 'ui_fe_ht_select', 'ui_fe_ht_back', 'ui_fe_ht_slider',
             'ui_fe_main_nav', 'ui_fe_main_select', 'ui_fe_main_back']
AUDIO = Path('p1') / 'audio'
FILES = AUDIO / 'english' / 'AudioFile'
MENU_TRACK = 'front_end_surround'

# Tracks of the menus and the end, in order: id -> (bank under p1/audio, Russian, English).
SPECIAL = {
    'front_end_surround': ('front_end_sounds.p3d', 'Главное меню', 'Main menu'),
    'frontend_drone': ('front_end_sounds.p3d', 'Главное меню: гул', 'Main menu: drone'),
    'pause_menu_music': ('english/AudioFile/pause_menu_music.p3d', 'Меню паузы', 'Pause menu'),
    'ui_fe_woi_bg_quad_loop': ('english/AudioFile/ui_fe_woi_bg_quad_loop.p3d', 'Цепь событий', 'Web of Intrigue'),
    'credits': ('english/AudioFile/credits.p3d', 'Титры', 'Credits'),
}
# What a mission's track is: suffix -> (group, Russian, English).
KINDS = [
    ('ambient_sting', 'story', 'акцент', 'sting'), ('ambient', 'ambient', 'спокойствие', 'ambient'),
    ('combat', 'combat', 'бой', 'combat'), ('suspense_intro', 'suspense', 'напряжение, вступление', 'suspense, intro'),
    ('suspense', 'suspense', 'напряжение', 'suspense'), ('theme', 'story', 'тема', 'theme'), ('main', 'story', 'главная тема', 'main theme'),
    ('complete_long', 'story', 'финал', 'finale'), ('scripted', 'story', 'сцена', 'scene'),
]
TRACK = re.compile(r'(e\d\dm\d\d)_(fr_)?([a-z_]+?)(\d*)$')
GROUPS = ['menu', 'ambient', 'combat', 'suspense', 'story']


AUDIO_BANK = 0xFE000000  # a sound bank's first chunk
FIRST = {'boot_strap': 'air_brake', 'front_end_sounds': 'front_end_surround'}  # multi-sound banks: their first sound
_BANKS = {}


def archive_banks(game):
    """{first sound's name: proto_archive.Member} of the sound banks in p1/*.rcf."""
    import proto_archive
    key = tuple((str(p), p.stat().st_size) for p in proto_archive.archives(game))
    if key in _BANKS:
        return _BANKS[key]
    found = {}
    for m in proto_archive.members(game):
        if m.kind != 'p3d' or m.chunk != AUDIO_BANK:
            continue
        head = m.read(160)
        at = head.find(b'AudioFile\0')
        if at < 0 or at + 18 > len(head):
            continue
        n = struct.unpack_from('<I', head, at + 14)[0]
        name = head[at + 18:at + 18 + n].split(b'\0')[0].decode('latin-1', 'replace')
        if name == 'air_brake' and b'ui_fe_ht_tab' not in m.read():  # boot_strap starts so; others may too
            continue
        if name and name not in found:
            found[name] = m
    _BANKS.clear()
    _BANKS[key] = found
    return found


def _archived(game):
    """True for a dump without loose sound banks that has archives."""
    import proto_archive
    return not (Path(game) / AUDIO / 'boot_strap.p3d').is_file() and bool(proto_archive.archives(game))


def bank_file(game, bank, cache):
    """The file of a bank: the loose one, or for "rcf:<name>" its copy out of the archive (made once)."""
    if not str(bank).startswith('rcf:'):
        return Path(game) / bank
    name = str(bank)[4:]
    m = archive_banks(game).get(FIRST.get(name, name))
    if not m:
        return None
    target, stamp = Path(cache) / f'{name}.p3d', Path(cache) / f'{name}.src'
    source = f'{m.archive}|{m.offset}|{m.length}'
    try:
        if target.is_file() and stamp.read_text(encoding='utf-8') == source:
            return target
    except OSError:
        pass
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(m.read())
    stamp.write_text(source, encoding='utf-8')
    return target


def soundtrack(game, missions=None):
    """[{id, bank, title, titleEn, group}] of the game's music, the menus first."""
    game, missions = Path(game), missions or {}
    out = []
    archived = _archived(game)
    names = []
    if archived:
        try:
            banks = archive_banks(game)
        except OSError:
            banks = {}
        for ident, (bank, ru, en) in SPECIAL.items():
            first = 'front_end_surround' if bank == 'front_end_sounds.p3d' else ident
            if first in banks:
                out.append({'id': ident, 'bank': 'rcf:' + ('front_end_sounds' if bank == 'front_end_sounds.p3d' else ident),
                            'title': ru, 'titleEn': en, 'group': 'menu'})
        names = sorted(n for n in banks if re.fullmatch(r'e\d\dm\d\d_[a-z_0-9]+', n))
    else:
        for ident, (bank, ru, en) in SPECIAL.items():
            if (game / AUDIO / bank).is_file():
                out.append({'id': ident, 'bank': str(AUDIO / bank), 'title': ru, 'titleEn': en, 'group': 'menu'})
        try:
            names = sorted(p.stem for p in (game / FILES).glob('e??m??_*.p3d'))
        except OSError:
            names = []
    for name in names:
        m = TRACK.fullmatch(name)
        if not m:
            continue
        mission, free, kind, number = m.groups()
        found = next((k for k in KINDS if kind == k[0] or (k[0] == 'scripted' and kind.startswith('scripted'))), None)
        if not found:
            continue
        _, group, ru, en = found
        place = missions.get(mission) or mission.upper()
        ru_kind = ru + (', свободная игра' if free else '') + (f' {int(number)}' if number else '')
        en_kind = en + (', free roam' if free else '') + (f' {int(number)}' if number else '')
        out.append({'id': name, 'bank': ('rcf:' + name) if archived else str(FILES / f'{name}.p3d'), 'title': f'{place} — {ru_kind}',
                    'titleEn': f'{mission.upper()} — {en_kind}', 'mission': mission, 'group': group})
    return out


def _probe(port_dir, windows):
    exe = 'theorder-probe.exe' if windows else 'theorder-probe'
    return next((p for p in (Path(port_dir) / 'bin' / exe, Path(port_dir) / 'out' / exe) if p.is_file()), None)


def _env(probe, windows):
    env = dict(os.environ)
    if windows and not list(probe.parent.glob('avcodec-*.dll')):
        clang64 = Path(env.get('MSYS2_ROOT', r'C:\msys64')) / 'clang64' / 'bin'
        env['PATH'] = f'{clang64}{os.pathsep}{env.get("PATH", "")}'
    return env


def extract(game, port_dir, windows, bank, names, out_dir, flags=0, log=print):
    """Writes <out_dir>/<name>.wav for each name of the bank; True when they are there."""
    probe = _probe(port_dir, windows)
    out_dir = Path(out_dir)
    try:
        bank = bank_file(game, bank, out_dir.parent / 'banks')
    except OSError as error:
        log(f'launcher audio: {error}')
        bank = None
    if not probe or not bank or not bank.is_file():
        return False
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        r = subprocess.run([str(probe), '--extract-audio', str(bank), str(out_dir), *names], stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=180,
                           env=_env(probe, windows), creationflags=flags)
        if r.returncode:
            log(f'launcher audio: {r.stdout.strip()[-300:]}')
    except (OSError, subprocess.TimeoutExpired) as error:
        log(f'launcher audio: {error}')
    return all((out_dir / f'{n}.wav').is_file() for n in names)


def ui_sounds(game, port_dir, windows, art_dir, flags=0, log=print):
    """The menus' sounds in <art>/sounds (once per boot_strap.p3d)."""
    bank = Path(game) / AUDIO / 'boot_strap.p3d'
    out = Path(art_dir) / 'sounds'
    source = AUDIO / 'boot_strap.p3d'
    if not bank.is_file():
        if not _archived(game):
            return False
        m = archive_banks(game).get('air_brake')
        if not m:
            return False
        source, key = 'rcf:boot_strap', f'1 rcf {m.archive.name} {m.offset} {m.length}'
    else:
        key = f'1 {bank.stat().st_size} {int(bank.stat().st_mtime)}'
    stamp = out / 'stamp.txt'
    try:
        if stamp.read_text(encoding='ascii') == key and all((out / f'{n}.wav').is_file() for n in UI_SOUNDS):
            return True
    except OSError:
        pass
    ok = extract(game, port_dir, windows, source, UI_SOUNDS, out, flags, log)
    if ok:
        stamp.write_text(key, encoding='ascii')
    return ok


def track(game, port_dir, windows, art_dir, ident, flags=0, log=print):
    """A soundtrack track's WAV (made when first asked for), or None."""
    entry = next((t for t in soundtrack(game) if t['id'] == ident), None)
    if not entry:
        return None
    out = Path(art_dir) / 'music'
    wav = out / f'{ident}.wav'
    if wav.is_file() or extract(game, port_dir, windows, entry['bank'], [ident], out, flags, log):
        return str(wav)
    return None
