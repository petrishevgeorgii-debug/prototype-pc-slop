#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Checks that the port's mods come out the same for a game kept in archives as for a loose one.

A development tool, for every change to a mod part: the players' dumps are of both kinds, and a
part made on a loose dump alone was found broken in an archive dump only in a player's game (b78).

    python tools/check_archives.py <loose game dir> [work dir]

It packs the loose game's files that the mods read (p1/art/hud, p1/art/alex, p1/movies) into
archives as the PS4 package's (p1/*.rcf: the game's own name hashes, the directory sorted by
them) in <work dir>/game, runs the mods' generators on both games as run.py does (the keyboard
prompts, the menus with the 2008 HUD, the films, the font), and compares what the game would then
read, file by file. The work folder holds copies of game files: it is for the machine the game is
on, and is never part of a build."""
from pathlib import Path
import shutil
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'launcher'), str(ROOT)]
import proto_controls  # noqa: E402
import proto_files  # noqa: E402
import proto_films  # noqa: E402
import proto_font  # noqa: E402
import proto_menu  # noqa: E402
import proto_prompts  # noqa: E402

PACKED = {'art.rcf': ('art/hud', 'art/alex'), 'movies.rcf': ('movies',), 'woi.rcf': ('movies/woi',)}


def pack(loose, target):
    """Archives of the loose game's files under `target`/p1; returns {path under p1: archive}."""
    p1 = Path(loose) / 'p1'
    where = {}
    (target / 'p1').mkdir(parents=True, exist_ok=True)
    for archive, folders in PACKED.items():
        files = sorted(f for folder in folders for f in (p1 / folder).iterdir() if f.is_file())
        body, entries = bytearray(), []
        for f in files:
            relative = f.relative_to(p1).as_posix()
            data = f.read_bytes()
            entries.append((proto_files.name_hash(proto_files.spelled(relative, proto_files.FORMS[0])), 0x800 + len(body), len(data)))
            body += data + b'\0' * (-len(data) % 0x800)
            where[relative] = archive
        entries.sort()                               # the game finds a member by a binary search
        head = bytearray(proto_menu.RCF_MAGIC.ljust(0x800, b'\0'))
        head[0x20:0x24] = bytes((2, 1, 0, 1))        # as the game checks them (12-byte entries, little endian)
        table = b''.join(struct.pack('<III', *e) for e in entries)
        struct.pack_into('<II', head, 0x24, 0x800 + len(body), len(table))
        struct.pack_into('<I', head, 0x38, len(entries))
        (target / 'p1' / archive).write_bytes(bytes(head) + bytes(body) + table)
    return where


# The mods' sets that are checked: the 2008 mod whole, and the alpha mod's HUD with its font.
SETS = {'the 2008 mod': dict(beta_hud=True), 'the alpha HUD': dict(alpha_hud=True)}


def mods(game, out, log, beta_hud=False, alpha_hud=False):
    """The mods' override roots for `game`, in the runtime's order (as run.py makes them)."""
    roots = []
    root = proto_prompts.generate(game, out / 'prompts', proto_controls.layout(''), log=log)
    if root:
        roots = [str(root)]
    # (with the 2008 mod its font is on too, as in the launcher: the pause list is fitted to it)
    if proto_menu.generate(game, out / 'menu', log=log, base_roots=roots, beta_hud=beta_hud, alpha_hud=alpha_hud,
                           beta_font=beta_hud):
        roots = [str(out / 'menu'), *roots]
    if beta_hud:
        if proto_films.generate(game, out / 'films', log=log, base_roots=roots):
            films = str(out / 'films')
            roots = [*roots, films] if proto_films.list_path(films).is_file() else [films, *roots]
        if proto_font.generate(game, out / 'font', base_roots=roots, log=log):
            roots = [str(out / 'font'), *roots]
    elif alpha_hud:     # (the alpha's font goes with its HUD, as in the launcher)
        if proto_font.generate(game, out / 'font', base_roots=roots, log=log, style='alpha'):
            roots = [str(out / 'font'), *roots]
    return roots


def unpacked(path, data):
    if path.endswith('.gfx'):
        return proto_menu.unpack(data)[0]
    return proto_files.unrz(data)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    loose = Path(sys.argv[1])
    work = Path(sys.argv[2]) if len(sys.argv) > 2 else Path('archive-check')
    shutil.rmtree(work, ignore_errors=True)
    where = pack(loose, work / 'game')
    print(f'{len(where)} files packed into {len(PACKED)} archives')
    failed = 0
    for label, switches in SETS.items():
        failed += check(loose, work, where, label, switches)
    return 1 if failed else 0


def check(loose, work, where, label, switches):
    """One set of the mods on both games; returns how many files differ."""
    print(f'=== {label}')
    tag = label.split()[-1]
    said = {'loose': [], 'archives': []}
    loose_roots = mods(loose, work / f'out-loose-{tag}', said['loose'].append, **switches)
    packed_roots = mods(work / 'game', work / f'out-archives-{tag}', said['archives'].append, **switches)
    for kind in said:
        print(f'--- the {kind} game\'s log')
        print('\n'.join('    ' + line for line in said[kind]))
    a = proto_files.Game(loose, loose_roots)
    b = proto_files.Game(work / 'game', packed_roots, log=print)
    same = changed = 0
    wrong = []
    for path in sorted(where):
        original = (loose / 'p1' / path).read_bytes()
        one, other = a.read(path), b.read(path)
        if path == proto_films.AMBIENT[3:] and other != original:
            # Loose: a list the runtime follows. Archives: a film joined at the start.
            info = proto_films.bink(other[:44])
            ok = bool(info) and info[5] == 0 and len(other) == struct.unpack_from('<I', other, 4)[0] + 8
            print(f'the ambient film in the archives: {info[0]} frames of {info[1]}x{info[2]}, no sound tracks' if ok
                  else 'the ambient film in the archives is not a film')
            changed += ok
            if not ok:
                wrong.append(path)
            continue
        if unpacked(path, one) == unpacked(path, other):
            same += 1
            changed += one != original
        else:
            wrong.append(path)
    print(f'{same} files read the same from both games, {changed} of them changed by the mods')
    for path in wrong:
        print(f'DIFFERENT: {path}')
    return len(wrong)



if __name__ == '__main__':
    sys.exit(main())
