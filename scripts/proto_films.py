#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The 2008 beta mod's films: the Web of Intrigue's memories as the main menu's background.

The main menu plays the game's ambient film behind its list (movies/fe_ambientMovie_1.bik, started
by the menu's own fe_PlayAmbientMovie and started again each time it ends). This writes a list of
the game's own Web of Intrigue films (movies/woi/woi_node_*.bik) beside nothing of the game's: the
runtime (src/runtime_file.c, THEORDER_FILE_LISTS) then opens another film of the list each time
the game opens its ambient one, shown without its sound tracks (the ambient film has none, and the
game's player crashes on a film with tracks there). No film is copied or changed; the list holds
only their paths in the player's game folder.

A dump that keeps the game in archives (p1/*.rcf) has no films to list: there the ambient film is a
member of an archive, and what the game reads for it is set by a patch of that archive
(scripts/proto_files.py). At each start a few of the memories' films are taken at random from their
archives, joined into one film without sound tracks (a Bink film is a table of frames; every
memory starts on a key frame) and put where the ambient film's entry then points. The patch is an
override of the port's, in the port's own folder; the archives are only read."""
from pathlib import Path
import random
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

AMBIENT = 'p1/movies/fe_ambientMovie_1.bik'     # the film the main menu plays
FILMS = 'p1/movies/woi'                         # the Web of Intrigue's
PREFIX, SUFFIX = 'woi_node_', '.bik'            # a memory's film (the endings' woi_ec* stay out)
LEAST = 1 << 20                                 # a whole film (not a stub)


def films(game):
    """The game-relative paths ('/p1/movies/woi/woi_node_101.bik') of the memories' films in a
    game folder, in order."""
    folder = Path(game) / FILMS
    if not folder.is_dir():
        return []
    out = []
    for path in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        name = path.name.lower()
        if name.startswith(PREFIX) and name.endswith(SUFFIX) and path.is_file() and path.stat().st_size >= LEAST:
            out.append(f'/{FILMS}/{path.name}')
    return out


AMBIENT_BYTES = 58061816    # the ambient film's size (CUSA06545 1.00): how it is told when names are not
JOINED = 3                  # how many memories a start's film is made of ...
JOINED_BYTES = 96 << 20     # ... as long as they come to no more than this


def bink(head):
    """(frames, width, height, (fps), flags, tracks) of a Bink 1 film's first 44 bytes, or None."""
    if len(head) < 44 or head[:3] != b'BIK' or not b'f' <= head[3:4] <= b'i':
        return None
    frames, _, _, width, height, num, den, flags, tracks = struct.unpack_from('<9I', head, 8)
    if not frames or frames > 1000000 or tracks > 8:
        return None
    return frames, width, height, (num, den), flags, tracks


def silent(film):
    """(header, [(key frame, picture bytes)]) of a Bink 1 film: its frames without their sound
    packets (as the runtime's silent_film shows a loose one)."""
    info = bink(film[:44])
    if info is None:
        raise ValueError('not a Bink 1 film')
    frames, tracks = info[0], info[5]
    table = 44 + 12 * tracks
    first = table + 4 * (frames + 1)
    if first > len(film):
        raise ValueError('a film cut short')
    places = struct.unpack_from(f'<{frames + 1}I', film, table)
    view = memoryview(film)
    out = []
    for start, end in zip(places, places[1:]):
        at, to = start & ~1, end & ~1
        if at < first or to > len(film) or to < at:
            raise ValueError('a film with a broken frame table')
        for _ in range(tracks):                 # past each track's packet
            if at + 4 > to:
                raise ValueError('a film with a broken frame')
            at += 4 + struct.unpack_from('<I', film, at)[0]
            if at > to:
                raise ValueError('a film with a broken frame')
        out.append((start & 1, view[at:to]))
    return film[:44], out


def join_silent(films):
    """One Bink 1 film of `films` (bytes each) played one after another, without sound tracks.
    They must be of one size and rate: each starts on a key frame, so the joined table is a film."""
    parts = [silent(film) for film in films]
    head = bytearray(parts[0][0])
    like = bink(bytes(head))
    for other, _ in parts[1:]:
        if bink(other)[1:5] != like[1:5] or other[3] != head[3]:
            raise ValueError('films of different sizes or rates')
    frames = [frame for _, film in parts for frame in film]
    at = 44 + 4 * (len(frames) + 1)
    table = []
    for key, picture in frames:
        table.append(at | key)
        at += len(picture)
    if at > 0xfffffff0:
        raise ValueError('too long a film')
    again = struct.unpack_from('<I', head, 16)[0] - like[0]      # (the count is there twice)
    struct.pack_into('<4I', head, 4, at - 8, len(frames), max(len(p) for _, p in frames), len(frames) + again)
    struct.pack_into('<I', head, 40, 0)
    return bytes(head) + struct.pack(f'<{len(frames) + 1}I', *table, at) + b''.join(picture for _, picture in frames)


def archive_films(game):
    """([the ambient film's members], [the memories' films' members]) of a game in archives
    (a proto_files.Game): by their names when the archives' names are known, else by what they
    are (the ambient film's size; Bink 1 films of the memories' height with two sound tracks)."""
    ambient = game.archived('movies/fe_ambientMovie_1.bik')
    memories = [m for path in game.numbered('movies/woi/woi_node_%03d.bik', range(1000)) for m in game.archived(path)[:1]]
    if not ambient or len(memories) < 2:
        everything = [m for members in game.members().values() for m in members]
        if not ambient:
            ambient = [m for m in everything if m.length == AMBIENT_BYTES and m.read(3) in (b'BIK', b'KB2')]
        if len(memories) < 2:
            memories = []
            for m in everything:
                if m.length >= LEAST:
                    info = bink(m.read(44))
                    if info and info[2] == 576 and info[5] == 2:
                        memories.append(m)
    return ambient, [m for m in memories if m.length >= LEAST]


def generate_archives(game, out, log=print, rnd=None):
    """generate() for a game in archives: writes the ambient film's archive's patch under `out`
    and returns `out`, or None when the films are not found."""
    import proto_files
    ambient, memories = archive_films(game)
    done = proto_files.Overrides(game, out)
    if not ambient or len(memories) < 2:
        done.finish()
        log('Beta 2008: no films for the main menu (the ambient film or the memories were not found in the archives)')
        return None
    rnd = rnd or random.Random()
    order = rnd.sample(memories, len(memories))
    like, picked, size = None, [], 0
    for member in order:
        info = bink(member.read(44))
        if info is None or (like and info[1:5] != like[1:5]):
            continue
        if picked and size + member.length > JOINED_BYTES:
            continue
        like = like or info
        picked.append(member)
        size += member.length
        if len(picked) == JOINED:
            break
    try:
        film = join_silent([member.read() for member in picked])
    except (ValueError, struct.error) as error:
        done.finish()
        log(f'Beta 2008: the main menu keeps its own film ({error})')
        return None
    for member in ambient:
        done.put_member(member, film)
    done.finish()
    log(f'Beta 2008: the main menu shows the Web of Intrigue\'s films ({len(picked)} of {len(memories)} this start, '
        f'silent, {len(film) >> 20} MB; from the archives)')
    return str(Path(out))


def list_path(root):
    """Where the runtime looks for the ambient film's list under an overrides folder."""
    return Path(root) / (AMBIENT.lower() + '.list')


def generate(game, out, log=print, base_roots=()):
    """Writes the list under `out` (an overrides folder of its own) and returns `out`; for a game
    in archives the ambient film's patch instead (generate_archives: `out` must then come first
    among the overrides, before `base_roots`). Removes what it left before and returns None when
    the game folder has no such films (another game)."""
    target = list_path(out)
    found = films(game)
    if len(found) < 2 or not (Path(game) / AMBIENT).is_file():
        target.unlink(missing_ok=True)
        import proto_files
        dump = proto_files.Game(game, base_roots, log)
        if dump.archives:
            return generate_archives(dump, out, log)
        log('Beta 2008: no films for the main menu (the game folder has no loose movies/woi)')
        return None
    for old in (Path(out) / 'p1').glob('*.rcf.patch'):
        old.unlink(missing_ok=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    text = '# The main menu\'s film: one of these each time (scripts/proto_films.py)\n' + '\n'.join(found) + '\n'
    if not target.is_file() or target.read_text(encoding='utf-8') != text:
        target.write_text(text, encoding='utf-8')
    log(f'Beta 2008: the main menu shows the Web of Intrigue\'s films ({len(found)} of them, silent)')
    return str(Path(out))
