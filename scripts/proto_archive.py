#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The members of the Radical archives that dumps straight from the PS4 package keep p1 in
(p1/*.rcf: art.rcf, movies_ep4_9.rcf, 00woi_ep4_9.rcf ...; the list is p1/cementfiles.p3d).

An archive ("ATG CORE CEMENT LIBRARY") has a directory of {u32 name hash, u32 offset, u32 length}
at the u32 offset 0x24 (see proto_prompts.rcf_entries) and no names the launcher can use, so the
members are known by what they hold: a Pure3D package (raw, or RZ: a 16-byte header and a zlib
stream), a Bink film ("BIK"), a Scaleform movie ("GFX"/"CFX"). The files are only read.

    python scripts/proto_archive.py <game dir>     # what the archives hold, by kind
"""
from dataclasses import dataclass
from pathlib import Path
import struct
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import proto_prompts  # noqa: E402


@dataclass
class Member:
    archive: Path
    offset: int
    length: int
    kind: str        # 'p3d', 'bink', 'gfx' or ''
    chunk: int = 0   # a package's first chunk id
    packed: bool = False

    def read(self, limit=None):
        """The member's bytes (an RZ member unpacked); `limit`: at most that many."""
        with open(self.archive, 'rb') as f:
            f.seek(self.offset)
            data = f.read(self.length if limit is None or self.packed else min(limit, self.length))
        if self.packed:
            try:
                if limit is None:
                    return zlib.decompress(data[16:])
                return zlib.decompressobj().decompress(data[16:], limit)
            except zlib.error:
                return b''
        return data

    def source(self):
        """How the launcher's film player reads it: "<archive>|<offset>|<length>"."""
        return f'{self.archive}|{self.offset}|{self.length}'


_INDEX = {}


def archives(game):
    p1 = Path(game) / 'p1'
    return sorted(p for p in p1.glob('*.rcf') if p.is_file()) if p1.is_dir() else []


def members(game):
    """Every member of every archive, in each archive's order of offsets (indexed once per
    archive size and time)."""
    out = []
    for path in archives(game):
        st = path.stat()
        key = (str(path), st.st_size, int(st.st_mtime))
        if key not in _INDEX:
            _INDEX[key] = list(_scan(path, st.st_size))
        out.extend(_INDEX[key])
    return out


def _scan(path, size):
    found = []
    with open(path, 'rb') as f:
        for _, _, offset, length in proto_prompts.rcf_entries(f):
            if length < 16 or offset + length > size:
                continue
            f.seek(offset)
            head = f.read(min(length, 512))
            m = Member(path, offset, length, '')
            if head.startswith(b'RZ\0\0'):
                m.packed = True
                try:
                    head = zlib.decompressobj().decompress(head[16:], 64)
                except zlib.error:
                    head = b''
            if head.startswith(b'P3D\xff') and len(head) >= 16:
                m.kind, m.chunk = 'p3d', struct.unpack_from('<I', head, 12)[0]
            elif head[:3] == b'BIK':
                m.kind = 'bink'
            elif head[:3] in (b'GFX', b'CFX'):
                m.kind = 'gfx'
            found.append(m)
    return sorted(found, key=lambda m: m.offset)


def describe(path):
    """A line about an archive's header and directory (the diagnostics): magic, version bytes,
    directory offset and length, entries, how many point past the file's end."""
    size = path.stat().st_size
    with open(path, 'rb') as f:
        head = f.read(0x40)
        magic = head.startswith(proto_prompts.RCF_MAGIC)
        offset, length = struct.unpack_from('<II', head, 0x24) if len(head) >= 0x2c else (0, 0)
        f.seek(0)
        entries = proto_prompts.rcf_entries(f) if magic else []
    past = [e for e in entries if e[2] + e[3] > size]
    far = max((e[2] + e[3] for e in entries), default=0)
    return (f'magic {"yes" if magic else "no: " + head[:24].hex()}, bytes 0x20-0x23 {head[0x20:0x24].hex()}, directory at {offset:#x} '
            f'({length} bytes), {len(entries)} entries, {len(past)} past the end (furthest {far >> 20} MB of {size >> 20} MB)')


def bink_seconds(head):
    """A Bink film's length (s) from its header, or 0."""
    if len(head) < 36 or head[:3] != b'BIK':
        return 0.0
    frames = struct.unpack_from('<I', head, 8)[0]
    num, den = struct.unpack_from('<II', head, 28)
    return frames * den / num if num and den and frames < 1 << 24 else 0.0


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    kinds = {}
    for m in members(sys.argv[1]):
        kinds.setdefault((m.archive.name, m.kind or '?'), []).append(m)
    for (name, kind), ms in sorted(kinds.items()):
        print(f'{name:28} {kind:5} {len(ms):5}  {sum(m.length for m in ms) >> 20} MB')
