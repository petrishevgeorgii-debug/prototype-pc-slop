#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""PROTOTYPE's files wherever a dump keeps them, and the overrides written for them.

A dump of the game has its files loose under p1/ (art/hud/protohud.gfx ...) or, straight from the
PS4 package, inside Radical's archives (p1/*.rcf, "ATG CORE CEMENT LIBRARY"). The port's mods read
the game's files and write changed copies for the runtime to use instead (THEORDER_FILE_OVERRIDES,
src/runtime_file.c): a loose file's copy is a file at <root>/p1/<path in lower case>; an archive's
members are replaced by a patch of the archive, <root>/p1/<archive>.patch (G3PATCH1: the new
members added past the archive's end, their directory entries moved there). The runtime reads one
patch an archive, the first override root's that has one, so a root's patch includes the patch of
the next root that has one (`base_roots`, in the overrides' order).

This module is the one place that knows the difference. A mod part written with it works for both
kinds of dump:

    game = Game(game_dir, base_roots)            # what the game will read, under the other overrides
    data = game.read('art/hud/protohud.gfx')     # a path under p1/, either kind of dump
    out = Overrides(game, root)
    out.put('art/hud/protohud.gfx', changed)
    out.finish()                                 # the files and the archives' patches

An archive's directory has no names: {u32 name hash, u32 offset, u32 length}, sorted by hash (the
game's lookup at 0x93fca0 of CUSA06545 1.00 is a binary search). The hash is the game's own
(0x92ed50, 0x9357f0): a leading backslash is skipped, every byte below 'a' has 0x20 added (which
lowers the capitals), and the hash is hash * 31 + byte in 32 bits. What the game hashes is the
file's path with backslashes; whether from p1/ or from further up is found by trying known files
against the directories (name_form), so nothing here depends on a guess.

    python scripts/proto_files.py <game dir> [path under p1 ...]    # how the dump keeps its files
"""
from pathlib import Path
import struct
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import proto_menu  # noqa: E402  (the archives' directories and patches)

# Files every dump has, to find how the archives name their members (name_form).
PROBES = ('art/hud/fe_ingame.p3d.rz', 'art/hud/fe_pause.p3d.rz', 'art/hud/fe_frontend.p3d.rz',
          'art/hud/protohud.gfx', 'art/hud/protomainmenu.gfx', 'art/alex/alex.p3d.rz',
          'movies/fe_ambientMovie_1.bik', 'art/startup.p3d.rz')
# How a path under p1/ may be spelled in an archive: (what comes before it, its separator).
FORMS = (('', '\\'), ('p1\\', '\\'), ('', '/'), ('p1/', '/'), ('app0\\p1\\', '\\'), ('app0/p1/', '/'))


def name_hash(name):
    """An archive's hash of a member's name (the game's own: see the module's text)."""
    if name[:1] == '\\':
        name = name[1:]
    value = 0
    for byte in name.encode('latin-1', 'replace'):
        if byte >= 0x80:
            byte -= 0x100           # the game reads signed chars
        value = (value * 31 + (byte + 0x20 if byte < 0x61 else byte)) & 0xffffffff
    return value


def spelled(path, form):
    """A path under p1/ ('art/hud/x.gfx') as `form` spells it in an archive."""
    before, separator = form
    return before + path.replace('\\', '/').strip('/').replace('/', separator)


def rz(data):
    """`data` packed as the game's .rz files and packed members are."""
    return b'RZ\0\0' + struct.pack('<III', 0, len(data), 0) + zlib.compress(data, 6)


def unrz(data):
    """A file's or member's bytes unpacked when they are packed (RZ)."""
    return zlib.decompress(data[16:]) if data.startswith(b'RZ\0\0') else data


class Member:
    """A member of an archive as the game will read it under the other overrides."""

    def __init__(self, archive, entry_at, offset, length, read):
        self.archive, self.entry_at, self.offset, self.length, self._read = archive, entry_at, offset, length, read

    def read(self, limit=None):
        return self._read(self.offset, self.length if limit is None else min(limit, self.length))


class Game:
    """A game folder's files under p1/, loose or in archives, as the game will read them under
    the override roots `base_roots` (theirs first: a root's loose copy of a file, or its patch of
    an archive)."""

    def __init__(self, game, base_roots=(), log=None):
        self.dir = Path(game)
        self.p1 = self.dir / 'p1'
        self.base_roots = [Path(r) for r in base_roots]
        self.log = log or (lambda message: None)
        self.archives = sorted(p for p in self.p1.glob('*.rcf') if p.is_file()) if self.p1.is_dir() else []
        self._members = None
        self._form = None

    # ---- loose files

    def loose(self, path):
        """The file a loose `path` is read from (another override's copy first), or None."""
        relative = path.replace('\\', '/').strip('/')
        for root in self.base_roots:
            candidate = root / 'p1' / relative.lower()
            if candidate.is_file():
                return candidate
        own = self.p1 / relative
        return own if own.is_file() else None

    # ---- archives

    def base_patch(self, archive):
        """The patch of `archive` in the first of the other overrides that has one, or None."""
        for root in self.base_roots:
            candidate = root / 'p1' / (archive.name.lower() + '.patch')
            if candidate.is_file():
                return candidate
        return None

    def members(self):
        """{name hash: [Member]} of every archive (a hash can be in more than one)."""
        if self._members is None:
            self._members = {}
            for archive in self.archives:
                entries, read = proto_menu.archive_view(archive, self.base_patch(archive))
                for entry_at, key, offset, length in entries:
                    self._members.setdefault(key, []).append(Member(archive, entry_at, offset, length, read))
        return self._members

    def name_form(self):
        """How the archives spell a path under p1/ (one of FORMS), found by the known files whose
        hashes are in the directories; None when the archives have none of them under any
        spelling (then members are known by their contents only, as before this module)."""
        if self._form is None:
            self._form = False
            members = self.members()
            if members:
                found = {form: sum(name_hash(spelled(p, form)) in members for p in PROBES) for form in FORMS}
                best = max(FORMS, key=lambda form: found[form])
                if found[best] >= 3:
                    self._form = best
                    self.log(f'Archives: the members are named as {spelled("art/hud/name", best)!r} '
                             f'({found[best]} of {len(PROBES)} known files found by name)')
                else:
                    self.log('Archives: the members could not be found by name (none of the known spellings '
                             f'fits: {max(found.values())} of {len(PROBES)}); they are told by their contents only')
        return self._form or None

    def archived(self, path):
        """[Member] of `path` in the archives ([] when it is not there or names are unknown)."""
        form = self.name_form()
        return list(self.members().get(name_hash(spelled(path, form)), [])) if form else []

    # ---- either

    def exists(self, path):
        return bool(self.loose(path) or self.archived(path))

    def read(self, path, limit=None):
        """The bytes of `path` as the game will read them, or None when the dump has no such
        file. (The game reads an archive before a loose file when both are there.)"""
        found = self.archived(path)
        if found:
            return found[0].read(limit)
        loose = self.loose(path)
        if loose is None:
            return None
        with open(loose, 'rb') as f:
            return f.read() if limit is None else f.read(limit)

    def numbered(self, pattern, numbers):
        """The paths `pattern % n` that exist, for n in `numbers`: an archive cannot list its
        members' names, so a family of files is found by trying its names."""
        return [pattern % n for n in numbers if self.exists(pattern % n)]


class Overrides:
    """One override root being written for a Game: put() the changed files, then finish()."""

    def __init__(self, game, out, log=None):
        self.game, self.out = game, Path(out)
        self.log = log or (lambda message: None)
        self.files = {}         # {lower-case path under p1: bytes}
        self.replaced = {}      # {archive: [(entry offset, bytes)]}

    def put(self, path, data):
        """`path` (under p1/) will read as `data`: the file's bytes as they are on disk (an .rz
        file's packed). Returns whether the dump has the file, loose or in an archive (both are
        done when both are there: the game reads the archive first)."""
        members = self.game.archived(path)
        for member in members:
            self.put_member(member, data)
        loose = self.game.loose(path) is not None
        if loose:
            self.add(path, data)
        return bool(members) or loose

    def add(self, path, data):
        """A loose file of the overrides, whether or not the game has one at `path` (a file of
        the port's own that the runtime reads by its path: a list, a new screen)."""
        self.files[path.replace('\\', '/').strip('/').lower()] = data

    def put_member(self, member, data):
        """An archive's member (Game.archived, or one found by its contents) will read as `data`."""
        self.replaced.setdefault(member.archive, []).append((member.entry_at, data))

    def finish(self):
        """Writes the files and the archives' patches, removes what an earlier run of this root
        left that this one did not make, and returns how many files and members were written."""
        wanted = set()
        for relative, data in self.files.items():
            target = self.out / 'p1' / relative
            wanted.add(target)
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.is_file() or target.read_bytes() != data:
                tmp = target.with_name(target.name + '.tmp')
                tmp.write_bytes(data)
                tmp.replace(target)
        for archive, members in self.replaced.items():
            target = self.out / 'p1' / (archive.name.lower() + '.patch')
            wanted.add(target)
            proto_menu.write_archive_patch(archive, target, self.game.base_patch(archive), members)
        manifest = self.out / 'files.txt'
        try:
            before = [self.out / line for line in manifest.read_text(encoding='utf-8').splitlines() if line]
        except OSError:
            before = []
        for old in before:
            if old not in wanted and self.out in old.parents:
                old.unlink(missing_ok=True)
        self.out.mkdir(parents=True, exist_ok=True)
        manifest.write_text('\n'.join(sorted(str(p.relative_to(self.out)).replace('\\', '/') for p in wanted)) + '\n',
                            encoding='utf-8')
        return len(self.files) + sum(len(m) for m in self.replaced.values())


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    game = Game(sys.argv[1], log=print)
    print(f'{len(game.archives)} archives, {sum(len(m) for m in game.members().values())} members; '
          f'{"loose files under p1/art" if (game.p1 / "art").is_dir() else "no loose p1/art"}')
    game.name_form()
    for path in sys.argv[2:] or PROBES:
        members = game.archived(path)
        loose = game.loose(path)
        where = [f'{m.archive.name} at {m.offset:#x} ({m.length} bytes)' for m in members] + ([f'loose ({loose.stat().st_size} bytes)'] if loose else [])
        print(f'  {path}: {", ".join(where) or "not in this dump"}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
