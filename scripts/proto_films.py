#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The 2008 beta mod's films: the Web of Intrigue's memories as the main menu's background.

The main menu plays the game's ambient film behind its list (movies/fe_ambientMovie_1.bik, started
by the menu's own fe_PlayAmbientMovie and started again each time it ends). This writes a list of
the game's own Web of Intrigue films (movies/woi/woi_node_*.bik) beside nothing of the game's: the
runtime (src/runtime_file.c, THEORDER_FILE_LISTS) then opens another film of the list each time
the game opens its ambient one, shown without its sound tracks (the ambient film has none, and the
game's player crashes on a film with tracks there). No film is copied or changed; the list holds
only their paths in the player's game folder."""
from pathlib import Path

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


def list_path(root):
    """Where the runtime looks for the ambient film's list under an overrides folder."""
    return Path(root) / (AMBIENT.lower() + '.list')


def generate(game, out, log=print):
    """Writes the list under `out` (an overrides folder of its own) and returns `out`, or removes
    a list left there and returns None when the game folder has no such films (an archive dump,
    another game)."""
    target = list_path(out)
    found = films(game)
    if len(found) < 2 or not (Path(game) / AMBIENT).is_file():
        target.unlink(missing_ok=True)
        log('Beta 2008: no films for the main menu (the game folder has no loose movies/woi)')
        return None
    target.parent.mkdir(parents=True, exist_ok=True)
    text = '# The main menu\'s film: one of these each time (scripts/proto_films.py)\n' + '\n'.join(found) + '\n'
    if not target.is_file() or target.read_text(encoding='utf-8') != text:
        target.write_text(text, encoding='utf-8')
    log(f'Beta 2008: the main menu shows the Web of Intrigue\'s films ({len(found)} of them, silent)')
    return str(Path(out))
